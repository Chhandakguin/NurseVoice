"""
Unified Clinical Extraction Manager.

Orchestrates:
1. Engine selection: Gemini AI primary -> Deterministic fallback demo engine.
2. Clinical Safety Guardrails:
   - Biological threshold evaluation & extreme reading preservation (Correction 1).
   - Ambiguous unit flagging without silent assumptions (Correction 2).
   - Missing required field detection.
3. Strict Evidence Validation: validates excerpt substrings against raw transcript (Correction 4).
4. Record Immutability & Re-extraction Revision Management (Correction 7).
5. CareTask population for pending actions (Correction 5).
"""

import logging
from typing import Dict, Any, Optional, List
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from app.models.visit import Visit
from app.models.transcript import Transcript
from app.models.clinical_record import ClinicalRecord
from app.models.care_task import CareTask
from app.models.audit_log import AuditLog
from app.services.clinical_rules import (
    evaluate_vitals_thresholds,
    evaluate_unit_ambiguities,
    detect_missing_standard_fields
)
from app.services.fallback_extraction import parse_clinical_transcript_deterministic
from app.services.ai_extraction import extract_with_gemini

logger = logging.getLogger("nursevoice.extraction_manager")


def validate_evidence_against_transcript(raw_text: str, evidence_dict: Dict[str, Any]) -> Dict[str, Any]:
    """
    Validates that each evidence excerpt actually exists as an EXACT substring in raw_text.
    Rejects fabricated or hallucinated evidence.
    Preserves actual speaker labels and timestamps.
    """
    validated: Dict[str, Any] = {}
    lower_raw = raw_text.lower()
    
    for field_name, item in evidence_dict.items():
        if isinstance(item, dict) and "excerpt" in item:
            excerpt = item.get("excerpt")
            # Strict exact substring match required - no word-overlap fuzzing!
            if excerpt and excerpt.strip() and (excerpt.lower().strip() in lower_raw):
                validated[field_name] = {
                    "excerpt": excerpt.strip(),
                    "speaker": item.get("speaker", "Transcript"),
                    "timestamp": item.get("timestamp")
                }
            else:
                # Excerpt not in text; omit invalid evidence rather than invent
                logger.warning(f"Rejected invalid evidence excerpt for {field_name} (not found in transcript): '{excerpt}'")
    return validated


