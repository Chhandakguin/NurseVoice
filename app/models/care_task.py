from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime, ForeignKey, JSON
from sqlalchemy.orm import relationship
from app.database import Base


class CareTask(Base):
    __tablename__ = "care_tasks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    visit_id = Column(Integer, ForeignKey("visits.id", ondelete="CASCADE"), nullable=False, index=True)
    description = Column(Text, nullable=False)
    due_date = Column(String(50), nullable=True)
    priority = Column(String(20), nullable=False, default="routine")  # "urgent" or "routine"
    is_completed = Column(Boolean, nullable=False, default=False)
    is_verified = Column(Boolean, nullable=False, default=False)
    provenance = Column(String(50), nullable=False, default="extracted")  # "extracted", "manual", "voice_correction"
    evidence = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    # Relationships
    visit = relationship("Visit", back_populates="care_tasks")

    def __repr__(self):
        return f"<CareTask id={self.id} visit_id={self.visit_id} verified={self.is_verified} completed={self.is_completed}>"
