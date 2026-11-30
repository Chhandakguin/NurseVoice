from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from app.database import Base


class Visit(Base):
    __tablename__ = "visits"

    id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    visit_date = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    nurse_name = Column(String(100), nullable=False, default="Staff Nurse")
    staff_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    mode = Column(String(30), nullable=False, default="quick_dictation")  # "quick_dictation" or "full_consultation"
    consent_status = Column(String(20), nullable=False, default="not_applicable")  # "given", "refused", "not_applicable"
    
    # Unique constraint prevents duplicate Wispr meeting imports (Correction 3)
    external_meeting_id = Column(String(100), unique=True, nullable=True, index=True)
    
    status = Column(String(30), nullable=False, default="draft")  # "draft", "in_review", "verified", "finalized"
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    # Relationships
    patient = relationship("Patient", back_populates="visits")
    transcript = relationship("Transcript", back_populates="visit", uselist=False, cascade="all, delete-orphan")
    clinical_record = relationship("ClinicalRecord", back_populates="visit", uselist=False, cascade="all, delete-orphan")
    care_tasks = relationship("CareTask", back_populates="visit", cascade="all, delete-orphan")
    audit_logs = relationship("AuditLog", back_populates="visit", cascade="all, delete-orphan", order_by="AuditLog.timestamp")

    def __repr__(self):
        return f"<Visit id={self.id} patient_id={self.patient_id} mode={self.mode} status={self.status}>"
