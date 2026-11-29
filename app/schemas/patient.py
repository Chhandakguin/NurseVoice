from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field


class PatientBase(BaseModel):
    patient_uid: str = Field(..., description="Unique synthetic patient identifier, e.g. SYN-PAT-101")
    name: str = Field(..., min_length=2, max_length=120)
    age: int = Field(..., ge=0, le=130)
    gender: str = Field(..., min_length=1, max_length=20)
    phone: Optional[str] = None
    address: Optional[str] = None
    conditions: List[str] = Field(default_factory=list)
    allergies: List[str] = Field(default_factory=list)
    attending_physician: Optional[str] = None
    emergency_contact: Optional[str] = None


class PatientCreate(PatientBase):
    pass


class PatientRead(PatientBase):
    id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PatientSummary(BaseModel):
    id: int
    patient_uid: str
    name: str
    age: int
    gender: str
    conditions: List[str]
    allergies: List[str]
    visit_count: int = 0
    latest_visit_date: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)
