from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db, lock_visit
from app.security import require_visit, staff
from app.models.transcript import Transcript
from app.models.audit_log import AuditLog
from app.schemas.transcript import TranscriptCreate, TranscriptRead

router = APIRouter(prefix="/api/transcripts", tags=["Transcripts"])


def invalidate_extraction(visit):
    record = visit.clinical_record
    if visit.status == "finalized" or (record and record.verification_status == "finalized"):
        raise HTTPException(409, "Finalized documentation is locked.")
    if record:
        from app.routes.verification import _reset_record_verification_state
        _reset_record_verification_state(record, visit.care_tasks)
        record.correction_evidence = {k: v for k, v in (record.correction_evidence or {}).items()
                                      if k != "pending_preview"}
        record.verification_status = "awaiting_extraction"
    visit.status = "draft"


@router.post("/import", response_model=TranscriptRead, status_code=status.HTTP_201_CREATED)
def import_transcript(payload: TranscriptCreate, db: Session = Depends(get_db), user=Depends(staff)):
    """Import locally captured text into an assigned visit."""
    require_visit(db, user, payload.visit_id)
    lock_visit(db, payload.visit_id)
    visit = require_visit(db, user, payload.visit_id)
    if visit.status == "finalized" or (visit.clinical_record and visit.clinical_record.verification_status == "finalized"):
        raise HTTPException(409, "Finalized documentation is locked.")
    if visit.mode != "quick_dictation" and (visit.mode != "full_consultation" or visit.consent_status != "given"):
        raise HTTPException(400, "Patient consent was not granted for this session.")
    if visit.external_meeting_id:
        raise HTTPException(409, "Use the associated consultation to update this transcript.")
    if payload.source not in {"manual_import", "web_speech", "wispr_flow", "wispr_flow_dictation"}:
        raise HTTPException(400, "Unsupported dictation source. Use the consultation import route for meetings.")

    invalidate_extraction(visit)
    transcript = visit.transcript or Transcript(visit=visit)
    transcript.raw_text = payload.raw_text
    transcript.source = payload.source
    transcript.detected_language = payload.detected_language
    transcript.speaker_segments = [segment.model_dump() for segment in payload.speaker_segments]
    db.add(transcript)
    db.add(AuditLog(visit_id=visit.id, action="transcript_imported",
                    revision=visit.clinical_record.record_revision if visit.clinical_record else 1,
                    details={"source": payload.source, "segment_count": len(payload.speaker_segments)}))
    db.commit()
    db.refresh(transcript)
    return transcript
