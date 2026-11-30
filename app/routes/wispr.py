"""
Wispr and Consultation Integration API Routes.

Exposes endpoints for:
1. Status check for Wispr MCP connectivity.
2. Listing and retrieving consultations via runtime Wispr MCP.
3. Accessing synthetic clinical demo scenarios (labeled explicitly for demo evaluation).
4. Direct consultation import with strict backend consent enforcement.
"""

import json
import os
from typing import List, Dict, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel

from app.database import get_db
from app.models.visit import Visit
from app.models.transcript import Transcript
from app.models.audit_log import AuditLog
from app.schemas.transcript import TranscriptRead
from app.services.wispr_service import (
    get_wispr_connection_status,
    list_available_consultations,
    retrieve_meeting_transcript
)

router = APIRouter(prefix="/api/wispr", tags=["Wispr Integration"])

DEMO_DATA_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data", "demo_transcripts.json"))


class ConsultationImportRequest(BaseModel):
    visit_id: int
    source_type: str  # "wispr_mcp", "manual_import", "synthetic_demo"
    external_meeting_id: Optional[str] = None
    demo_id: Optional[str] = None
    raw_text: Optional[str] = None
    speaker_segments: Optional[List[Dict[str, Any]]] = None


@router.get("/status")
def wispr_status():
    """Return status of Wispr MCP integration without exposing sensitive tokens."""
    return get_wispr_connection_status()


@router.get("/meetings")
async def list_meetings():
    """List available consultation meetings from remote Wispr MCP (if connected)."""
    meetings = await list_available_consultations()
    return {"meetings": meetings}


@router.get("/demo-scenarios")
def get_demo_scenarios():
    """Return explicitly labelled synthetic demo scenarios for key-free evaluation."""
    if not os.path.exists(DEMO_DATA_PATH):
        raise HTTPException(status_code=404, detail="Demo transcripts file not found")
    try:
        with open(DEMO_DATA_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            # Return list of scenarios with disclaimer
            return {
                "disclaimer": "These scenarios use 100% synthetic patient dialogues for demonstration and testing purposes.",
                "scenarios": data.get("synthetic_demo_transcripts", [])
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to load demo scenarios: {e}")


@router.post("/import-consultation", response_model=TranscriptRead, status_code=status.HTTP_201_CREATED)
async def import_consultation(payload: ConsultationImportRequest, db: Session = Depends(get_db)):
    """
    Import a consultation transcript into a visit.
    Strictly enforces backend consent check: visit.consent_status must be 'given' for full consultation.
    Saves transcript as draft until Phase 3 clinical extraction.
    """
    visit = db.query(Visit).filter(Visit.id == payload.visit_id).first()
    if not visit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Visit {payload.visit_id} not found")

    if visit.status == "finalized":
        raise HTTPException(409, "Finalized documentation is locked.")

    # 1. Backend Consent Enforcement (Correction 1)
    if visit.mode == "full_consultation" and visit.consent_status != "given":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot import consultation: Patient consent has not been granted for this session."
        )

    raw_text = ""
    speaker_segments = []
    source = "wispr_notetaker"
    external_meeting_id = payload.external_meeting_id

    # 2. Handle Synthetic Demo Ingestion
    if payload.source_type == "synthetic_demo":
        if not os.path.exists(DEMO_DATA_PATH):
            raise HTTPException(status_code=404, detail="Demo scenarios dataset not found")
        with open(DEMO_DATA_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            scenarios = data.get("synthetic_demo_transcripts", [])
            matching = next((s for s in scenarios if s.get("id") == payload.demo_id), None)
            if not matching:
                raise HTTPException(status_code=404, detail=f"Demo scenario {payload.demo_id} not found")
            raw_text = matching["raw_text"]
            speaker_segments = matching.get("speaker_segments", [])
            source = "synthetic_demo_notetaker"
            external_meeting_id = matching.get("external_meeting_id")

    # 3. Handle Live Wispr MCP Retrieval
    elif payload.source_type == "wispr_mcp":
        if not payload.external_meeting_id:
            raise HTTPException(status_code=400, detail="external_meeting_id is required for live Wispr retrieval")
        # Check duplicate meeting ID across other visits
        existing_v = db.query(Visit).filter(Visit.external_meeting_id == payload.external_meeting_id, Visit.id != visit.id).first()
        if existing_v:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Meeting ID {payload.external_meeting_id} already imported in Visit #{existing_v.id}"
            )
        retrieved = await retrieve_meeting_transcript(payload.external_meeting_id)
        if not retrieved:
            raise HTTPException(status_code=502, detail="Failed to retrieve consultation transcript from Wispr MCP")
        raw_text = retrieved["raw_text"]
        speaker_segments = retrieved["speaker_segments"]
        source = "wispr_notetaker_live"

    # 4. Handle Manual / File Upload
    elif payload.source_type == "manual_import":
        if not payload.raw_text or not payload.raw_text.strip():
            raise HTTPException(status_code=400, detail="Transcript text cannot be empty")
        raw_text = payload.raw_text.strip()
        speaker_segments = payload.speaker_segments or []
        source = "manual_transcript_import"

    else:
        raise HTTPException(status_code=400, detail=f"Unsupported source_type: {payload.source_type}")

    from app.database import lock_visit
    from app.routes.transcripts import invalidate_extraction
    lock_visit(db, visit.id)
    invalidate_extraction(visit)

    # Prevent duplicate external meeting ID
    if external_meeting_id:
        visit.external_meeting_id = external_meeting_id

    # 5. Save Transcript (Draft status, Correction 7)
    existing_tx = db.query(Transcript).filter(Transcript.visit_id == visit.id).first()
    if existing_tx:
        existing_tx.raw_text = raw_text
        existing_tx.source = source
        existing_tx.speaker_segments = speaker_segments
        transcript_obj = existing_tx
    else:
        transcript_obj = Transcript(
            visit_id=visit.id,
            raw_text=raw_text,
            source=source,
            speaker_segments=speaker_segments
        )
        db.add(transcript_obj)

    # Keep visit in draft status until Phase 3 clinical entity extraction
    visit.status = "draft"

    # 6. Audit Logging
    audit = AuditLog(
        visit_id=visit.id,
        action="consultation_transcript_imported",
        actor=visit.nurse_name,
        revision=1,
        details={
            "source_type": payload.source_type,
            "source": source,
            "external_meeting_id": external_meeting_id,
            "segment_count": len(speaker_segments),
            "status": "draft"
        }
    )
    db.add(audit)
    db.commit()
    db.refresh(transcript_obj)
    return transcript_obj
