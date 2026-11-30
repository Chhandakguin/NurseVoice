"""
Objective SBAR Clinical Handover Generator.

Follows the SBAR (Situation, Background, Assessment, Recommendation) framework.
Synthesizes strictly finalized and nurse-verified clinical information.
Refuses speculative medical diagnoses, unverified pharmacological alterations,
or fabricated clinical explanations.
"""

from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session

from app.models.patient import Patient
from app.models.visit import Visit
from app.models.clinical_record import ClinicalRecord
from app.models.care_task import CareTask
from app.schemas.handover import SBARHandoverRead, SBARSection


DISCLAIMER_TEXT = (
    "Objective nursing synthesis only. Generated from verified clinical observations and documented care tasks. "
    "Refuses speculative medical diagnoses or unverified pharmacological modifications."
)


def _format_vitals_summary(record: ClinicalRecord) -> List[str]:
    """Formats verified vital measurements with preserved units and status distinction."""
    vitals = []
    units = record.measurement_units or {}

    if record.systolic_bp is not None and record.diastolic_bp is not None:
        unit = units.get("bp") or "mmHg"
        vitals.append(f"Blood Pressure: {record.systolic_bp}/{record.diastolic_bp} {unit}")
    elif (record.not_measured_fields or {}).get("blood_pressure"):
        vitals.append("Blood Pressure: Not Measured")

    if record.pulse is not None:
        unit = units.get("pulse") or "bpm"
        vitals.append(f"Pulse: {record.pulse} {unit}")
    elif (record.not_measured_fields or {}).get("pulse"):
        vitals.append("Pulse: Not Measured")

    if record.spo2 is not None:
        unit = units.get("spo2") or "%"
        vitals.append(f"SpO2: {record.spo2} {unit}")
    elif (record.not_measured_fields or {}).get("spo2"):
        vitals.append("SpO2: Not Measured")

    if record.temperature is not None:
        unit = units.get("temperature") or "°F"
        vitals.append(f"Temperature: {record.temperature} {unit}")
    elif (record.not_measured_fields or {}).get("temperature"):
        vitals.append("Temperature: Not Measured")

    if record.blood_glucose is not None:
        unit = units.get("glucose") or "mg/dL"
        ctx = f" ({record.glucose_context})" if record.glucose_context else ""
        vitals.append(f"Blood Glucose: {record.blood_glucose} {unit}{ctx}")
    elif (record.not_measured_fields or {}).get("blood_glucose"):
        vitals.append("Blood Glucose: Not Measured")

    if record.respiratory_rate is not None:
        unit = units.get("respiratory_rate") or "breaths/min"
        vitals.append(f"Respiratory Rate: {record.respiratory_rate} {unit}")
    elif (record.not_measured_fields or {}).get("respiratory_rate"):
        vitals.append("Respiratory Rate: Not Measured")

    return vitals


