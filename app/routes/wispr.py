"""Assigned consultation ingestion with consent checked at retrieval and persistence."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db, lock_visit
from app.models.audit_log import AuditLog
from app.models.transcript import Transcript
from app.models.visit import Visit
from app.routes.transcripts import invalidate_extraction
from app.schemas.transcript import SpeakerSegmentSchema, TranscriptRead
from app.security import require_patient, require_visit, staff
from app.services.consultation_access import demo_scenarios
from app.services.wispr_service import get_wispr_connection_status, retrieve_meeting_transcript

router = APIRouter(prefix="/api/wispr", tags=["Wispr Integration"], dependencies=[Depends(staff)])


class ConsultationImportRequest(BaseModel):
    visit_id: int
    source_type: Literal["wispr_mcp", "manual_import", "synthetic_demo"]
    external_meeting_id: str | None = None
    demo_id: str | None = None
    raw_text: str | None = None
    speaker_segments: list[SpeakerSegmentSchema] | None = None


@router.get("/status")
def wispr_status():
    return get_wispr_connection_status()


@router.get("/meetings")
def list_meetings(patient_id: int, user=Depends(staff), db: Session = Depends(get_db)):
    patient = require_patient(db, user, patient_id)
    # The MCP credential may see the entire clinic. Never search that directory.
    return {"meetings": [{"id": meeting, "title": "Assigned consultation"}
                         for meeting, uid in settings.WISPR_MEETING_PATIENTS.items()
                         if uid == patient.patient_uid]}


@router.get("/demo-scenarios")
def get_demo_scenarios(patient_id: int, user=Depends(staff), db: Session = Depends(get_db)):
    patient = require_patient(db, user, patient_id)
    return {
        "disclaimer": "Synthetic consultations for demonstration only.",
        "scenarios": [s for s in demo_scenarios() if s["patient_uid"] == patient.patient_uid],
    }


def _check_visit(visit):
    if visit.status == "finalized" or (visit.clinical_record and visit.clinical_record.verification_status == "finalized"):
        raise HTTPException(409, "Finalized documentation is locked.")
    if visit.mode != "full_consultation" or visit.consent_status != "given":
        raise HTTPException(400, "A full consultation visit with affirmative patient consent is required.")


def _check_meeting(db, visit, meeting_id):
    if visit.external_meeting_id and visit.external_meeting_id != meeting_id:
        raise HTTPException(409, "This visit already has an associated consultation.")
    if meeting_id and db.query(Visit.id).filter(
        Visit.external_meeting_id == meeting_id, Visit.id != visit.id
    ).first():
        raise HTTPException(409, "Consultation has already been imported.")


@router.post("/import-consultation", response_model=TranscriptRead, status_code=201)
async def import_consultation(payload: ConsultationImportRequest, db: Session = Depends(get_db), user=Depends(staff)):
    visit = require_visit(db, user, payload.visit_id)
    _check_visit(visit)
    patient_id = visit.patient_id
    patient_uid = visit.patient.patient_uid
    meeting_id = None
    if payload.source_type != "wispr_mcp" and payload.external_meeting_id:
        raise HTTPException(400, "Meeting IDs are only accepted for assigned live consultations.")
    if payload.source_type == "synthetic_demo":
        scenario = next((s for s in demo_scenarios()
                         if s["id"] == payload.demo_id and s["patient_uid"] == patient_uid), None)
        if not scenario:
            raise HTTPException(404, "Consultation unavailable.")
        raw_text, segments = scenario["raw_text"], scenario["speaker_segments"]
        meeting_id = scenario["external_meeting_id"]
        source = "synthetic_demo_notetaker"
    elif payload.source_type == "wispr_mcp":
        meeting_id = payload.external_meeting_id
        if not meeting_id or settings.WISPR_MEETING_PATIENTS.get(meeting_id) != patient_uid:
            raise HTTPException(404, "Consultation unavailable.")
        _check_meeting(db, visit, meeting_id)
        db.rollback()  # Release the read transaction before remote I/O.
        retrieved = await retrieve_meeting_transcript(meeting_id)
        if not retrieved or not (retrieved.get("raw_text") or "").strip():
            raise HTTPException(502, "Unable to retrieve a consultation transcript.")
        raw_text, segments = retrieved["raw_text"], retrieved["speaker_segments"]
        source = "wispr_notetaker_live"
    else:
        raw_text = (payload.raw_text or "").strip()
        if not raw_text:
            raise HTTPException(400, "Transcript text cannot be empty.")
        segments = [segment.model_dump() for segment in payload.speaker_segments or []]
        source = "manual_transcript_import"

    lock_visit(db, payload.visit_id)
    visit = require_visit(db, user, payload.visit_id)
    _check_visit(visit)
    if visit.patient_id != patient_id or visit.patient.patient_uid != patient_uid:
        raise HTTPException(409, "Consultation patient changed during import.")
    if payload.source_type == "wispr_mcp" and settings.WISPR_MEETING_PATIENTS.get(meeting_id) != patient_uid:
        raise HTTPException(404, "Consultation unavailable.")
    _check_meeting(db, visit, meeting_id)
    invalidate_extraction(visit)
    visit.external_meeting_id = meeting_id
    transcript = visit.transcript or Transcript(visit=visit)
    transcript.raw_text, transcript.speaker_segments, transcript.source = raw_text, segments, source
    transcript.detected_language = None
    db.add(transcript)
    db.add(AuditLog(visit_id=visit.id, action="consultation_transcript_imported",
                    revision=visit.clinical_record.record_revision if visit.clinical_record else 1,
                    details={"source": source, "external_meeting_id": meeting_id, "segment_count": len(segments)}))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Consultation association conflict.")
    db.refresh(transcript)
    return transcript
