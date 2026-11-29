from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, JSON
from sqlalchemy.orm import relationship
from app.database import Base


class Transcript(Base):
    __tablename__ = "transcripts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    visit_id = Column(Integer, ForeignKey("visits.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    raw_text = Column(Text, nullable=False)
    source = Column(String(50), nullable=False, default="manual_import")  # "wispr_mcp", "wispr_flow", "manual_import", "web_speech"
    detected_language = Column(String(20), nullable=True)  # "hi", "bn", "en", "mixed"
    
    # Speaker segments: list of objects:
    # { "speaker_raw": "Speaker 1", "inferred_role": "Nurse", "text": "...", "timestamp_start": "00:00:10" | null, "timestamp_end": "00:00:25" | null }
    # Clinical rule: original speaker label preserved; never invent artificial speaker timestamps if unavailable
    speaker_segments = Column(JSON, nullable=False, default=list)
    
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    # Relationships
    visit = relationship("Visit", back_populates="transcript")

    def __repr__(self):
        return f"<Transcript id={self.id} visit_id={self.visit_id} source={self.source}>"
