"""
Clinical Verification & Conversational Corrections Router.

Provides:
1. POST /api/visits/{id}/verify-item: Atomic item verification with revision check and extreme acknowledgment guardrails.
2. POST /api/visits/{id}/verify-all: Bulk verification (blocks if unresolved ambiguities exist, verifies measured items).
3. POST /api/visits/{id}/correct/preview: Preview parsed correction diff without mutating record.
4. POST /api/visits/{id}/correct/apply: Apply previewed correction, rev++, verification reset, stores correction evidence.
5. POST /api/visits/{id}/clarify: Step-by-step missing field / ambiguity answer or 'Not Measured' with strict input validation.
6. POST /api/visits/{id}/finalize: Enforce verification gateway, actual item-level verification, and lock finalized record.
"""

import hashlib
import logging
from datetime import datetime, timezone
from typing import Dict, Any, List, Tuple
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.database import get_db, lock_visit
from app.models.visit import Visit
from app.models.clinical_record import ClinicalRecord
from app.models.care_task import CareTask
from app.models.audit_log import AuditLog
from app.schemas.clinical import ClinicalRecordRead
from app.schemas.verification import (
    VerifyItemPayload,
    VerifyAllPayload,
    ClarificationPayload,
    CorrectionPreviewPayload,
    CorrectionApplyPayload,
    CareTaskCompletePayload,
    FinalizePayload
)
from app.services.correction_parser import (
    parse_conversational_correction,
    CorrectionPreviewResult
)
from app.services.clinical_rules import evaluate_vitals_thresholds, evaluate_unit_ambiguities

logger = logging.getLogger("nursevoice.verification")
router = APIRouter(prefix="/api/visits", tags=["Clinical Verification"])

SUPPORTED_CLARIFICATION_FIELDS = {
    "pulse": {"kind": "number", "field": "pulse", "flag_fields": ["pulse"]},
    "temperature": {"kind": "number", "field": "temperature", "flag_fields": ["temperature"]},
    "spo2": {"kind": "number", "field": "spo2", "flag_fields": ["spo2"]},
    "blood_glucose": {"kind": "number", "field": "blood_glucose", "flag_fields": ["blood_glucose"]},
    "respiratory_rate": {"kind": "number", "field": "respiratory_rate", "flag_fields": ["respiratory_rate"]},
    "systolic_bp": {"kind": "integer", "field": "systolic_bp", "flag_fields": ["systolic_bp", "blood_pressure"]},
    "diastolic_bp": {"kind": "integer", "field": "diastolic_bp", "flag_fields": ["diastolic_bp", "blood_pressure"]},
    "glucose_context": {"kind": "glucose_context", "field": "glucose_context", "flag_fields": ["glucose_context"]},
    "temperature_unit": {"kind": "temperature_unit", "field": None, "flag_fields": ["temperature_unit", "temperature"]},
    "glucose_unit": {"kind": "glucose_unit", "field": None, "flag_fields": ["glucose_unit", "blood_glucose"]},
    "blood_pressure": {"kind": "blood_pressure", "field": None, "flag_fields": ["blood_pressure", "systolic_bp", "diastolic_bp"]}
}


def _preview_signature(visit_id: int, revision: int, command_text: str, preview: CorrectionPreviewResult) -> str:
    serial = f"{visit_id}|{revision}|{command_text.strip()}|{preview.target_field}|{preview.action}|{preview.target_category}|{preview.proposed_value}|{preview.current_value}"
    return hashlib.sha256(serial.encode("utf-8")).hexdigest()


def _clear_matching_flags(record: ClinicalRecord, field_names: List[str]):
    names = {name.lower() for name in field_names}
    record.flagged_ambiguities = [
        f for f in (record.flagged_ambiguities or [])
        if (f.get("field") or "").lower() not in names
    ]
    flag_modified(record, "flagged_ambiguities")


def _reset_record_verification_state(record: ClinicalRecord, care_tasks: List[CareTask]):
    record.verification_status = "unverified"
    record.confirmed_by_nurse = False
    record.verified_vitals = {}
    flag_modified(record, "verified_vitals")

    for s in record.symptoms or []:
        s["verified"] = False
    flag_modified(record, "symptoms")

    for o in record.observations or []:
        o["verified"] = False
    flag_modified(record, "observations")

    for p in record.procedures or []:
        p["verified"] = False
    flag_modified(record, "procedures")

    for m in record.medications_administered or []:
        m["verified"] = False
    flag_modified(record, "medications_administered")

    for mi in record.medication_instructions or []:
        mi["verified"] = False
    flag_modified(record, "medication_instructions")

    for ct in care_tasks:
        ct.is_verified = False


