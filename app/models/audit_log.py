from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, JSON
from sqlalchemy.orm import relationship
from app.database import Base


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    visit_id = Column(Integer, ForeignKey("visits.id", ondelete="CASCADE"), nullable=False, index=True)
    action = Column(String(60), nullable=False)  # "consent_recorded", "extracted", "voice_correction", "manual_edit", "verification_reset", "all_verified", "finalized"
    actor = Column(String(100), nullable=False, default="Nurse")
    actor_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    revision = Column(Integer, nullable=False, default=1)
    details = Column(JSON, nullable=True)  # delta, field name, previous vs new value, etc.
    timestamp = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    # Relationships
    visit = relationship("Visit", back_populates="audit_logs")

    def __repr__(self):
        return f"<AuditLog id={self.id} visit_id={self.visit_id} action={self.action} rev={self.revision}>"
