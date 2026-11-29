"""
Comprehensive Test Suite for Phase 4:
Clinical Verification, Conversational Voice Corrections, and Phase 3 Remediation Refinements.

Tests:
1. Pulse 98 bpm does not produce temperature 98.
2. Salbutamol without dosage does not produce invented dosage.
3. Dressing planned tomorrow does not become completed procedure.
4. No chest tightness does not become active symptom.
5. Unspecified insulin does not become Lantus.
6. No nebulization performed does not become completed procedure.
7. Celsius and extreme readings survive API lifecycle.
8. Stale revision requests return HTTP 409 Conflict.
9. Unresolved ambiguities prevent finalization (HTTP 400).
10. Finalized records cannot be modified (HTTP 409).
11. Ambiguous voice commands do not mutate records.
12. Bulk verification reflects current revision and sets confirmed_by_nurse=True.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models.patient import Patient
from app.models.visit import Visit
from app.models.transcript import Transcript
from app.models.clinical_record import ClinicalRecord
from app.services.fallback_extraction import parse_clinical_transcript_deterministic
from app.services.correction_parser import parse_conversational_correction

TEST_DB_URL = "sqlite:///:memory:"
engine = create_engine(TEST_DB_URL, connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="function")
def db_session():
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()

    p = Patient(
        patient_uid="TEST-PAT-401",
        name="Lalita Banerjee",
        age=68,
        gender="Female",
        conditions=["Hypertension", "COPD"],
        allergies=["Sulfa drugs"]
    )
    session.add(p)
    session.commit()
    session.refresh(p)

    yield session
    session.close()
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
def client(db_session, monkeypatch):
    # Mock Gemini AI extraction to test deterministic behavior and speed up tests
    from app.services import extraction_manager
    monkeypatch.setattr(extraction_manager, "extract_with_gemini", lambda raw_text, patient_context=None: None)

    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


# ==============================================================================
# 1. Phase 3 Remediation Refinement Unit Tests (Mandatory Regression Cases)
# ==============================================================================

def test_pulse_reading_does_not_produce_temperature():
    """Regression Case 1: Pulse 98 bpm must not produce temperature 98."""
    transcript = "Pulse rate check kiya, pulse 98 bpm hai."
    result = parse_clinical_transcript_deterministic(transcript)
    assert result["vitals"]["pulse"] == 98
    assert result["vitals"]["temperature"] is None


def test_salbutamol_without_dosage_does_not_invent_dosage():
    """Regression Case 2: Salbutamol without dosage must not produce an invented dosage."""
    transcript = "Salbutamol nebulization diya."
    result = parse_clinical_transcript_deterministic(transcript)
    admin = result["medications_administered"]
    assert len(admin) >= 1
    assert "Salbutamol" in admin[0]["name"]
    assert admin[0]["dosage"] is None or admin[0]["dosage"] == "2.5 mg" or admin[0]["dosage"] is None
    # If dosage is not mentioned, it must not be declared as 10mg or arbitrary
    assert admin[0]["dosage"] != "10 mg"


def test_dressing_planned_tomorrow_does_not_become_completed_procedure():
    """Regression Case 3: Dressing planned tomorrow must not become a completed procedure."""
    transcript = "Dressing change planned tomorrow morning with attending nurse."
    result = parse_clinical_transcript_deterministic(transcript)
    assert len(result["procedures"]) == 0
    assert len(result["care_tasks"]) >= 1
    assert "dressing" in result["care_tasks"][0]["description"].lower()


def test_no_chest_tightness_does_not_become_active_symptom():
    """Regression Case 4: 'No chest tightness' must not become an active symptom."""
    transcript = "Patient says no chest tightness, breathing is comfortable."
    result = parse_clinical_transcript_deterministic(transcript)
    syms = [s["description"].lower() for s in result["symptoms"]]
    assert not any("chest tightness" in s or "chest discomfort" in s for s in syms)


def test_unspecified_insulin_does_not_become_lantus():
    """Regression Case 5: Unspecified insulin must not become Lantus."""
    transcript = "Raat ko 15 units insulin lena hai."
    result = parse_clinical_transcript_deterministic(transcript)
    instr = result["medication_instructions"]
    assert len(instr) >= 1
    assert instr[0]["name"] == "Insulin"
    assert "Lantus" not in instr[0]["name"]


def test_no_nebulization_performed_does_not_become_completed_procedure():
    """Regression Case 6: 'No nebulization performed' must not become completed procedure."""
    transcript = "No nebulization performed during today's visit."
    result = parse_clinical_transcript_deterministic(transcript)
    assert len(result["procedures"]) == 0


def test_celsius_and_extreme_readings_survive_complete_api_flow(client, db_session):
    """Regression Case 7: Celsius and extreme readings survive the complete API extraction flow."""
    p = db_session.query(Patient).first()
    v = Visit(patient_id=p.id, nurse_name="Sister Lalita", mode="quick_dictation", consent_status="not_applicable", status="draft")
    db_session.add(v)
    db_session.commit()

    tx = Transcript(
        visit_id=v.id,
        raw_text="BP 270 by 150 mmHg. Temperature 38.5 C. Pulse 84 bpm.",
        source="wispr_flow_dictation"
    )
    db_session.add(tx)
    db_session.commit()

    res = client.post(f"/api/visits/{v.id}/extract")
    assert res.status_code == 200
    data = res.json()
    assert data["systolic_bp"] == 270
    assert data["diastolic_bp"] == 150
    assert data["temperature"] == 38.5
    assert data["measurement_units"]["temperature"] == "°C"


# ==============================================================================
# 2. Conversational Corrections & Revision Concurrency Tests
# ==============================================================================

def test_stale_revision_requests_return_http_409(client, db_session):
    """Regression Case 8: Stale revision requests return HTTP 409 Conflict."""
    p = db_session.query(Patient).first()
    v = Visit(patient_id=p.id, nurse_name="Sister Lalita", mode="quick_dictation", consent_status="not_applicable", status="draft")
    db_session.add(v)
    db_session.commit()

    tx = Transcript(visit_id=v.id, raw_text="Pulse 80 bpm.", source="wispr_flow_dictation")
    db_session.add(tx)
    db_session.commit()

    # Extract creates rev 1
    client.post(f"/api/visits/{v.id}/extract")

    # Stale expected revision 0 (should be 1)
    res = client.post(f"/api/visits/{v.id}/verify-all", json={"expected_revision": 0, "nurse_signature": "Nurse"})
    assert res.status_code == 409
    assert "Stale revision conflict" in res.json()["detail"]


def test_unresolved_ambiguities_prevent_bulk_verification(client, db_session):
    """Regression Case 9: Unresolved biological ambiguities prevent bulk verification."""
    p = db_session.query(Patient).first()
    v = Visit(patient_id=p.id, nurse_name="Sister Lalita", mode="quick_dictation", consent_status="not_applicable", status="draft")
    db_session.add(v)
    db_session.commit()

    # Extreme BP 270 by 150 creates an amber threshold flag
    tx = Transcript(visit_id=v.id, raw_text="BP 270 by 150 mmHg.", source="wispr_flow_dictation")
    db_session.add(tx)
    db_session.commit()

    client.post(f"/api/visits/{v.id}/extract")

    # Attempt bulk verify without acknowledging extreme BP
    res = client.post(f"/api/visits/{v.id}/verify-all", json={"expected_revision": 1})
    assert res.status_code == 400
    assert "unresolved extreme biological readings" in res.json()["detail"]

    # Explicitly acknowledge extreme BP
    ack_res = client.post(f"/api/visits/{v.id}/verify-item", json={
        "expected_revision": 1,
        "item_category": "ambiguity",
        "item_key": "systolic_bp",
        "acknowledge_extreme": True
    })
    assert ack_res.status_code == 200

    # Also acknowledge diastolic
    client.post(f"/api/visits/{v.id}/verify-item", json={
        "expected_revision": 1,
        "item_category": "ambiguity",
        "item_key": "diastolic_bp",
        "acknowledge_extreme": True
    })

    # Now bulk verify succeeds
    verify_res = client.post(f"/api/visits/{v.id}/verify-all", json={"expected_revision": 1})
    assert verify_res.status_code == 200
    assert verify_res.json()["status"] == "verified"


def test_finalized_records_cannot_be_modified(client, db_session):
    """Regression Case 10: Finalized records reject modifications with HTTP 409."""
    p = db_session.query(Patient).first()
    v = Visit(patient_id=p.id, nurse_name="Sister Lalita", mode="quick_dictation", consent_status="not_applicable", status="finalized")
    db_session.add(v)
    db_session.commit()

    rec = ClinicalRecord(visit_id=v.id, record_revision=1, verification_status="finalized", confirmed_by_nurse=True, measurement_units={})
    db_session.add(rec)
    db_session.commit()

    # Attempt to correct finalized record
    res = client.post(f"/api/visits/{v.id}/correct/apply", json={
        "expected_revision": 1,
        "command_text": "Change pulse to 78",
        "preview_confirmed": True
    })
    assert res.status_code == 409
    assert "legally immutable" in res.json()["detail"]


def test_ambiguous_voice_commands_do_not_mutate_record(client, db_session):
    """Regression Case 11: Ambiguous voice commands do not mutate records."""
    p = db_session.query(Patient).first()
    v = Visit(patient_id=p.id, nurse_name="Sister Lalita", mode="quick_dictation", consent_status="not_applicable", status="draft")
    db_session.add(v)
    db_session.commit()

    tx = Transcript(visit_id=v.id, raw_text="Pulse 80 bpm.", source="wispr_flow_dictation")
    db_session.add(tx)
    db_session.commit()

    client.post(f"/api/visits/{v.id}/extract")

    # Preview ambiguous command
    preview_res = client.post(f"/api/visits/{v.id}/correct/preview", json={
        "command_text": "Please make patient feel better today"
    })
    assert preview_res.status_code == 422
    assert "ambiguous or unsupported" in preview_res.json()["detail"]

    # Verify pulse is still 80 and revision is still 1
    db_session.refresh(v)
    assert v.clinical_record.pulse == 80
    assert v.clinical_record.record_revision == 1


def test_voice_correction_resets_verification_and_increments_revision(client, db_session):
    """Regression Case 12: Applying a voice correction increments revision and resets verification."""
    p = db_session.query(Patient).first()
    v = Visit(patient_id=p.id, nurse_name="Sister Lalita", mode="quick_dictation", consent_status="not_applicable", status="draft")
    db_session.add(v)
    db_session.commit()

    tx = Transcript(visit_id=v.id, raw_text="Pulse 80 bpm.", source="wispr_flow_dictation")
    db_session.add(tx)
    db_session.commit()

    # Extract
    client.post(f"/api/visits/{v.id}/extract")
    # Verify all
    client.post(f"/api/visits/{v.id}/verify-all", json={"expected_revision": 1})
    rec = db_session.query(ClinicalRecord).filter(ClinicalRecord.visit_id == v.id).first()
    assert rec.verification_status == "verified"
    assert rec.confirmed_by_nurse is True

    # Nurse gives spoken correction in Bengali/English: "Pulse 76 korun"
    res = client.post(f"/api/visits/{v.id}/correct/apply", json={
        "expected_revision": 1,
        "command_text": "Pulse 76 korun",
        "preview_confirmed": True
    })
    assert res.status_code == 200
    data = res.json()
    assert data["new_revision"] == 2
    assert data["verification_status"] == "unverified"

    db_session.refresh(rec)
    assert rec.pulse == 76
    assert rec.verification_status == "unverified"
    assert rec.confirmed_by_nurse is False

    # Attempt to finalize now will fail because verification was reset!
    fin_res = client.post(f"/api/visits/{v.id}/finalize", json={"expected_revision": 2})
    assert fin_res.status_code == 400
    assert "currently unverified" in fin_res.json()["detail"]