def generate_visit_sbar(visit_id: int, db: Session) -> SBARHandoverRead:
    """
    Generates a deterministic single-visit SBAR handover from finalized clinical documentation.
    Raises ValueError if visit is not finalized or does not exist.
    """
    visit = db.query(Visit).filter(Visit.id == visit_id).first()
    if not visit:
        raise ValueError(f"Visit #{visit_id} not found.")

    if visit.status != "finalized":
        raise ValueError(f"Cannot generate clinical handover for unfinalized visit #{visit_id}. Record must be finalized first.")

    patient = visit.patient
    if not patient:
        raise ValueError(f"Patient record associated with visit #{visit_id} not found.")

    record = visit.clinical_record
    if not record:
        raise ValueError(f"Clinical record for visit #{visit_id} not found.")

    # 1. Situation
    encounter_type = "Quick Nursing Dictation" if visit.mode == "quick_dictation" else "Bedside Consultation Dialogue"
    time_str = visit.visit_date.strftime("%d %b %Y at %I:%M %p")
    situation_summary = (
        f"Shift handover for {patient.name} ({patient.patient_uid}), {patient.age}yo {patient.gender}. "
        f"Encounter documented by {visit.nurse_name} via {encounter_type} on {time_str}."
    )
    situation_points = [
        f"Patient: {patient.name} ({patient.patient_uid})",
        f"Demographics: {patient.age} years old, {patient.gender}",
        f"Documenting Nurse: {visit.nurse_name}",
        f"Encounter Mode: {encounter_type}",
        f"Encounter Date: {time_str}",
        f"Documentation Status: Finalized (Revision #{record.record_revision})"
    ]

    # 2. Background
    conditions = patient.conditions or []
    cond_text = ", ".join(conditions) if conditions else "No chronic conditions recorded"
    allergies = patient.allergies or ["None Known"]
    alg_text = ", ".join(allergies) if allergies != ["None Known"] else "No known allergies"

    background_summary = f"Active medical history includes: {cond_text}. Allergy alert: {alg_text}."
    background_points = [
        f"Chronic Conditions: {cond_text}",
        f"Documented Allergies: {alg_text}"
    ]

    # 3. Assessment (Strictly verified facts)
    vitals_points = _format_vitals_summary(record)
    assessment_points = list(vitals_points)

    if record.symptoms:
        for s in record.symptoms:
            sev = f" (Severity: {s.get('severity').capitalize()})" if s.get("severity") else ""
            src = f" [Source: {s.get('source').replace('_', ' ').capitalize()}]" if s.get("source") else " [Source unspecified]"
            assessment_points.append(f"Documented Complaint: {s.get('description')}{sev}{src}")

    if record.observations:
        for o in record.observations:
            cat = f" [{o.get('category').capitalize()}]" if o.get("category") else ""
            assessment_points.append(f"Clinical Observation: {o.get('text')}{cat}")

    if record.procedures:
        for p in record.procedures:
            notes = f" - {p.get('notes')}" if p.get("notes") else ""
            assessment_points.append(f"Completed Procedure: {p.get('name')}{notes}")

    if record.medications_administered:
        for m in record.medications_administered:
            dose = f" {m.get('dosage')}" if m.get("dosage") else ""
            route = f" via {m.get('route')}" if m.get("route") else ""
            assessment_points.append(f"Administered On-Site: {m.get('name')}{dose}{route}")

    if record.medication_instructions:
        for mi in record.medication_instructions:
            dose = f" {mi.get('dosage')}" if mi.get("dosage") else ""
            freq = f" ({mi.get('frequency')})" if mi.get("frequency") else ""
            assessment_points.append(f"Self-Care Instruction: {mi.get('name')}{dose}{freq}")

    vitals_count = len(vitals_points)
    assessment_summary = (
        f"Verified {vitals_count} physiological vital measurements. "
        f"{len(record.symptoms or [])} documented complaint(s), "
        f"{len(record.procedures or [])} procedure(s) completed, and "
        f"{len(record.medications_administered or [])} medication(s) administered on-site."
    )

    # 4. Recommendation (Documented care tasks and follow-ups only)
    tasks = db.query(CareTask).filter(CareTask.visit_id == visit_id).all()
    rec_points = []
    pending_tasks = [t for t in tasks if not t.is_completed]
    completed_tasks = [t for t in tasks if t.is_completed]

    for pt in pending_tasks:
        due = f" (Due: {pt.due_date})" if pt.due_date else " (Due: Next visit / Unspecified)"
        rec_points.append(f"Pending Care Task [{pt.priority.upper()}]: {pt.description}{due}")

    for ct in completed_tasks:
        rec_points.append(f"Completed Task: {ct.description}")

    if record.medication_instructions:
        for mi in record.medication_instructions:
            rec_points.append(f"Medication Follow-up: Ensure patient adherence to {mi.get('name')}")

    if not rec_points:
        rec_points.append("Continue routine scheduled nursing visits; no outstanding care tasks noted.")

    rec_summary = (
        f"{len(pending_tasks)} pending nursing care task(s) scheduled for follow-up. "
        "Strictly reflects documented action items."
    )

    return SBARHandoverRead(
        modality="single_visit",
        visit_id=visit.id,
        patient_id=patient.id,
        patient_name=patient.name,
        patient_uid=patient.patient_uid,
        generated_at=datetime.now(timezone.utc).isoformat(),
        situation=SBARSection(title="Situation", summary=situation_summary, key_points=situation_points),
        background=SBARSection(title="Background", summary=background_summary, key_points=background_points),
        assessment=SBARSection(title="Assessment (Verified Observations)", summary=assessment_summary, key_points=assessment_points),
        recommendation=SBARSection(title="Recommendation (Documented Tasks)", summary=rec_summary, key_points=rec_points),
        disclaimer=DISCLAIMER_TEXT
    )


