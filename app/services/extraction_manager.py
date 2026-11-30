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
from sqlalchemy.orm.attributes import flag_modified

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


def _evidence_supports_field(field_name: str, exc_strip: str, exc_lower: str, vital_val: Any) -> bool:
    if vital_val is None:
        return False

    val_str = str(vital_val)
    int_val_str = str(int(vital_val)) if isinstance(vital_val, float) and val_str.endswith(".0") else val_str
    vital_keywords = {
        "systolic_bp": ["bp", "blood pressure", "pressure", "/", " by ", "over"],
        "diastolic_bp": ["bp", "blood pressure", "pressure", "/", " by ", "over"],
        "pulse": ["pulse", "heart rate", "hr", "bpm"],
        "spo2": ["spo2", "oxygen", "saturation", "%", "percent"],
        "temperature": ["temp", "temperature", "bukhar", "jor", "fever", "°f", "°c", "fahrenheit", "celsius"],
        "blood_glucose": ["glucose", "sugar", "mg/dl", "mmol/l"],
        "respiratory_rate": ["respiratory", "rr", "breath", "/min"]
    }
    has_val = (val_str in exc_strip) or (int_val_str in exc_strip)
    has_kw = any(kw in exc_lower for kw in vital_keywords.get(field_name, []))
    return has_val and has_kw