def _get_active_record_or_fail(visit_id: int, db: Session, expected_rev: int) -> Tuple[Visit, ClinicalRecord]:
    lock_visit(db, visit_id)
    visit = db.query(Visit).filter(Visit.id == visit_id).first()
    if not visit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Visit #{visit_id} not found.")

    if visit.status == "finalized":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot modify a finalized clinical record. Finalized records are legally immutable."
        )

    record = db.query(ClinicalRecord).filter(ClinicalRecord.visit_id == visit_id).first()
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clinical record not extracted yet.")

    if record.verification_status == "finalized":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot modify a finalized clinical record. Finalized records are legally immutable."
        )

    if record.verification_status == "awaiting_extraction":
        raise HTTPException(409, "Transcript replaced. Extract the current transcript before review.")

    # Revision check
    if record.record_revision != expected_rev:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Stale revision conflict: Expected revision {expected_rev}, but record is at revision {record.record_revision}. Please reload."
        )

    return visit, record


@router.post("/{visit_id}/verify-item")
def verify_individual_item(
    visit_id: int,
    payload: VerifyItemPayload,
    db: Session = Depends(get_db)
):
    """
    Confirms an individual extracted vital sign or clinical item.
    Requires expected_revision to guard against race conditions.
    Guards against acknowledging unknown units, conflicting readings, or unsupported evidence.
    Separates care task verification from completion.
    """
    visit, record = _get_active_record_or_fail(visit_id, db, payload.expected_revision)

    cat = payload.item_category
    key = payload.item_key

    # 1. Acknowledging an ambiguity or biological warning
    if payload.acknowledge_extreme and cat == "ambiguity":
        target_flag = None
        for f in record.flagged_ambiguities or []:
            if f.get("field") == key or key in f.get("field", ""):
                target_flag = f
                break

        if not target_flag:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Review flag for '{key}' not found."
            )

        # Verification Integrity Gateway:
        # Unknown units, conflicting readings, unsupported evidence, and missing glucose context
        # CANNOT be resolved through simple acknowledgment; they strictly require clarification or correction!
        field_lower = (target_flag.get("field") or "").lower()
        reason_lower = (target_flag.get("reason") or "").lower()
        ineligible_tokens = ["unit", "conflict", "multiple", "unsupported", "missing", "context", "evidence"]

        if any(tok in field_lower for tok in ineligible_tokens) or any(tok in reason_lower for tok in ["unit", "conflict", "multiple", "unsupported", "missing"]):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unknown units, conflicting readings, and unsupported evidence cannot be resolved through acknowledgment; explicit clarification or clinical correction is required for '{key}'."
            )

        # Eligible extreme reading alert acknowledged
        remaining_flags = []
        for f in record.flagged_ambiguities or []:
            f_copy = dict(f)
            if f_copy.get("field") == key or key in f_copy.get("field", ""):
                f_copy["acknowledged"] = True
            remaining_flags.append(f_copy)
        record.flagged_ambiguities = remaining_flags
        flag_modified(record, "flagged_ambiguities")

    elif cat == "vital":
        # Missing measurements cannot be verified as measured vitals!
        vital_val = record.systolic_bp if key == "blood_pressure" else getattr(record, key, None)
        if vital_val is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot verify unmeasured vital sign '{key}'. Only clinically measured values can be verified."
            )

        vv = dict(record.verified_vitals or {})
        vv[key] = True
        record.verified_vitals = vv
        flag_modified(record, "verified_vitals")

    elif cat == "care_task":
        task = None
        if str(key).isdigit():
            task = db.query(CareTask).filter(CareTask.id == int(key), CareTask.visit_id == visit_id).first()
        if not task:
            task = db.query(CareTask).filter(CareTask.visit_id == visit_id, CareTask.description.ilike(f"%{key}%")).first()
        if task:
            # Verification Integrity: Verifying a pending task confirms it without marking it completed!
            task.is_verified = True

    elif cat == "symptom":
        for s in record.symptoms or []:
            if s.get("description", "").lower() == key.lower():
                s["verified"] = True
        flag_modified(record, "symptoms")

    elif cat == "observation":
        for o in record.observations or []:
            if o.get("text", "").lower() == key.lower():
                o["verified"] = True
        flag_modified(record, "observations")

    elif cat == "procedure":
        for p in record.procedures or []:
            if p.get("name", "").lower() == key.lower():
                p["verified"] = True
        flag_modified(record, "procedures")

    elif cat in ["medication_administered", "medication_instruction"]:
        target_list = record.medications_administered if cat == "medication_administered" else record.medication_instructions
        for m in target_list or []:
            if m.get("name", "").lower() == key.lower():
                m["verified"] = True
        flag_modified(record, "medications_administered" if cat == "medication_administered" else "medication_instructions")

    # Evaluate if all items are now verified
    vitals_to_check = []
    if record.systolic_bp is not None: vitals_to_check.append("blood_pressure")
    if record.pulse is not None: vitals_to_check.append("pulse")
    if record.spo2 is not None: vitals_to_check.append("spo2")
    if record.temperature is not None: vitals_to_check.append("temperature")
    if record.blood_glucose is not None: vitals_to_check.append("blood_glucose")
    if record.respiratory_rate is not None: vitals_to_check.append("respiratory_rate")

    all_vitals_done = all((record.verified_vitals or {}).get(vk, False) for vk in vitals_to_check)
    all_symp_done = all(s.get("verified", False) for s in (record.symptoms or []))
    all_obs_done = all(o.get("verified", False) for o in (record.observations or []))
    all_proc_done = all(p.get("verified", False) for p in (record.procedures or []))
    all_med_admin_done = all(m.get("verified", False) for m in (record.medications_administered or []))
    all_med_inst_done = all(m.get("verified", False) for m in (record.medication_instructions or []))
    no_unack_flags = all(f.get("acknowledged", False) for f in (record.flagged_ambiguities or []))

    care_tasks = db.query(CareTask).filter(CareTask.visit_id == visit_id).all()
    all_tasks_done = all(getattr(t, "is_verified", False) for t in care_tasks)

    if (all_vitals_done and all_symp_done and all_obs_done and all_proc_done and 
        all_med_admin_done and all_med_inst_done and no_unack_flags and all_tasks_done):
        record.verification_status = "verified"
        record.confirmed_by_nurse = True

    audit = AuditLog(
        visit_id=visit_id,
        action="item_verified",
        actor="Nurse",
        revision=record.record_revision,
        details={"category": cat, "key": key, "acknowledged_extreme": payload.acknowledge_extreme}
    )
    db.add(audit)
    db.commit()
    db.refresh(record)
    return {
        "status": "item_verified",
        "revision": record.record_revision,
        "item": key,
        "verification_status": record.verification_status,
        "confirmed_by_nurse": record.confirmed_by_nurse
    }


