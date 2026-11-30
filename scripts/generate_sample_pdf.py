import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from datetime import datetime, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base
import app.models  # Register all six tables before creating the synthetic database.
from app.models.patient import Patient
from app.models.visit import Visit
from app.models.transcript import Transcript
from app.models.clinical_record import ClinicalRecord
from app.models.care_task import CareTask
from app.services.pdf_generator import generate_clinical_record_pdf
from app.services.handover import generate_visit_sbar

engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool
)
Base.metadata.create_all(bind=engine)
db = sessionmaker(autocommit=False, autoflush=False, bind=engine)()

p = Patient(
    patient_uid="PAT-TEST-001",
    name="Ananya Sen",
    age=58,
    gender="Female",
    conditions=["Hypertension", "Type 2 Diabetes"],
    allergies=["Sulfonamides"]
)
db.add(p)
db.flush()

v = Visit(
    patient_id=p.id,
    nurse_name="Sister Lalita",
    visit_date=datetime.now(timezone.utc),
    mode="quick_dictation",
    status="finalized",
    consent_status="not_applicable"
)
db.add(v)
db.flush()

tx = Transcript(
    visit_id=v.id,
    raw_text="BP 132 by 84 mmHg hai. Pulse 76 bpm. SpO2 98 percent. Temperature 98.4 Fahrenheit. Patient reports mild foot pain. Wound dressing changed. Fasting glucose 118 mg/dL. RR 16 breaths/min. Paracetamol 500 mg orally administered. Metformin 500 mg twice daily with meals instructed. Inspect dressing in 24 hours tomorrow morning. Morning fasting glucose review completed; next visit.",
    source="synthetic_demo"
)
db.add(tx)

rec = ClinicalRecord(
    visit_id=v.id,
    record_revision=1,
    verification_status="finalized",
    confirmed_by_nurse=True,
    systolic_bp=132,
    diastolic_bp=84,
    pulse=76,
    spo2=98.0,
    temperature=98.4,
    blood_glucose=118.0,
    glucose_context="Fasting",
    respiratory_rate=16,
    verified_vitals={key: True for key in ("blood_pressure","pulse","spo2","temperature","blood_glucose","respiratory_rate")},
    measurement_units={"bp": "mmHg", "pulse": "bpm", "spo2": "%", "temperature": "°F", "glucose": "mg/dL", "respiratory_rate": "breaths/min"},
    symptoms=[{"description": "Mild foot pain", "severity": "mild", "source": "patient", "verified": True}],
    procedures=[{"name": "Wound dressing change", "notes": "Completed during visit", "verified": True}],
    medications_administered=[{"name": "Paracetamol", "dosage": "500 mg", "route": "oral", "verified": True}],
    medication_instructions=[{"name": "Metformin", "dosage": "500 mg", "frequency": "Twice daily with meals", "verified": True}],
    flagged_ambiguities=[],
    extraction_engine="synthetic_fixture"
)
db.add(rec)

ct1 = CareTask(
    visit_id=v.id,
    description="Inspect wound dressing in 24 hours",
    priority="routine",
    due_date="Tomorrow morning",
    is_completed=False,
    is_verified=True,
    provenance="extracted"
)
ct2 = CareTask(
    visit_id=v.id,
    description="Review morning fasting blood glucose",
    priority="urgent",
    due_date="Next visit",
    is_completed=True,
    is_verified=True,
    provenance="manual"
)
db.add(ct1)
db.add(ct2)
db.commit()

# Generate SBAR
sbar = generate_visit_sbar(v.id, db)

pdf_bytes = generate_clinical_record_pdf(v, rec, sbar=sbar)
with open("docs/sample_clinical_visit_summary.pdf", "wb") as f:
    f.write(pdf_bytes)
print("Generated docs/sample_clinical_visit_summary.pdf")