from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db, lock_visit
from app.models.visit import Visit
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
def import_transcript(payload: TranscriptCreate, db: Session = Depends(get_db)):
    """Import a raw or speaker-segmented transcript into an existing visit."""
    lock_visit(db, payload.visit_id)
    visit = db.query(Visit).filter(Visit.id == payload.visit_id).first()
    if not visit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Visit {payload.visit_id} not found")

    # Finalized Visit Immutability Gateway
    if visit.status == "finalized":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot import or modify transcript for a finalized visit. Finalized records are permanently locked."
        )

    # Backend Consent Enforcement (Correction 1)
    if visit.mode == "full_consultation" and visit.consent_status != "given":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot import consultation transcript: Patient consent was not granted for this session."
        )

    # If transcript already exists for this visit, update or reject
    existing_tx = db.query(Transcript).filter(Transcript.visit_id == payload.visit_id).first()
    if existing_tx:
        existing_tx.raw_text = payload.raw_text
        existing_tx.source = payload.source
        existing_tx.detected_language = payload.detected_language
        existing_tx.speaker_segments = [s.model_dump() for s in payload.speaker_segments]
        invalidate_extraction(visit)
        db.commit()
        db.refresh(existing_tx)
        return existing_tx

    transcript = Transcript(
        visit_id=payload.visit_id,
        raw_text=payload.raw_text,
        source=payload.source,
        detected_language=payload.detected_language,
        speaker_segments=[s.model_dump() for s in payload.speaker_segments]
    )
    db.add(transcript)

    # Log transcript import in audit trail
    log = AuditLog(
        visit_id=visit.id,
        action="transcript_imported",
        actor=visit.nurse_name,
        revision=1,
        details={"source": payload.source, "segment_count": len(payload.speaker_segments)}
    )
    db.add(log)
    db.commit()
    db.refresh(transcript)
    return transcript