@router.post("/{visit_id}/verify-all")
def verify_all_items(
    visit_id: int,
    payload: VerifyAllPayload,
    db: Session = Depends(get_db)
):
    """
    Affirmatively verifies all clinical items for the visit.
    BLOCKS bulk verification if ANY unresolved ambiguities or threshold warnings exist.
    Marks only measured vitals as verified.
    Confirms care tasks without completing them.
    """
    visit, record = _get_active_record_or_fail(visit_id, db, payload.expected_revision)

    # Check for unacknowledged ambiguities
    unresolved = [
        f for f in record.flagged_ambiguities or []
        if not f.get("acknowledged")
    ]
    if unresolved:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot bulk verify: {len(unresolved)} unresolved clinical review alerts/ambiguities (including unresolved extreme biological readings or missing units) require explicit nurse acknowledgment or clarification."
        )

    # Confirm all measured items
    record.verification_status = "verified"
    record.confirmed_by_nurse = True

    vv = dict(record.verified_vitals or {})
    if record.systolic_bp is not None: vv["blood_pressure"] = True
    if record.pulse is not None: vv["pulse"] = True
    if record.spo2 is not None: vv["spo2"] = True
    if record.temperature is not None: vv["temperature"] = True
    if record.blood_glucose is not None: vv["blood_glucose"] = True
    if record.respiratory_rate is not None: vv["respiratory_rate"] = True
    record.verified_vitals = vv
    flag_modified(record, "verified_vitals")

    for s in record.symptoms or []:
        s["verified"] = True
    flag_modified(record, "symptoms")

    for o in record.observations or []:
        o["verified"] = True
    flag_modified(record, "observations")

    for p in record.procedures or []:
        p["verified"] = True
    flag_modified(record, "procedures")

    for m in record.medications_administered or []:
        m["verified"] = True
    flag_modified(record, "medications_administered")

    for mi in record.medication_instructions or []:
        mi["verified"] = True
    flag_modified(record, "medication_instructions")

    # Confirm care tasks
    care_tasks = db.query(CareTask).filter(CareTask.visit_id == visit_id).all()
    for ct in care_tasks:
        ct.is_verified = True

    audit = AuditLog(
        visit_id=visit_id,
        action="all_verified",
        actor="Nurse",
        revision=record.record_revision,
        details={"signature": payload.nurse_signature, "all_confirmed": True}
    )
    db.add(audit)
    db.commit()
    db.refresh(record)
    return {"status": "verified", "revision": record.record_revision, "confirmed_by_nurse": True}


