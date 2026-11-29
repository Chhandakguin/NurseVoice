from datetime import datetime, timezone
from sqlalchemy import Column, Integer, Float, String, Boolean, DateTime, ForeignKey, JSON
from sqlalchemy.orm import relationship
from app.database import Base


class ClinicalRecord(Base):
    __tablename__ = "clinical_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    visit_id = Column(Integer, ForeignKey("visits.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    
    # Audit & Verification Gates
    record_revision = Column(Integer, nullable=False, default=1)
    verification_status = Column(String(30), nullable=False, default="unverified")  # "unverified", "in_review", "verified", "finalized"
    confirmed_by_nurse = Column(Boolean, nullable=False, default=False)
    verified_vitals = Column(JSON, nullable=False, default=dict)  # Persists individual vital sign verification: {"blood_pressure": True, ...}
    
    # Extracted Vitals
    systolic_bp = Column(Integer, nullable=True)
    diastolic_bp = Column(Integer, nullable=True)
    pulse = Column(Integer, nullable=True)
    respiratory_rate = Column(Integer, nullable=True)
    spo2 = Column(Float, nullable=True)
    temperature = Column(Float, nullable=True)
    blood_glucose = Column(Float, nullable=True)
    glucose_context = Column(String(30), nullable=True)  # "Fasting", "Postprandial", "Random"
    
    # Explicit measurement units mapping: e.g. {"bp": "mmHg", "pulse": "bpm", "spo2": "%", "temperature": "°F", "glucose": "mg/dL"}
    measurement_units = Column(JSON, nullable=False, default=lambda: {
        "bp": "mmHg", "pulse": "bpm", "spo2": "%", "temperature": "°F", "glucose": "mg/dL"
    })
    
    # Clinical Observations (Structured Lists)
    symptoms = Column(JSON, nullable=False, default=list)        # list of {description, severity, source, verified}
    observations = Column(JSON, nullable=False, default=list)    # list of {text, category, verified}
    procedures = Column(JSON, nullable=False, default=list)      # list of {name, notes, verified}
    
    # Clinical Distinction: Administered on-site vs Instructions for patient
    medications_administered = Column(JSON, nullable=False, default=list)  # list of {name, dosage, route, time_given, verified}
    medication_instructions = Column(JSON, nullable=False, default=list)   # list of {name, dosage, frequency, timing_notes, verified}
    
    # Review Flags & Missing Elements
    missing_fields = Column(JSON, nullable=False, default=list)        # list of strings: ["temperature", "glucose_context"]
    flagged_ambiguities = Column(JSON, nullable=False, default=list)   # list of {field, reason, raw_value}
    
    # Traceability Evidence (Minor Correction 1)
    # Maps extracted fields directly to transcript excerpts, speaker label, and timestamp
    # e.g. {"systolic_bp": {"excerpt": "BP 138/86", "speaker": "Speaker 1", "role": "Nurse", "timestamp": "00:00:16"}}
    field_evidence = Column(JSON, nullable=False, default=dict)

    # Nurse Conversational Correction Evidence
    # Stores correction command, diff, and revision metadata separately from original transcript evidence
    correction_evidence = Column(JSON, nullable=False, default=dict)
    not_measured_fields = Column(JSON, nullable=False, default=dict)
    
    extraction_engine = Column(String(30), nullable=False, default="regex_fallback_demo")  # "gemini" or "regex_fallback_demo"
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    # Relationships
    visit = relationship("Visit", back_populates="clinical_record")

    def __repr__(self):
        return f"<ClinicalRecord id={self.id} visit_id={self.visit_id} rev={self.record_revision} status={self.verification_status}>"
