from datetime import datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, ConfigDict, Field


class VitalSignUnits(BaseModel):
    bp: Optional[str] = None
    pulse: Optional[str] = None
    spo2: Optional[str] = None
    temperature: Optional[str] = None
    glucose: Optional[str] = None


class SymptomItem(BaseModel):
    description: str
    severity: Optional[str] = "moderate"
    source: Optional[str] = "patient_reported"  # "patient_reported" or "nurse_observed"
    verified: bool = False


class ObservationItem(BaseModel):
    text: str
    category: Optional[str] = "general"  # "wound", "mobility", "respiratory", "general"
    verified: bool = False


class ProcedureItem(BaseModel):
    name: str
    notes: Optional[str] = None
    verified: bool = False


class MedicationAdministeredItem(BaseModel):
    name: str
    dosage: Optional[str] = None
    route: Optional[str] = "Oral"  # "Oral", "Nebulization", "Subcutaneous", "IV", "Topical"
    time_given: Optional[str] = None
    verified: bool = False


class MedicationInstructionItem(BaseModel):
    name: str
    dosage: Optional[str] = None
    frequency: Optional[str] = None
    timing_notes: Optional[str] = None
    verified: bool = False


class AmbiguityItem(BaseModel):
    field: str
    reason: str
    raw_value: Optional[Any] = None


class ClinicalRecordBase(BaseModel):
    systolic_bp: Optional[int] = Field(None, ge=30, le=350)
    diastolic_bp: Optional[int] = Field(None, ge=20, le=250)
    pulse: Optional[int] = Field(None, ge=20, le=300)
    respiratory_rate: Optional[int] = Field(None, ge=4, le=80)
    spo2: Optional[float] = Field(None, ge=20.0, le=100.0)
    temperature: Optional[float] = Field(None, ge=30.0, le=120.0)
    blood_glucose: Optional[float] = Field(None, ge=20.0, le=1000.0)
    glucose_context: Optional[str] = Field(None, description="Fasting, Postprandial, or Random")

    measurement_units: VitalSignUnits = Field(default_factory=VitalSignUnits)
    verified_vitals: Dict[str, bool] = Field(default_factory=dict)
    symptoms: List[SymptomItem] = Field(default_factory=list)
    observations: List[ObservationItem] = Field(default_factory=list)
    procedures: List[ProcedureItem] = Field(default_factory=list)
    medications_administered: List[MedicationAdministeredItem] = Field(default_factory=list)
    medication_instructions: List[MedicationInstructionItem] = Field(default_factory=list)
    missing_fields: List[str] = Field(default_factory=list)
    flagged_ambiguities: List[AmbiguityItem] = Field(default_factory=list)

    # Minor Correction 1: field_evidence maps extracted items back to exact transcript excerpt, speaker, and timestamp
    field_evidence: Dict[str, Any] = Field(default_factory=dict)
    extraction_engine: str = "regex_fallback_demo"


class ClinicalRecordCreate(ClinicalRecordBase):
    visit_id: int


class ClinicalRecordUpdate(BaseModel):
    systolic_bp: Optional[int] = None
    diastolic_bp: Optional[int] = None
    pulse: Optional[int] = None
    respiratory_rate: Optional[int] = None
    spo2: Optional[float] = None
    temperature: Optional[float] = None
    blood_glucose: Optional[float] = None
    glucose_context: Optional[str] = None
    verified_vitals: Optional[Dict[str, bool]] = None
    symptoms: Optional[List[SymptomItem]] = None
    observations: Optional[List[ObservationItem]] = None
    procedures: Optional[List[ProcedureItem]] = None
    medications_administered: Optional[List[MedicationAdministeredItem]] = None
    medication_instructions: Optional[List[MedicationInstructionItem]] = None
    field_evidence: Optional[Dict[str, Any]] = None


class ClinicalRecordVerify(BaseModel):
    confirm_all: bool = True
    nurse_signature: str = Field(..., min_length=2)


class ClinicalRecordRead(ClinicalRecordBase):
    id: int
    visit_id: int
    record_revision: int
    verification_status: str
    confirmed_by_nurse: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