@router.post("/{visit_id}/correct/preview", response_model=CorrectionPreviewResult)
def preview_conversational_correction(
    visit_id: int,
    payload: CorrectionPreviewPayload,
    db: Session = Depends(get_db)
):
    """
    Parses conversational voice or text command and displays the proposed diff.
    Rejects unsupported or ambiguous commands without mutating the record.
    """
    lock_visit(db, visit_id)
    visit = db.query(Visit).filter(Visit.id == visit_id).first()
    if not visit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Visit not found")

    if visit.status == "finalized":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot modify a finalized clinical record. Finalized records are legally immutable."
        )

    record = visit.clinical_record
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Record not found")

    if record.verification_status in ("awaiting_extraction", "finalized"):
        raise HTTPException(409, "Record unavailable for correction.")

    preview = parse_conversational_correction(payload.command_text, record.__dict__)
    if not preview.is_valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=preview.explanation
        )
    signature = _preview_signature(visit_id, record.record_revision, payload.command_text, preview)
    corr_ev = dict(record.correction_evidence or {})
    corr_ev["pending_preview"] = {
        "visit_id": visit_id,
        "revision": record.record_revision,
        "command_text": payload.command_text.strip(),
        "target_field": preview.target_field,
        "action": preview.action,
        "target_category": preview.target_category,
        "proposed_value": preview.proposed_value,
        "current_value": preview.current_value,
        "signature": signature,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }
    record.correction_evidence = corr_ev
    flag_modified(record, "correction_evidence")
    db.commit()
    return preview


