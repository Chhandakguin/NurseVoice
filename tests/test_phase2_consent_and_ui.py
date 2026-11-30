"""
Comprehensive Test Suite for Phase 2:
1. Backend Consent Enforcement tests (enforce consent on mode=full_consultation, block bypass).
2. UI Page Route tests (Dashboard, Documentation with patient_id/mode, Patient History).
3. Wispr Integration API tests (status, demo-scenarios, import-consultation with consent & duplicate protection).
4. Diarization integrity and draft saving status checks.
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

# Use shared in-memory SQLite database across threads
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="function")
def db_session():
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()

    # Seed test patient
    p = Patient(
        patient_uid="SYN-PAT-101",
        name="Sunita Deshmukh",
        age=58,
        gender="Female",
        conditions=["CKD Stage 3b", "Hypertension"],
        allergies=["Ciprofloxacin"]
    )
    session.add(p)
    session.commit()
    session.refresh(p)

    yield session

    session.close()
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
def client(db_session):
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
# 1. UI Page Route Tests
# ==============================================================================

def test_dashboard_page_render(client):
    """Test dashboard HTML response and Geist/Navy/Teal design system elements."""
    response = client.get("/dashboard")
    assert response.status_code == 200
    assert "NurseVoice" in response.text
    assert "Active Patients Directory" in response.text
    assert "Quick Dictation" in response.text
    assert "Full Consultation" in response.text
    assert "patientSearchInput" in response.text


def test_documentation_page_render(client, db_session):
    """Test documentation workspace rendering with patient context."""
    p = db_session.query(Patient).first()
    response = client.get(f"/documentation?patient_id={p.id}&mode=full_consultation")
    assert response.status_code == 200
    assert "Clinical Documentation Session" in response.text
    assert "Patient Recording Consent Required" in response.text
    assert "patientConsentCheckbox" in response.text
    assert p.name in response.text


def test_patient_history_page_render(client, db_session):
    """Test patient visit history rendering."""
    p = db_session.query(Patient).first()
    response = client.get(f"/patient/{p.id}/history")
    assert response.status_code == 200
    assert p.name in response.text
    assert "Documented Visits Timeline" in response.text


# ==============================================================================
# 2. Backend Consent Enforcement Tests (Correction 1)
# ==============================================================================

def test_full_consultation_requires_consent_on_visit_create(client, db_session):
    """Verify backend rejects mode=full_consultation if consent_status is not 'given'."""
    p = db_session.query(Patient).first()
    
    # 1. Missing consent -> 400 Bad Request
    payload_bad = {
        "patient_id": p.id,
        "nurse_name": "Nurse Priya",
        "mode": "full_consultation",
        "consent_status": "refused"
    }
    res_bad = client.post("/api/visits", json=payload_bad)
    assert res_bad.status_code == 400
    assert "Patient consent is strictly mandatory" in res_bad.json()["detail"]

    # 2. Default/Not applicable -> 400 Bad Request
    payload_unspecified = {
        "patient_id": p.id,
        "nurse_name": "Nurse Priya",
        "mode": "full_consultation",
        "consent_status": "not_applicable"
    }
    res_unspec = client.post("/api/visits", json=payload_unspecified)
    assert res_unspec.status_code == 400

    # 3. Explicitly given consent -> 201 Created
    payload_ok = {
        "patient_id": p.id,
        "nurse_name": "Nurse Priya",
        "mode": "full_consultation",
        "consent_status": "given"
    }
    res_ok = client.post("/api/visits", json=payload_ok)
    assert res_ok.status_code == 201
    assert res_ok.json()["consent_status"] == "given"


def test_quick_dictation_does_not_require_recording_consent(client, db_session):
    """Verify Quick Dictation (observations) is allowed with consent_status='not_applicable'."""
    p = db_session.query(Patient).first()
    payload = {
        "patient_id": p.id,
        "nurse_name": "Nurse Priya",
        "mode": "quick_dictation",
        "consent_status": "not_applicable"
    }
    res = client.post("/api/visits", json=payload)
    assert res.status_code == 201
    assert res.json()["mode"] == "quick_dictation"


def test_transcript_import_rejects_unconsented_consultation(client, db_session):
    """Verify backend blocks transcript import on /api/transcripts/import if consultation lacked consent."""
    p = db_session.query(Patient).first()
    
    # Force insert visit with consent_status = 'refused' (bypass visit api)
    unconsented_visit = Visit(
        patient_id=p.id,
        nurse_name="Nurse Priya",
        mode="full_consultation",
        consent_status="refused",
        status="draft"
    )
    db_session.add(unconsented_visit)
    db_session.commit()
    db_session.refresh(unconsented_visit)

    # Attempt to import transcript
    tx_payload = {
        "visit_id": unconsented_visit.id,
        "raw_text": "Speaker 1: Hello. Speaker 2: Hi.",
        "source": "manual_import",
        "speaker_segments": []
    }
    res = client.post("/api/transcripts/import", json=tx_payload)
    assert res.status_code == 400
    assert "Patient consent was not granted" in res.json()["detail"]


# ==============================================================================
# 3. Wispr Integration API & Synthetic Demo Scenarios Tests
# ==============================================================================

def test_wispr_status_endpoint(client):
    """Verify Wispr status endpoint responds without leaking secrets."""
    res = client.get("/api/wispr/status")
    assert res.status_code == 200
    data = res.json()
    assert "connected" in data
    assert "status" in data
    assert "mode" in data
    # Ensure raw tokens are never returned
    assert "access_token" not in data
    assert "refresh_token" not in data


def test_wispr_demo_scenarios_endpoint(client, db_session):
    """Verify synthetic demo scenarios endpoint returns clean, uncorrupted dataset."""
    patient = db_session.query(Patient).one()
    res = client.get("/api/wispr/demo-scenarios", params={"patient_id": patient.id})
    assert res.status_code == 200
    data = res.json()
    assert "scenarios" in data
    assert [scenario["id"] for scenario in data["scenarios"]] == ["DEMO-TX-001"]
    assert all(s["patient_uid"] == patient.patient_uid for s in data["scenarios"])
    scen1 = data["scenarios"][0]
    assert "raw_text" in scen1
    assert "speaker_segments" in scen1
    # Check that raw speaker tags are preserved verbatim
    assert scen1["speaker_segments"][0]["speaker_raw"] == "Speaker 1"


def test_import_consultation_synthetic_demo_with_consent(client, db_session):
    """Verify complete end-to-end flow: Visit creation with consent -> Synthetic demo ingestion."""
    p = db_session.query(Patient).first()

    # 1. Create visit with consent_status='given'
    v_res = client.post("/api/visits", json={
        "patient_id": p.id,
        "nurse_name": "Nurse Ananya",
        "mode": "full_consultation",
        "consent_status": "given"
    })
    assert v_res.status_code == 201
    visit_id = v_res.json()["id"]

    # 2. Ingest synthetic demo scenario
    import_res = client.post("/api/wispr/import-consultation", json={
        "visit_id": visit_id,
        "source_type": "synthetic_demo",
        "demo_id": "DEMO-TX-001"
    })
    assert import_res.status_code == 201
    tx_data = import_res.json()
    assert tx_data["visit_id"] == visit_id
    assert "Ramesh ji" in tx_data["raw_text"]
    assert len(tx_data["speaker_segments"]) > 0

    # 3. Check visit status remains draft (Correction 7)
    v_check = client.get(f"/api/visits/{visit_id}")
    assert v_check.status_code == 200
    visit_json = v_check.json()
    assert visit_json["status"] == "draft"
    assert visit_json["transcript"] is not None
    assert visit_json["transcript"]["raw_text"] is not None


def test_import_consultation_duplicate_meeting_prevention(client, db_session, monkeypatch):
    """Verify duplicate external meeting IDs are blocked with 409 Conflict."""
    from app.config import settings
    monkeypatch.setattr(settings, "WISPR_MEETING_PATIENTS", {"wispr-meet-abc-123": "SYN-PAT-101"})
    p = db_session.query(Patient).first()

    # Create visit 1 and attach external meeting ID
    v1 = client.post("/api/visits", json={
        "patient_id": p.id,
        "nurse_name": "Nurse Ananya",
        "mode": "full_consultation",
        "consent_status": "given",
        "external_meeting_id": "wispr-meet-abc-123"
    })
    assert v1.status_code == 201

    # Attempt to create visit 2 with identical external meeting ID
    v2 = client.post("/api/visits", json={
        "patient_id": p.id,
        "nurse_name": "Nurse Ananya",
        "mode": "full_consultation",
        "consent_status": "given",
        "external_meeting_id": "wispr-meet-abc-123"
    })
    assert v2.status_code == 409
    assert "already been imported" in v2.json()["detail"]

def test_consultation_requires_consented_consultation_mode(client, db_session):
    patient = db_session.query(Patient).first()
    for mode, consent in [("quick_dictation", "given"), ("full_consultation", "refused")]:
        visit = Visit(patient_id=patient.id, mode=mode, consent_status=consent)
        db_session.add(visit)
        db_session.commit()
        res = client.post("/api/wispr/import-consultation", json={
            "visit_id": visit.id, "source_type": "manual_import", "raw_text": "synthetic test",
        })
        assert res.status_code == 400
        assert visit.transcript is None


@pytest.mark.parametrize("state", ["withdrawn", "finalized"])
def test_live_retrieval_rechecks_visit_state(client, db_session, monkeypatch, state):
    from app.config import settings
    from app.routes import wispr
    patient = db_session.query(Patient).first()
    visit = Visit(patient_id=patient.id, mode="full_consultation", consent_status="given")
    db_session.add(visit)
    db_session.commit()
    monkeypatch.setattr(settings, "WISPR_MEETING_PATIENTS", {"fixture-meeting": patient.patient_uid})

    async def retrieve(meeting_id):
        with TestingSessionLocal() as writer:
            current = writer.get(Visit, visit.id)
            if state == "withdrawn":
                current.consent_status = "refused"
            else:
                current.status = "finalized"
            writer.commit()
        return {"raw_text": "synthetic", "speaker_segments": []}

    monkeypatch.setattr(wispr, "retrieve_meeting_transcript", retrieve)
    res = client.post("/api/wispr/import-consultation", json={
        "visit_id": visit.id, "source_type": "wispr_mcp", "external_meeting_id": "fixture-meeting",
    })
    assert res.status_code == (400 if state == "withdrawn" else 409)
    assert visit.transcript is None


def test_meetings_are_scoped_and_other_patient_cannot_import(client, db_session, monkeypatch):
    from app.config import settings
    patient = db_session.query(Patient).first()
    monkeypatch.setattr(settings, "WISPR_MEETING_PATIENTS", {
        "assigned": patient.patient_uid, "another": "OTHER-PATIENT",
    })
    result = client.get("/api/wispr/meetings", params={"patient_id": patient.id})
    assert [m["id"] for m in result.json()["meetings"]] == ["assigned"]
    visit = Visit(patient_id=patient.id, mode="full_consultation", consent_status="given")
    db_session.add(visit)
    db_session.commit()
    res = client.post("/api/wispr/import-consultation", json={
        "visit_id": visit.id, "source_type": "wispr_mcp", "external_meeting_id": "another",
    })
    assert res.status_code == 404
    assert visit.transcript is None
