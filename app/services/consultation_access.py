"""Operator-provisioned consultation assignments. Browser IDs never grant access."""
import json
from pathlib import Path

from fastapi import HTTPException

from app.config import settings

SCENARIOS = Path(__file__).resolve().parents[2] / "data" / "demo_transcripts.json"


def demo_scenarios():
    if not settings.DEMO_MODE:
        return []
    return json.loads(SCENARIOS.read_text(encoding="utf-8"))["synthetic_demo_transcripts"]


def require_meeting_for_patient(meeting_id, patient_uid):
    if settings.WISPR_MEETING_PATIENTS.get(meeting_id) == patient_uid:
        return
    if any(s["external_meeting_id"] == meeting_id and s["patient_uid"] == patient_uid
           for s in demo_scenarios()):
        return
    raise HTTPException(404, "Consultation unavailable.")