@router.post("/{visit_id}/correct/apply")
def apply_conversational_correction(
    visit_id: int,
    payload: CorrectionApplyPayload,
    db: Session = Depends(get_db)
):
    """
    Applies confirmed correction.
    - Requires explicit preview confirmation.
    - Resets verification flags.
    - Increments record_revision.
    - Stores nurse correction evidence separately from original transcript evidence.
    """
    visit, record = _get_active_record_or_fail(visit_id, db, payload.expected_revision)

    if not payload.preview_confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit preview confirmation is required before applying clinical correction."
        )

    preview = parse_conversational_correction(payload.command_text, record.__dict__)
    if not preview.is_valid:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=preview.explanation)

    pending_preview = (record.correction_evidence or {}).get("pending_preview")
    expected_signature = _preview_signature(visit_id, record.record_revision, payload.command_text, preview)
    if not pending_preview:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Clinical correction apply failed: no valid preview is bound to this visit, revision, command, and proposed change."
        )
    if (
        pending_preview.get("visit_id") != visit_id
        or pending_preview.get("revision") != record.record_revision
        or pending_preview.get("command_text") != payload.command_text.strip()
        or pending_preview.get("signature") != expected_signature
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Clinical correction apply failed: preview does not match the current visit, revision, command, or proposed change."
        )

    new_rev = record.record_revision + 1
    record.record_revision = new_rev

    care_tasks = db.query(CareTask).filter(CareTask.visit_id == visit_id).all()
    _reset_record_verification_state(record, care_tasks)

    # Apply parsed change
    prev_val = getattr(record, preview.target_field, None)
    units = dict(record.measurement_units or {})

    if preview.target_field == "pulse":
        record.pulse = int(preview.proposed_value)
        if preview.proposed_unit:
            units["pulse"] = preview.proposed_unit
    elif preview.target_field == "blood_pressure":
        bp_dict = preview.proposed_value
        record.systolic_bp = int(bp_dict.get("systolic_bp"))
        record.diastolic_bp = int(bp_dict.get("diastolic_bp"))
        if preview.proposed_unit:
            units["bp"] = preview.proposed_unit
    elif preview.target_field == "spo2":
        record.spo2 = float(preview.proposed_value)
        if preview.proposed_unit:
            units["spo2"] = preview.proposed_unit
    elif preview.target_field == "temperature":
        record.temperature = float(preview.proposed_value)
        if preview.proposed_unit:
            units["temperature"] = preview.proposed_unit
    elif preview.target_field == "blood_glucose":
        g_dict = preview.proposed_value
        record.blood_glucose = float(g_dict.get("blood_glucose")) if g_dict.get("blood_glucose") else None
        record.glucose_context = g_dict.get("glucose_context")
        if preview.proposed_unit:
            units["glucose"] = preview.proposed_unit
    elif preview.target_field == "respiratory_rate":
        record.respiratory_rate = int(preview.proposed_value)
    elif preview.action == "add" and preview.target_category == "medication":
        current_instrs = list(record.medication_instructions or [])
        current_instrs.append(preview.proposed_value)
        record.medication_instructions = current_instrs
        flag_modified(record, "medication_instructions")
    elif preview.action == "remove" and preview.target_category == "symptom":
        record.symptoms = [s for s in record.symptoms or [] if preview.current_value.lower() not in s.get("description", "").lower()]
        flag_modified(record, "symptoms")

    record.measurement_units = units
    flag_modified(record, "measurement_units")

    # Store separate Nurse Correction Evidence (Preserves original field_evidence intact)
    corr_ev = dict(record.correction_evidence or {})
    corr_ev.pop("pending_preview", None)
    corr_ev[preview.target_field] = {
        "corrected_value": preview.proposed_value,
        "previous_value": prev_val,
        "command_text": payload.command_text,
        "excerpt": payload.command_text,
        "revision": new_rev,
        "source": "nurse_correction",
        "timestamp": datetime.now(timezone.utc).isoformat()
    }
    record.correction_evidence = corr_ev
    flag_modified(record, "correction_evidence")

    # Re-evaluate thresholds on updated vitals
    vitals_dict = {
        "systolic_bp": record.systolic_bp,
        "diastolic_bp": record.diastolic_bp,
        "pulse": record.pulse,
        "spo2": record.spo2,
        "temperature": record.temperature,
        "blood_glucose": record.blood_glucose,
        "glucose_context": record.glucose_context,
        "respiratory_rate": record.respiratory_rate
    }
    flags = []
    flags.extend(evaluate_vitals_thresholds(vitals_dict, record.measurement_units))
    flags.extend(evaluate_unit_ambiguities(vitals_dict, record.measurement_units))
    related = {preview.target_field}
    if preview.target_field == "blood_pressure":
        related.update(("systolic_bp", "diastolic_bp"))
    retained = [flag for flag in record.flagged_ambiguities or [] if flag.get("field") not in related]
    record.flagged_ambiguities = retained + [flag for flag in flags if flag.get("field") in related]
    flag_modified(record, "flagged_ambiguities")

    # Log audit entry
    audit = AuditLog(
        visit_id=visit_id,
        action="voice_correction",
        actor="Nurse",
        revision=new_rev,
        details={
            "command": payload.command_text,
            "target": preview.target_field,
            "diff": preview.explanation,
            "verification_reset": True
        }
    )
    db.add(audit)
    db.commit()
    db.refresh(record)

    return {
        "status": "correction_applied",
        "new_revision": new_rev,
        "new_pulse": record.pulse,
        "verification_status": "unverified",
        "explanation": preview.explanation
    }


