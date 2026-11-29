import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import IntegrityError

from app.database import Base
from app.models.patient import Patient
from app.models.visit import Visit
from app.models.transcript import Transcript
from app.models.clinical_record import ClinicalRecord
from app.models.care_task import CareTask
from app.models.audit_log import AuditLog

# In-memory SQLite for testing
TEST_DB_URL = "sqlite:///:memory:"


@pytest.fixture
def db_session():
    engine = create_engine(TEST_DB_URL, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


def test_create_patient(db_session):
    """Verify synthetic patient creation and attributes."""
    patient = Patient(
        patient_uid="SYN-PAT-TEST",
        name="Test Patient",
        age=65,
        gender="Female",
        conditions=["Hypertension"],
        allergies=["Penicillin"]
    )
    db_session.add(patient)
    db_session.commit()

    saved = db_session.query(Patient).filter(Patient.patient_uid == "SYN-PAT-TEST").first()
    assert saved is not None
    assert saved.name == "Test Patient"
    assert "Hypertension" in saved.conditions
    assert saved.allergies == ["Penicillin"]


def test_unique_patient_uid(db_session):
    """Verify unique constraint on patient_uid."""
    p1 = Patient(patient_uid="SYN-DUP-01", name="P1", age=50, gender="Male")
    p2 = Patient(patient_uid="SYN-DUP-01", name="P2", age=55, gender="Female")
    db_session.add(p1)
    db_session.commit()

    db_session.add(p2)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_prevent_duplicate_wispr_meeting_import(db_session):
    """Minor Correction 3: Prevent duplicate Wispr meeting imports via external_meeting_id."""
    patient = Patient(patient_uid="SYN-PAT-MEET", name="Meet Patient", age=60, gender="Male")
    db_session.add(patient)
    db_session.commit()

    v1 = Visit(patient_id=patient.id, mode="full_consultation", external_meeting_id="wispr-meet-unique-123")
    v2 = Visit(patient_id=patient.id, mode="full_consultation", external_meeting_id="wispr-meet-unique-123")

    db_session.add(v1)
    db_session.commit()

    db_session.add(v2)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_clinical_record_with_field_evidence(db_session):
    """Minor Correction 1: Verify field_evidence JSON on ClinicalRecord."""
    patient = Patient(patient_uid="SYN-PAT-REC", name="Record Patient", age=70, gender="Male")
    db_session.add(patient)
    db_session.commit()

    visit = Visit(patient_id=patient.id, mode="quick_dictation")
    db_session.add(visit)
    db_session.commit()

    evidence = {
        "systolic_bp": {"excerpt": "BP is 138/86", "speaker": "Speaker 1", "role": "Nurse", "timestamp": "00:00:16"},
        "pulse": {"excerpt": "pulse 82 bpm", "speaker": "Speaker 1", "role": "Nurse", "timestamp": "00:00:16"}
    }

    record = ClinicalRecord(
        visit_id=visit.id,
        record_revision=1,
        verification_status="unverified",
        confirmed_by_nurse=False,
        systolic_bp=138,
        diastolic_bp=86,
        pulse=82,
        spo2=97.0,
        field_evidence=evidence
    )
    db_session.add(record)
    db_session.commit()

    saved_rec = db_session.query(ClinicalRecord).filter(ClinicalRecord.visit_id == visit.id).first()
    assert saved_rec is not None
    assert saved_rec.systolic_bp == 138
    assert saved_rec.field_evidence["systolic_bp"]["excerpt"] == "BP is 138/86"
    assert saved_rec.verification_status == "unverified"
    assert saved_rec.confirmed_by_nurse is False


def test_cascade_delete_visit(db_session):
    """Deleting a visit should cascade-delete transcripts, clinical records, care tasks, and audit logs."""
    patient = Patient(patient_uid="SYN-PAT-CAS", name="Cascade Patient", age=45, gender="Female")
    db_session.add(patient)
    db_session.commit()

    visit = Visit(patient_id=patient.id)
    db_session.add(visit)
    db_session.commit()

    transcript = Transcript(visit_id=visit.id, raw_text="Sample text", source="manual_import")
    record = ClinicalRecord(visit_id=visit.id, systolic_bp=120)
    task = CareTask(visit_id=visit.id, description="Check vitals tomorrow")
    log = AuditLog(visit_id=visit.id, action="created", actor="Nurse", revision=1)

    db_session.add_all([transcript, record, task, log])
    db_session.commit()

    assert db_session.query(Transcript).filter(Transcript.visit_id == visit.id).count() == 1
    assert db_session.query(CareTask).filter(CareTask.visit_id == visit.id).count() == 1

    # Delete visit
    db_session.delete(visit)
    db_session.commit()

    assert db_session.query(Transcript).filter(Transcript.visit_id == visit.id).count() == 0
    assert db_session.query(ClinicalRecord).filter(ClinicalRecord.visit_id == visit.id).count() == 0
    assert db_session.query(CareTask).filter(CareTask.visit_id == visit.id).count() == 0
    assert db_session.query(AuditLog).filter(AuditLog.visit_id == visit.id).count() == 0
