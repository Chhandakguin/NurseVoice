"""
Objective SBAR Clinical Handover Generator.

Follows the SBAR (Situation, Background, Assessment, Recommendation) framework.
Synthesizes strictly finalized and nurse-verified clinical information.
Refuses speculative medical diagnoses, unverified pharmacological alterations,
or fabricated clinical explanations.
"""

from datetime import datetime, timezone
from sqlalchemy.orm import Session

from app.models.patient import Patient
from app.models.visit import Visit
from app.models.clinical_record import ClinicalRecord
from app.schemas.handover import SBARHandoverRead, SBARSection


DISCLAIMER_TEXT = (
    "Objective nursing synthesis only. Generated from verified clinical observations and documented care tasks. "
    "Refuses speculative medical diagnoses or unverified pharmacological modifications."
)


def measurements(record):
    """Project stored measurements without inferring values, units or verification."""
    units = record.measurement_units or {}
    bp = None
    if record.systolic_bp is not None and record.diastolic_bp is not None:
        bp = f"{record.systolic_bp}/{record.diastolic_bp}"
    rows = []
    for field, label, value, unit_key in (
        ("blood_pressure", "Blood Pressure", bp, "bp"), ("pulse", "Pulse", record.pulse, "pulse"),
        ("spo2", "SpO2", record.spo2, "spo2"), ("temperature", "Temperature", record.temperature, "temperature"),
        ("blood_glucose", "Blood Glucose", record.blood_glucose, "glucose"),
        ("respiratory_rate", "Respiratory Rate", record.respiratory_rate, "respiratory_rate"),
    ):
        status = "Not Recorded"
        display = status
        unit = units.get(unit_key)
        context = record.glucose_context if field == "blood_glucose" else None
        if (record.not_measured_fields or {}).get(field):
            display = status = "Not Measured"
        elif value is not None:
            status = "Verified" if (record.verified_vitals or {}).get(field) is True else "Unverified"
            display = f"{value} {unit or '(unit unspecified)'}"
            if context:
                display += f" ({context})"
            if status == "Unverified":
                display = status
        rows.append(dict(label=label, display=display, status=status, unit=unit, context=context))
    return rows


def allergy_text(patient):
    return ", ".join(patient.allergies or []) or "Allergy status not recorded"


def verified(items):
    return [item for item in items or [] if item.get("verified") is True]


def task_detail(task, completed=None):
    if completed is None:
        completed = task.is_completed
    state = "Completed" if completed else "Pending"
    due = f"; due {task.due_date}" if task.due_date else ""
    return f"{state} [{task.priority}]: {task.description}{due}"