@router.post("/{visit_id}/clarify")
def clarify_missing_or_ambiguous_field(
    visit_id: int,
    payload: ClarificationPayload,
    db: Session = Depends(get_db)
):
    """
    Step-by-step missing field / ambiguity answering endpoint.
    Accepts explicit 'Not Measured' responses with clinical rationale.
    Validates input strictly: invalid clarification inputs are rejected without modifying records or clearing flags.
    Resets verification flags upon modification.
    """
    visit, record = _get_active_record_or_fail(visit_id, db, payload.expected_revision)
    field = payload.field

    spec = SUPPORTED_CLARIFICATION_FIELDS.get(field)
    if not spec:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported clarification field '{field}'."
        )

    if payload.not_measured:
        if not payload.clinical_rationale or not payload.clinical_rationale.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A clinical rationale is strictly required when marking a field as 'Not Measured'."
            )
        # Remove from missing fields; annotate rationale
        missing = [m for m in record.missing_fields or [] if m != field]
        record.missing_fields = missing
        not_measured = dict(getattr(record, "not_measured_fields", {}) or {})
        not_measured[field] = True
        setattr(record, "not_measured_fields", not_measured)
        flag_modified(record, "not_measured_fields")
        obs = list(record.observations or [])
        obs.append({
            "text": f"{field.replace('_', ' ').title()} not measured during visit: {payload.clinical_rationale.strip()}.",
            "category": "general",
            "verified": True
        })
        record.observations = obs
        flag_modified(record, "observations")
        flag_modified(record, "missing_fields")
        _clear_matching_flags(record, spec["flag_fields"])
    else:
        if not payload.value or not str(payload.value).strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Clarification value for '{field}' cannot be empty."
            )
        val_str = str(payload.value).strip()
        val_lower = val_str.lower()
        not_measured = dict(getattr(record, "not_measured_fields", {}) or {})
        if field in not_measured:
            del not_measured[field]
            setattr(record, "not_measured_fields", not_measured)
            flag_modified(record, "not_measured_fields")

        if spec["kind"] == "glucose_context":
            if val_lower not in ["fasting", "postprandial", "random", "pp"]:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid glucose context. Must be Fasting, Postprandial, or Random."
                )
            if val_lower in ["fasting", "fast"]:
                record.glucose_context = "Fasting"
            elif val_lower in ["postprandial", "pp"]:
                record.glucose_context = "Postprandial"
            elif val_lower == "random":
                record.glucose_context = "Random"

        elif spec["kind"] == "temperature_unit":
            units = dict(record.measurement_units or {})
            if val_lower in ["°f", "fahrenheit", "f"]:
                units["temperature"] = "°F"
            elif val_lower in ["°c", "celsius", "c"]:
                units["temperature"] = "°C"
            else:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid temperature unit. Must be °F or °C."
                )
            record.measurement_units = units
            flag_modified(record, "measurement_units")

        elif spec["kind"] == "glucose_unit":
            units = dict(record.measurement_units or {})
            if val_lower == "mg/dl":
                units["glucose"] = "mg/dL"
            elif val_lower == "mmol/l":
                units["glucose"] = "mmol/L"
            else:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid glucose unit. Must be mg/dL or mmol/L."
                )
            record.measurement_units = units
            flag_modified(record, "measurement_units")

        elif spec["kind"] == "blood_pressure":
            bp_match = None
            import re
            bp_match = re.match(r"^\s*(\d{2,3})\s*(?:/|by|over|-)+\s*(\d{2,3})\s*$", val_str, re.IGNORECASE)
            if not bp_match:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Blood pressure clarification must be formatted as systolic/diastolic."
                )
            record.systolic_bp = int(bp_match.group(1))
            record.diastolic_bp = int(bp_match.group(2))

        else:
            try:
                num_val = float(val_str)
                if spec["kind"] == "integer":
                    num_val = int(num_val)
                setattr(record, spec["field"], num_val)
            except (ValueError, TypeError):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid value '{val_str}' for clinical field '{field}'."
                )

        _clear_matching_flags(record, spec["flag_fields"])

    # Increment revision and reset verification upon clarification mutation
    new_rev = record.record_revision + 1
    record.record_revision = new_rev
    care_tasks = db.query(CareTask).filter(CareTask.visit_id == visit_id).all()
    _reset_record_verification_state(record, care_tasks)

    audit = AuditLog(
        visit_id=visit_id,
        action="clarification_recorded",
        actor="Nurse",
        revision=new_rev,
        details={
            "field": field,
            "value": payload.value,
            "not_measured": payload.not_measured,
            "rationale": payload.clinical_rationale
        }
    )
    db.add(audit)
    db.commit()
    db.refresh(record)

    return {"status": "clarification_recorded", "new_revision": new_rev, "field": field}