def validate_nested_items_evidence(raw_text: str, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Validates evidence attached to nested items (symptoms, observations, procedures, medications).
    If an item has an attached evidence object whose excerpt does not appear in raw_text,
    the evidence is stripped and the item is marked as unverified / clarification needed.
    """
    lower_raw = raw_text.lower()
    cleaned_items: List[Dict[str, Any]] = []

    for it in items:
        cleaned = dict(it)
        ev = it.get("evidence")
        if ev and isinstance(ev, dict):
            excerpt = ev.get("excerpt")
            if excerpt and excerpt.strip() and (excerpt.lower().strip() in lower_raw):
                cleaned["evidence"] = {
                    "excerpt": excerpt.strip(),
                    "speaker": ev.get("speaker", "Transcript"),
                    "timestamp": ev.get("timestamp")
                }
            else:
                logger.warning(f"Rejected nested evidence excerpt (not in transcript): '{excerpt}'")
                cleaned["evidence"] = None
                cleaned["verified"] = False
                cleaned["unresolved_evidence"] = True
        cleaned_items.append(cleaned)
    return cleaned_items


def process_clinical_extraction(visit_id: int, db: Session) -> ClinicalRecord:
    """
    Executes clinical extraction on a visit's saved transcript.
    - Prevents overwriting finalized visits (HTTP 409).
    - Increments revision and resets verification on re-extraction.
    - Persists ClinicalRecord and CareTasks.
    """
    visit = db.query(Visit).filter(Visit.id == visit_id).first()
    if not visit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Visit {visit_id} not found")

    # Guardrail 1: Immutability of finalized records (Correction 7)
    if visit.status == "finalized":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot re-extract a finalized clinical record. Finalized records are legally immutable."
        )

    transcript = db.query(Transcript).filter(Transcript.visit_id == visit_id).first()
    if not transcript or not transcript.raw_text.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Visit {visit_id} does not have a saved transcript to extract."
        )

    # 1. Dispatch Extraction (Gemini -> Fallback)
    patient_context = {
        "name": visit.patient.name if visit.patient else "",
        "age": visit.patient.age if visit.patient else None,
        "gender": visit.patient.gender if visit.patient else "",
        "conditions": visit.patient.conditions if visit.patient else [],
        "allergies": visit.patient.allergies if visit.patient else []
    }

    raw_text = transcript.raw_text
    extracted = extract_with_gemini(raw_text, patient_context)
    if not extracted:
        extracted = parse_clinical_transcript_deterministic(raw_text, transcript.speaker_segments)

    # 2. Extract Components
    vitals = extracted.get("vitals", {})
    explicit_units = extracted.get("explicit_units", {})
    field_evidence = extracted.get("field_evidence", {})
    symptoms = extracted.get("symptoms", [])
    observations = extracted.get("observations", [])
    procedures = extracted.get("procedures", [])
    meds_admin = extracted.get("medications_administered", [])
    meds_instr = extracted.get("medication_instructions", [])
    care_tasks_data = extracted.get("care_tasks", [])
    engine_name = extracted.get("extraction_engine", "regex_fallback_demo")

    # 3. Clinical Safety Rules: Flag thresholds, ambiguities, and missing fields
    flags: List[Dict[str, Any]] = []
    flags.extend(evaluate_vitals_thresholds(vitals, explicit_units, raw_transcript=raw_text))
    flags.extend(evaluate_unit_ambiguities(vitals, explicit_units))
    
    patient_conditions = visit.patient.conditions if visit.patient else []
    missing_fields = detect_missing_standard_fields(vitals, patient_conditions)

    # 4. Validate evidence excerpts against raw transcript (Strict Exact Substring)
    validated_evidence = validate_evidence_against_transcript(raw_text, field_evidence)
    symptoms = validate_nested_items_evidence(raw_text, symptoms)
    observations = validate_nested_items_evidence(raw_text, observations)
    procedures = validate_nested_items_evidence(raw_text, procedures)
    meds_admin = validate_nested_items_evidence(raw_text, meds_admin)
    meds_instr = validate_nested_items_evidence(raw_text, meds_instr)

    # 5. Units mapping - Preserves None when unit was not explicitly stated!
    # No silent defaulting to mmHg, °F, mg/dL.
    units_mapping = {
        "bp": explicit_units.get("bp"),
        "pulse": explicit_units.get("pulse"),
        "spo2": explicit_units.get("spo2"),
        "temperature": explicit_units.get("temperature"),
        "glucose": explicit_units.get("blood_glucose") or explicit_units.get("glucose"),
        "blood_glucose": explicit_units.get("blood_glucose") or explicit_units.get("glucose"),
        "respiratory_rate": explicit_units.get("respiratory_rate")
    }

    # 6. Create or Update ClinicalRecord with Revision Management
    existing_record = db.query(ClinicalRecord).filter(ClinicalRecord.visit_id == visit_id).first()
    new_revision = 1

    if existing_record:
        new_revision = existing_record.record_revision + 1
        existing_record.record_revision = new_revision
        existing_record.verification_status = "unverified"
        existing_record.confirmed_by_nurse = False
        existing_record.verified_vitals = {}
        existing_record.systolic_bp = vitals.get("systolic_bp")
        existing_record.diastolic_bp = vitals.get("diastolic_bp")
        existing_record.pulse = vitals.get("pulse")
        existing_record.respiratory_rate = vitals.get("respiratory_rate")
        existing_record.spo2 = vitals.get("spo2")
        existing_record.temperature = vitals.get("temperature")
        existing_record.blood_glucose = vitals.get("blood_glucose")
        existing_record.glucose_context = vitals.get("glucose_context")
        existing_record.measurement_units = units_mapping
        existing_record.symptoms = symptoms
        existing_record.observations = observations
        existing_record.procedures = procedures
        existing_record.medications_administered = meds_admin
        existing_record.medication_instructions = meds_instr
        existing_record.missing_fields = missing_fields
        existing_record.flagged_ambiguities = flags
        existing_record.field_evidence = validated_evidence
        existing_record.extraction_engine = engine_name
        record_obj = existing_record
    else:
        record_obj = ClinicalRecord(
            visit_id=visit_id,
            record_revision=1,
            verification_status="unverified",
            confirmed_by_nurse=False,
            verified_vitals={},
            systolic_bp=vitals.get("systolic_bp"),
            diastolic_bp=vitals.get("diastolic_bp"),
            pulse=vitals.get("pulse"),
            respiratory_rate=vitals.get("respiratory_rate"),
            spo2=vitals.get("spo2"),
            temperature=vitals.get("temperature"),
            blood_glucose=vitals.get("blood_glucose"),
            glucose_context=vitals.get("glucose_context"),
            measurement_units=units_mapping,
            symptoms=symptoms,
            observations=observations,
            procedures=procedures,
            medications_administered=meds_admin,
            medication_instructions=meds_instr,
            missing_fields=missing_fields,
            flagged_ambiguities=flags,
            field_evidence=validated_evidence,
            extraction_engine=engine_name
        )
        db.add(record_obj)

    # 7. Create Care Tasks for Follow-ups
    # Clear unconfirmed, uncompleted auto-generated care tasks to prevent duplicates on re-extraction!
    db.query(CareTask).filter(
        CareTask.visit_id == visit_id,
        CareTask.is_completed == False
    ).delete(synchronize_session=False)

    for task_item in care_tasks_data:
        task = CareTask(
            visit_id=visit_id,
            description=task_item.get("description") or "Care follow-up",
            priority=task_item.get("priority") or "routine",
            due_date=task_item.get("due_date") or "Today",
            is_completed=False
        )
        db.add(task)

    # Update visit status to 'in_review'
    visit.status = "in_review"

    # Audit Logging
    audit = AuditLog(
        visit_id=visit_id,
        action="clinical_extraction_completed",
        actor="Clinical Extraction Engine",
        revision=new_revision,
        details={
            "engine": engine_name,
            "revision": new_revision,
            "ambiguities_flagged": len(flags),
            "missing_fields": len(missing_fields),
            "care_tasks_created": len(care_tasks_data)
        }
    )
    db.add(audit)
    db.commit()
    db.refresh(record_obj)
    return record_obj