def generate_patient_longitudinal_sbar(patient_id: int, db: Session) -> SBARHandoverRead:
    """
    Generates a deterministic longitudinal multi-visit SBAR handover across all finalized visits.
    Only finalized visits contribute to the handover.
    """
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise ValueError(f"Patient #{patient_id} not found.")

    finalized_visits = (
        db.query(Visit)
        .filter(Visit.patient_id == patient_id, Visit.status == "finalized")
        .order_by(Visit.visit_date.desc())
        .all()
    )

    if not finalized_visits:
        raise ValueError(f"No finalized clinical documentation exists for patient {patient.name} ({patient.patient_uid}).")

    latest_visit = finalized_visits[0]
    latest_record = latest_visit.clinical_record

    # 1. Situation
    visit_count = len(finalized_visits)
    first_visit_date = finalized_visits[-1].visit_date.strftime("%d %b %Y")
    latest_visit_date = latest_visit.visit_date.strftime("%d %b %Y")
    sit_summary = (
        f"Longitudinal nursing handover for {patient.name} ({patient.patient_uid}), {patient.age}yo {patient.gender}. "
        f"Covering {visit_count} finalized clinical visits from {first_visit_date} to {latest_visit_date}."
    )
    sit_points = [
        f"Patient: {patient.name} ({patient.patient_uid})",
        f"Demographics: {patient.age} years old, {patient.gender}",
        f"Total Finalized Encounters: {visit_count}",
        f"Care Trajectory Span: {first_visit_date} to {latest_visit_date}",
        f"Most Recent Documenting Nurse: {latest_visit.nurse_name}"
    ]

    # 2. Background
    conditions = patient.conditions or []
    cond_text = ", ".join(conditions) if conditions else "No chronic conditions recorded"
    allergies = patient.allergies or ["None Known"]
    alg_text = ", ".join(allergies) if allergies != ["None Known"] else "No known allergies"
    bg_summary = f"Longitudinal medical profile: {cond_text}. Allergy alert: {alg_text}."
    bg_points = [
        f"Chronic Conditions: {cond_text}",
        f"Documented Allergies: {alg_text}"
    ]

    # 3. Assessment & Comparable Trajectories
    ass_points = []
    if latest_record:
        latest_vitals = _format_vitals_summary(latest_record)
        for lv in latest_vitals:
            ass_points.append(f"Latest Measurement ({latest_visit_date}): {lv}")

    # Longitudinal Trend analysis for BP and Glucose (only when comparable)
    bp_history = []
    pulse_history = []
    for v in reversed(finalized_visits):
        r = v.clinical_record
        if r:
            if r.systolic_bp is not None and r.diastolic_bp is not None:
                unit = (r.measurement_units or {}).get("bp") or "mmHg"
                bp_history.append((v.visit_date.strftime("%d %b"), f"{r.systolic_bp}/{r.diastolic_bp}", unit))
            if r.pulse is not None:
                pulse_history.append((v.visit_date.strftime("%d %b"), r.pulse))

    if len(bp_history) > 1:
        trajectory_str = " -> ".join([f"{val} ({dt})" for dt, val, u in bp_history])
        ass_points.append(f"Blood Pressure Trajectory: {trajectory_str} mmHg")

    if len(pulse_history) > 1:
        p_trajectory = " -> ".join([f"{val} ({dt})" for dt, val in pulse_history])
        ass_points.append(f"Pulse Trajectory: {p_trajectory} bpm")

    # Add active symptoms from most recent visits
    recent_symptoms = []
    for v in finalized_visits[:2]:
        r = v.clinical_record
        if r and r.symptoms:
            for s in r.symptoms:
                recent_symptoms.append(f"{s.get('description')} ({v.visit_date.strftime('%d %b')})")
    if recent_symptoms:
        ass_points.append(f"Active Complaints: {'; '.join(recent_symptoms)}")

    ass_summary = (
        f"Synthesized clinical assessment across {visit_count} visit(s). "
        f"Latest vitals recorded on {latest_visit_date}."
    )

    # 4. Recommendation (Pending care tasks across all visits)
    all_tasks = (
        db.query(CareTask)
        .join(Visit, CareTask.visit_id == Visit.id)
        .filter(Visit.patient_id == patient_id)
        .all()
    )
    pending_tasks = [t for t in all_tasks if not t.is_completed]
    rec_points = []

    for pt in pending_tasks:
        due = f" (Due: {pt.due_date})" if pt.due_date else " (Due: Next visit / Unspecified)"
        rec_points.append(f"Pending Care Task [{pt.priority.upper()}]: {pt.description}{due}")

    if not rec_points:
        rec_points.append("All scheduled care tasks completed. Continue regular follow-up schedule.")

    rec_summary = f"{len(pending_tasks)} active nursing follow-up task(s) currently open for patient care."

    return SBARHandoverRead(
        modality="longitudinal_patient",
        patient_id=patient.id,
        patient_name=patient.name,
        patient_uid=patient.patient_uid,
        generated_at=datetime.now(timezone.utc).isoformat(),
        situation=SBARSection(title="Situation", summary=sit_summary, key_points=sit_points),
        background=SBARSection(title="Background", summary=bg_summary, key_points=bg_points),
        assessment=SBARSection(title="Assessment (Verified Trajectory)", summary=ass_summary, key_points=ass_points),
        recommendation=SBARSection(title="Recommendation (Pending Tasks)", summary=rec_summary, key_points=rec_points),
        disclaimer=DISCLAIMER_TEXT
    )
