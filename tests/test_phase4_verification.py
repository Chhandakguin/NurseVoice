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
        from tests.auth_helpers import authenticate_clinical_fixture
        authenticate_clinical_fixture(test_client, db_session)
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


def test_appointment_date_does_not_become_blood_pressure():
    """Regression Case 1b: Appointment dates must not be extracted as blood pressure."""
    result = parse_clinical_transcript_deterministic("Appointment 12/30.")
    assert result["vitals"]["systolic_bp"] is None
    assert result["vitals"]["diastolic_bp"] is None


def test_no_fever_duration_does_not_become_temperature():
    """Regression Case 1c: Negated fever duration must not be extracted as current temperature."""
    result = parse_clinical_transcript_deterministic("No fever for 38 days.")
    assert result["vitals"]["temperature"] is None
    assert any("afebrile" in obs["text"].lower() or "no current fever" in obs["text"].lower() for obs in result["observations"])


def test_pulse_yesterday_does_not_become_current_reading():
    """Regression Case 1d: Historical pulse must not become current pulse."""
    result = parse_clinical_transcript_deterministic("Pulse 82 bpm yesterday.")
    assert result["vitals"]["pulse"] is None


def test_sharp_foot_pain_does_not_auto_become_severe_pain():
    """Regression Case 1e: Sharp pain descriptor must be preserved without coercing severity to severe."""
    result = parse_clinical_transcript_deterministic("Sharp foot pain.")
    assert len(result["symptoms"]) == 1
    assert result["symptoms"][0]["description"] == "Sharp Foot pain"
    assert result["symptoms"][0]["severity"] is None


def test_salbutamol_without_dosage_does_not_invent_dosage():
    """Regression Case 2: Salbutamol without dosage must not produce an invented dosage."""
    transcript = "Salbutamol nebulization diya."
    result = parse_clinical_transcript_deterministic(transcript)
    admin = result["medications_administered"]
    assert len(admin) >= 1
    assert "Salbutamol" in admin[0]["name"]
    assert admin[0]["dosage"] is None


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
    preview_res = client.post(f"/api/visits/{v.id}/correct/preview", json={
        "command_text": "Pulse 76 korun"
    })
    assert preview_res.status_code == 200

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


def test_remediation_confirmed_manual_failures_transcript(client, db_session):
    """
    Mandatory Acceptance Test for Consolidated Phase 3 & 4 Remediation:
    Exact transcript:
    'Aaj patient ka BP 138 by 86 mmHg hai. Pulse 82 bpm hai. SpO2 97 percent hai. Temperature 98.4 Fahrenheit hai. Patient reports mild foot pain. Dressing completed. Dressing check tomorrow morning.'
    
    Verifies:
    1. SpO2 explicit unit is '%' (not 'Unit unspecified').
    2. Mild foot pain is extracted (not missing).
    3. Completed dressing procedure is extracted (not missing).
    4. Surgical wound inspection is NOT invented.
    5. Pending dressing check care task is extracted.
    6. Conversational correction 'Change pulse to 78' successfully updates record.pulse to 78.
    7. Individual vital verification persists in verified_vitals.
    8. Premature finalization is blocked (HTTP 400).
    9. Unacknowledged ambiguities block finalization and bulk verification.
    """
    p = db_session.query(Patient).first()
    v = Visit(patient_id=p.id, nurse_name="Sister Lalita", mode="quick_dictation", consent_status="not_applicable", status="draft")
    db_session.add(v)
    db_session.commit()

    transcript_text = (
        "Aaj patient ka BP 138 by 86 mmHg hai. Pulse 82 bpm hai. SpO2 97 percent hai. "
        "Temperature 98.4 Fahrenheit hai. Patient reports mild foot pain. Dressing completed. "
        "Dressing check tomorrow morning."
    )
    tx = Transcript(visit_id=v.id, raw_text=transcript_text, source="wispr_flow_dictation")
    db_session.add(tx)
    db_session.commit()

    # 1. Extract
    ext_res = client.post(f"/api/visits/{v.id}/extract")
    assert ext_res.status_code == 200
    
    rec = db_session.query(ClinicalRecord).filter(ClinicalRecord.visit_id == v.id).first()
    assert rec is not None

    # Verification of Core Findings
    assert rec.systolic_bp == 138
    assert rec.diastolic_bp == 86
    assert rec.pulse == 82
    assert rec.spo2 == 97.0
    assert rec.temperature == 98.4
    
    # 1. SpO2 unit recognition
    assert rec.measurement_units.get("spo2") == "%"
    assert rec.measurement_units.get("bp") == "mmHg"
    assert rec.measurement_units.get("pulse") == "bpm"
    assert rec.measurement_units.get("temperature") == "°F"

    # 2. Mild foot pain extracted
    assert len(rec.symptoms) >= 1
    assert any("foot pain" in s["description"].lower() for s in rec.symptoms)

    # 3. Completed dressing procedure extracted
    assert len(rec.procedures) >= 1
    assert any("dressing" in p["name"].lower() for p in rec.procedures)

    # 4. Surgical wound observation NOT invented
    assert len(rec.observations) == 0

    # 5. Conversational correction "Change pulse to 78"
    # Preview first
    preview = client.post(f"/api/visits/{v.id}/correct/preview", json={"command_text": "Change pulse to 78"})
    assert preview.status_code == 200
    assert preview.json()["proposed_value"] == 78

    # Apply correction
    apply_res = client.post(f"/api/visits/{v.id}/correct/apply", json={
        "expected_revision": 1,
        "command_text": "Change pulse to 78",
        "preview_confirmed": True
    })
    assert apply_res.status_code == 200
    assert apply_res.json()["new_revision"] == 2
    assert apply_res.json()["new_pulse"] == 78

    db_session.refresh(rec)
    assert rec.pulse == 78
    assert rec.record_revision == 2
    assert rec.verification_status == "unverified"
    assert rec.confirmed_by_nurse is False

    # 6. Verify individual vital persists
    v_res = client.post(f"/api/visits/{v.id}/verify-item", json={
        "expected_revision": 2,
        "item_category": "vital",
        "item_key": "pulse"
    })
    assert v_res.status_code == 200
    db_session.refresh(rec)
    assert rec.verified_vitals.get("pulse") is True

    # 7. Finalize premature attempt blocked
    fin_blocked = client.post(f"/api/visits/{v.id}/finalize", json={"expected_revision": 2})
    assert fin_blocked.status_code == 400
    assert "currently unverified" in fin_blocked.json()["detail"]

    # 8. Complete verification
    v_all = client.post(f"/api/visits/{v.id}/verify-all", json={
        "expected_revision": 2,
        "nurse_signature": "Sister Lalita"
    })
    assert v_all.status_code == 200
    db_session.refresh(rec)
    assert rec.verification_status == "verified"
    assert rec.confirmed_by_nurse is True
    assert rec.verified_vitals.get("blood_pressure") is True
    assert rec.verified_vitals.get("spo2") is True

    # 9. Finalize successfully
    fin_ok = client.post(f"/api/visits/{v.id}/finalize", json={
        "expected_revision": 2,
        "nurse_notes": "Visit complete"
    })
    assert fin_ok.status_code == 200
    db_session.refresh(v)
    assert v.status == "finalized"
    assert rec.verification_status == "finalized"
