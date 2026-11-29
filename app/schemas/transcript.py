from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field


class SpeakerSegmentSchema(BaseModel):
    speaker_raw: str = Field(..., description="Original raw speaker label from Wispr (e.g. Speaker 1, Speaker 2, User)")
    inferred_role: Optional[str] = Field(None, description="Inferred or assigned clinical role: Nurse, Patient, Family, Other")
    text: str = Field(..., description="Segment text content")
    timestamp_start: Optional[str] = Field(None, description="Start offset (HH:MM:SS) if provided; null if unavailable")
    timestamp_end: Optional[str] = Field(None, description="End offset (HH:MM:SS) if provided; null if unavailable")


class TranscriptBase(BaseModel):
    raw_text: str = Field(..., min_length=1)
    source: str = Field(default="manual_import")  # "wispr_mcp", "wispr_flow", "manual_import", "web_speech"
    detected_language: Optional[str] = None
    speaker_segments: List[SpeakerSegmentSchema] = Field(default_factory=list)


class TranscriptCreate(TranscriptBase):
    visit_id: int


class TranscriptRead(TranscriptBase):
    id: int
    visit_id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
