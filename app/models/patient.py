from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Text, DateTime, JSON
from sqlalchemy.orm import relationship
from app.database import Base


class Patient(Base):
    __tablename__ = "patients"

    id = Column(Integer, primary_key=True, autoincrement=True)
    patient_uid = Column(String(32), unique=True, nullable=False, index=True)
    name = Column(String(120), nullable=False)
    age = Column(Integer, nullable=False)
    gender = Column(String(20), nullable=False)
    phone = Column(String(30), nullable=True)
    address = Column(Text, nullable=True)
    conditions = Column(JSON, nullable=False, default=list)  # list of strings
    allergies = Column(JSON, nullable=False, default=list)   # list of strings
    attending_physician = Column(String(120), nullable=True)
    emergency_contact = Column(String(120), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    # Relationships
    visits = relationship("Visit", back_populates="patient", cascade="all, delete-orphan", order_by="desc(Visit.visit_date)")

    def __repr__(self):
        return f"<Patient {self.patient_uid}: {self.name}>"