def finalized_task_states(visit):
    """Recover each task's completion state before its first history update."""
    initial = {}
    for event in visit.audit_logs:
        detail = event.details or {}
        if event.action == "task_completion_updated":
            initial.setdefault(detail["task_id"], detail["previous"])
        elif event.action == "care_task_toggled" and "is_completed" in detail:
            initial.setdefault(detail["task_id"], not detail["is_completed"])
    return [(task, initial.get(task.id, task.is_completed)) for task in visit.care_tasks if task.is_verified]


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

    if not record.confirmed_by_nurse or record.verification_status != "finalized":
        raise ValueError("Record must be finalized and nurse-confirmed.")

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
    alg_text = allergy_text(patient)

    background_summary = f"Active medical history includes: {cond_text}. Allergy alert: {alg_text}."
    background_points = [
        f"Chronic Conditions: {cond_text}",
        f"Documented Allergies: {alg_text}"
    ]

    # 3. Assessment (Strictly verified facts)
    rows = measurements(record)
    vitals_points = [f"{row['label']}: {row['display']}" for row in rows if row["status"] in ("Verified", "Not Measured")]
    assessment_points = list(vitals_points)

    for s in verified(record.symptoms):
        sev = f" (Severity: {s.get('severity').capitalize()})" if s.get("severity") else ""
        src = f" [Source: {s.get('source').replace('_', ' ').capitalize()}]" if s.get("source") else " [Source unspecified]"
        assessment_points.append(f"Documented Complaint: {s.get('description')}{sev}{src}")

    for o in verified(record.observations):
        cat = f" [{o.get('category').capitalize()}]" if o.get("category") else ""
        assessment_points.append(f"Clinical Observation: {o.get('text')}{cat}")

    for p in verified(record.procedures):
        notes = f" - {p.get('notes')}" if p.get("notes") else ""
        assessment_points.append(f"Completed Procedure: {p.get('name')}{notes}")

    for m in verified(record.medications_administered):
        dose = f" {m.get('dosage')}" if m.get("dosage") else ""
        route = f" via {m.get('route')}" if m.get("route") else ""
        assessment_points.append(f"Administered On-Site: {m.get('name')}{dose}{route}")

    for mi in verified(record.medication_instructions):
        dose = f" {mi.get('dosage')}" if mi.get("dosage") else ""
        freq = f" ({mi.get('frequency')})" if mi.get("frequency") else ""
        assessment_points.append(f"Self-Care Instruction: {mi.get('name')}{dose}{freq}")

    vitals_count = sum(row["status"] == "Verified" for row in rows)
    assessment_summary = (
        f"Verified {vitals_count} physiological vital measurements. "
        f"{len(verified(record.symptoms))} documented complaint(s), "
        f"{len(verified(record.procedures))} procedure(s) completed, and "
        f"{len(verified(record.medications_administered))} medication(s) administered on-site."
    )

    # 4. Recommendation (Documented care tasks and follow-ups only)
    tasks = finalized_task_states(visit)
    rec_points = [task_detail(task, completed) for task, completed in tasks]
    rec_summary = f"{sum(not completed for task, completed in tasks)} pending documented care task(s)."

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
    Generates a deterministic longitudinal multi-visit SBAR handover across the five most recent eligible visits.
    Only finalized visits contribute to the handover.
    """
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise ValueError(f"Patient #{patient_id} not found.")

    finalized_visits = (
        db.query(Visit)
        .join(ClinicalRecord)
        .filter(Visit.patient_id == patient_id, Visit.status == "finalized",
                ClinicalRecord.confirmed_by_nurse.is_(True), ClinicalRecord.verification_status == "finalized")
        .order_by(Visit.visit_date.desc(), Visit.id.desc()).limit(5)
        .all()
    )

    if not finalized_visits:
        raise ValueError(f"No finalized clinical documentation exists for patient {patient.name} ({patient.patient_uid}).")

    latest_visit = finalized_visits[0]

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
    alg_text = allergy_text(patient)
    bg_summary = f"Longitudinal medical profile: {cond_text}. Allergy alert: {alg_text}."
    bg_points = [
        f"Chronic Conditions: {cond_text}",
        f"Documented Allergies: {alg_text}"
    ]

    # 3. Assessment & Comparable Trajectories
    ass_points = []
    trends = {}
    for visit in reversed(finalized_visits):
        record = visit.clinical_record
        date = visit.visit_date.strftime("%d %b %Y")
        for row in measurements(record):
            if row["status"] != "Verified":
                continue
            if visit == latest_visit:
                ass_points.append(f"Latest {row['label']}: {row['display']} ({date})")
            if row["unit"] and (row["label"] != "Blood Glucose" or row["context"]):
                key = (row["label"], row["unit"], row["context"])
                trends.setdefault(key, []).append(f"{row['display']} ({date})")
        for symptom in verified(record.symptoms):
            ass_points.append(f"Historical documented finding ({date}): {symptom['description']}")
    for (label, _, _), points in trends.items():
        if len(points) >= 2:
            ass_points.append(f"{label} Trajectory: " + " -> ".join(points))
    ass_summary = f"Verified observations across {visit_count} finalized clinical visits."
    rec_points = [task_detail(task) for visit in finalized_visits for task in visit.care_tasks
                  if task.is_verified and not task.is_completed]
    rec_summary = f"{len(rec_points)} pending documented care task(s)."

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