@router.post("/{visit_id}/care-tasks/{task_id}/complete")
def complete_care_task(
    visit_id: int,
    task_id: int,
    payload: CareTaskCompletePayload,
    db: Session = Depends(get_db)
):
    """Marks a care task completed without auto-verifying the task or altering finalized records."""
    visit, record = _get_active_record_or_fail(visit_id, db, payload.expected_revision)
    task = db.query(CareTask).filter(CareTask.id == task_id, CareTask.visit_id == visit_id).first()
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Care task not found for this visit.")

    if not task.is_verified:
        raise HTTPException(409, "Verify the care task before completing it.")
    if task.is_completed:
        return {"status": "care_task_completed", "task_id": task.id, "visit_id": visit.id,
                "is_verified": True, "is_completed": True}
    task.is_completed = True
    audit = AuditLog(
        visit_id=visit.id,
        action="care_task_completed",
        actor="Nurse",
        revision=record.record_revision,
        details={"task_id": task.id, "description": task.description, "is_verified": task.is_verified, "is_completed": True}
    )
    db.add(audit)
    db.commit()
    db.refresh(task)
    return {"status": "care_task_completed", "task_id": task.id, "visit_id": visit.id, "is_verified": task.is_verified, "is_completed": task.is_completed}


@router.post("/{visit_id}/finalize")
def finalize_visit_documentation(
    visit_id: int,
    payload: FinalizePayload,
    db: Session = Depends(get_db)
):
    """
    Finalizes visit documentation and locks record revision.
    Validates actual item-level verification before finalization.
    Enforces affirmative revision confirmation.
    """
    visit, record = _get_active_record_or_fail(visit_id, db, payload.expected_revision)

    # 1. Verification status flag check
    if record.verification_status != "verified" or not record.confirmed_by_nurse:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot finalize visit: Record is currently unverified. Nurse must confirm all extracted observations before final lock."
        )

    # 2. Check for unresolved ambiguities or alerts
    unresolved = [
        f for f in record.flagged_ambiguities or []
        if not f.get("acknowledged")
    ]
    if unresolved:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot finalize: {len(unresolved)} unresolved clinical review alerts/ambiguities require explicit nurse acknowledgment or clarification."
        )

    # 3. Item-level verification validation
    # All measured vitals must be verified
    vv = record.verified_vitals or {}
    measured_vitals = []
    if record.systolic_bp is not None: measured_vitals.append("blood_pressure")
    if record.pulse is not None: measured_vitals.append("pulse")
    if record.spo2 is not None: measured_vitals.append("spo2")
    if record.temperature is not None: measured_vitals.append("temperature")
    if record.blood_glucose is not None: measured_vitals.append("blood_glucose")
    if record.respiratory_rate is not None: measured_vitals.append("respiratory_rate")

    unverified_vitals = [v for v in measured_vitals if not vv.get(v)]
    if unverified_vitals:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot finalize: Measured vitals {unverified_vitals} remain unverified."
        )

    # All symptoms, observations, procedures, and medications must be verified
    for s in record.symptoms or []:
        if not s.get("verified"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Cannot finalize: Symptom '{s.get('description')}' is unverified.")
    for o in record.observations or []:
        if not o.get("verified"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Cannot finalize: Observation '{o.get('text')}' is unverified.")
    for p in record.procedures or []:
        if not p.get("verified"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Cannot finalize: Procedure '{p.get('name')}' is unverified.")
    for m in record.medications_administered or []:
        if not m.get("verified"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Cannot finalize: Medication '{m.get('name')}' is unverified.")
    for mi in record.medication_instructions or []:
        if not mi.get("verified"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Cannot finalize: Instruction '{mi.get('name')}' is unverified.")

    # All care tasks must be verified
    tasks = db.query(CareTask).filter(CareTask.visit_id == visit_id).all()
    for t in tasks:
        if not getattr(t, "is_verified", False):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Cannot finalize: Care task '{t.description}' is unverified.")

    # Transition to finalized status
    visit.status = "finalized"
    record.verification_status = "finalized"

    audit = AuditLog(
        visit_id=visit_id,
        action="finalized",
        actor="Nurse",
        revision=record.record_revision,
        details={"finalized": True, "notes": payload.nurse_notes}
    )
    db.add(audit)
    db.commit()
    db.refresh(visit)
    db.refresh(record)

    return {
        "status": "finalized",
        "visit_id": visit.id,
        "final_revision": record.record_revision,
        "message": "Clinical record finalized and permanently locked."
    }