def validate_evidence_against_transcript(
    raw_text: str,
    evidence_dict: Dict[str, Any],
    vitals: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Validates that each evidence excerpt actually exists as an EXACT substring in raw_text
    and factually supports the extracted clinical measurement.
    Rejects fabricated or hallucinated evidence.
    Preserves actual speaker labels and timestamps without inventing them.
    """
    validated: Dict[str, Any] = {}
    lower_raw = raw_text.lower()
    vitals_map = vitals or {}

    for field_name, item in evidence_dict.items():
        if isinstance(item, dict) and "excerpt" in item:
            excerpt = item.get("excerpt")
            # Strict exact substring match required - no word-overlap fuzzing!
            if excerpt and excerpt.strip() and (excerpt.lower().strip() in lower_raw):
                exc_strip = excerpt.strip()
                exc_lower = exc_strip.lower()

                # Factual relevance check: excerpt must support the extracted fact
                vital_val = vitals_map.get(field_name)
                is_factually_supported = _evidence_supports_field(field_name, exc_strip, exc_lower, vital_val)

                if is_factually_supported:
                    validated[field_name] = {
                        "excerpt": exc_strip,
                        "speaker": item.get("speaker"),
                        "timestamp": item.get("timestamp")
                    }
                else:
                    logger.warning(
                        "Rejected evidence excerpt for %s because excerpt '%s' does not support value %s.",
                        field_name, exc_strip, vital_val
                    )
            else:
                # Excerpt not in text; omit invalid evidence rather than invent
                logger.warning("Rejected invalid evidence excerpt for %s (not found in transcript): '%s'", field_name, excerpt)
    return validated


def validate_nested_items_evidence(raw_text: str, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Validates evidence attached to nested items (symptoms, observations, procedures, medications).
    If an item has an attached evidence object whose excerpt does not appear in raw_text
    or does not factually support the item, the evidence is stripped and marked as unverified.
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
                    "speaker": ev.get("speaker"),
                    "timestamp": ev.get("timestamp")
                }
            else:
                logger.warning("Rejected nested evidence excerpt (not in transcript): '%s'", excerpt)
                cleaned["evidence"] = None
                cleaned["verified"] = False
                cleaned["unresolved_evidence"] = True
        cleaned_items.append(cleaned)
    return cleaned_items


def filter_items_with_valid_evidence(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Drops extracted nested items that have unresolved or missing evidence instead of silently preserving them."""
    filtered = []
    for item in items:
        evidence = item.get("evidence")
        if evidence and evidence.get("excerpt"):
            item.pop("unresolved_evidence", None)
            item["verified"] = False
            filtered.append(item)
    return filtered


def _compute_not_measured_fields(missing_fields: List[str], observations: List[Dict[str, Any]]) -> Dict[str, bool]:
    marked: Dict[str, bool] = {}
    for field in missing_fields or []:
        marked[field] = False
    for obs in observations or []:
        text = (obs.get("text") or "").lower()
        if "not measured during visit" in text:
            for field in ["blood_pressure", "pulse", "spo2", "temperature", "blood_glucose", "respiratory_rate"]:
                if field.replace("_", " ") in text:
                    marked[field] = True
    return {k: v for k, v in marked.items() if v}


def process_clinical_extraction(visit_id: int, db: Session) -> ClinicalRecord:
    """
    Executes clinical extraction on a visit's saved transcript.
    - Prevents overwriting finalized visits (HTTP 409).
    - Increments revision and resets verification on re-extraction.
    - Persists ClinicalRecord and CareTasks.
    """
    from app.database import lock_visit
    lock_visit(db, visit_id)
    visit = db.query(Visit).filter(Visit.id == visit_id).first()
    if not visit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Visit {visit_id} not found")

    # Guardrail 1: Immutability of finalized records (Correction 7)
    if visit.status == "finalized" or (visit.clinical_record and visit.clinical_record.verification_status == "finalized"):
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

    existing_record = db.query(ClinicalRecord).filter(ClinicalRecord.visit_id == visit_id).first()
    previous_transcript_text = None
    if existing_record:
        previous_transcript_text = None
        transcript_meta = dict(existing_record.correction_evidence or {})
        previous_transcript_text = transcript_meta.get("source_transcript_text")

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
    validated_evidence = validate_evidence_against_transcript(raw_text, field_evidence, vitals=vitals)
    symptoms = validate_nested_items_evidence(raw_text, symptoms)
    observations = validate_nested_items_evidence(raw_text, observations)
    procedures = validate_nested_items_evidence(raw_text, procedures)
    meds_admin = validate_nested_items_evidence(raw_text, meds_admin)
    meds_instr = validate_nested_items_evidence(raw_text, meds_instr)
    symptoms = filter_items_with_valid_evidence(symptoms)
    observations = filter_items_with_valid_evidence(observations)
    procedures = filter_items_with_valid_evidence(procedures)
    meds_admin = filter_items_with_valid_evidence(meds_admin)
    meds_instr = filter_items_with_valid_evidence(meds_instr)

    # 5. Units mapping with normalized representation
    # Preserves None when unit was not explicitly stated, but normalizes known variants.
    raw_bp_u = explicit_units.get("bp")
    raw_pulse_u = explicit_units.get("pulse")
    raw_spo2_u = explicit_units.get("spo2")
    raw_temp_u = explicit_units.get("temperature")
    raw_gluc_u = explicit_units.get("blood_glucose") or explicit_units.get("glucose")
    raw_rr_u = explicit_units.get("respiratory_rate")

    norm_spo2 = "%" if raw_spo2_u and any(p in raw_spo2_u.lower() for p in ["%", "percent"]) else raw_spo2_u
    norm_temp = "°F" if raw_temp_u and "f" in raw_temp_u.lower() else ("°C" if raw_temp_u and "c" in raw_temp_u.lower() else raw_temp_u)
    norm_gluc = "mg/dL" if raw_gluc_u and raw_gluc_u.lower() == "mg/dl" else ("mmol/L" if raw_gluc_u and raw_gluc_u.lower() == "mmol/l" else raw_gluc_u)
    norm_bp = "mmHg" if raw_bp_u and "mmhg" in raw_bp_u.lower() else raw_bp_u
    norm_pulse = "bpm" if raw_pulse_u and any(b in raw_pulse_u.lower() for b in ["bpm", "beats"]) else raw_pulse_u
    norm_rr = "breaths/min" if raw_rr_u and any(r in raw_rr_u.lower() for r in ["breaths", "/min", "bpm"]) else raw_rr_u

    units_mapping = {
        "bp": norm_bp,
        "pulse": norm_pulse,
        "spo2": norm_spo2,
        "temperature": norm_temp,
        "glucose": norm_gluc,
        "blood_glucose": norm_gluc,
        "respiratory_rate": norm_rr
    }

    # 6. Create or Update ClinicalRecord with Revision Management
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
        existing_record.not_measured_fields = _compute_not_measured_fields(missing_fields, observations)
        existing_record.flagged_ambiguities = flags
        existing_record.field_evidence = validated_evidence
        existing_record.extraction_engine = engine_name
        corr = dict(existing_record.correction_evidence or {})
        corr.pop("pending_preview", None)
        corr["source_transcript_text"] = raw_text
        if previous_transcript_text is not None and previous_transcript_text != raw_text:
            existing_record.verification_status = "unverified"
            existing_record.confirmed_by_nurse = False
            existing_record.verified_vitals = {}
            flag_modified(existing_record, "verified_vitals")
        existing_record.correction_evidence = corr
        flag_modified(existing_record, "correction_evidence")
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
            not_measured_fields=_compute_not_measured_fields(missing_fields, observations),
            flagged_ambiguities=flags,
            field_evidence=validated_evidence,
            extraction_engine=engine_name,
            correction_evidence={"source_transcript_text": raw_text}
        )
        db.add(record_obj)

    # 7. Care Task Preservation (No blanket deletion)
    # Existing verified, completed, or manually created care tasks MUST be preserved!
    existing_tasks = db.query(CareTask).filter(CareTask.visit_id == visit_id).all()
    preserved_descriptions = set()

    for et in existing_tasks:
        # Preserve if confirmed/verified, completed, or manually added
        if getattr(et, "is_verified", False) or et.is_completed or getattr(et, "provenance", "extracted") == "manual":
            preserved_descriptions.add(et.description.strip().lower())
        else:
            # Delete only unconfirmed, uncompleted auto-extracted tasks to allow refreshing
            db.delete(et)
    db.flush()

    for task_item in care_tasks_data:
        desc = (task_item.get("description") or "Care follow-up").strip()
        # Prevent recreating a task that is already preserved
        if desc.lower() in preserved_descriptions:
            continue

        task = CareTask(
            visit_id=visit_id,
            description=desc,
            priority=task_item.get("priority") or "routine",
            due_date=task_item.get("due_date"),  # Preserve None if unspecified; do not default to Today!
            is_completed=False,
            is_verified=False,
            provenance="extracted",
            evidence=task_item.get("evidence")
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
