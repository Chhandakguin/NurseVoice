from datetime import datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field
from app.schemas.transcript import TranscriptRead
from app.schemas.clinical import ClinicalRecordRead


class CareTaskBase(BaseModel):
    description: str
    due_date: Optional[str] = None
    priority: str = "routine"  # "routine" or "urgent"
    is_completed: bool = False
    is_verified: bool = False
    provenance: str = "extracted"  # "extracted", "manual", "voice_correction"
    evidence: Optional[dict] = None


class CareTaskCreate(CareTaskBase):
    visit_id: int


class CareTaskRead(CareTaskBase):
    id: int
    visit_id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AuditLogRead(BaseModel):
    id: int
    visit_id: int
    action: str
    actor: str
    revision: int
    details: Optional[dict] = None
    timestamp: datetime

    model_config = ConfigDict(from_attributes=True)


class VisitBase(BaseModel):
    patient_id: int
    nurse_name: str = "Staff Nurse"
    mode: str = "quick_dictation"  # "quick_dictation" or "full_consultation"
    consent_status: str = "not_applicable"  # "given", "refused", "not_applicable"
    external_meeting_id: Optional[str] = None


class VisitCreate(VisitBase):
    mode: Literal["quick_dictation", "full_consultation"] = "quick_dictation"
    consent_status: Literal["not_applicable", "given", "refused"] = "not_applicable"


class VisitUpdate(BaseModel):
    nurse_name: Optional[str] = None
    status: Optional[str] = None
    consent_status: Optional[str] = None


class VisitRead(VisitBase):
    id: int
    visit_date: datetime
    status: str
    created_at: datetime
    updated_at: datetime

    transcript: Optional[TranscriptRead] = None
    clinical_record: Optional[ClinicalRecordRead] = None
    care_tasks: List[CareTaskRead] = Field(default_factory=list)
    audit_logs: List[AuditLogRead] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class VisitSummary(BaseModel):
    id: int
    patient_id: int
    patient_name: Optional[str] = None
    patient_uid: Optional[str] = None
    visit_date: datetime
    nurse_name: str
    mode: str
    status: str
    consent_status: str
    external_meeting_id: Optional[str] = None
    has_transcript: bool = False
    verification_status: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)
