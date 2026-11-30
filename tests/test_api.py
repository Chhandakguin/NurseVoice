import pytest
from httpx import AsyncClient, ASGITransport
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database import Base, get_db
from app.models.patient import Patient

TEST_DB_URL = "sqlite:///:memory:"
engine = create_engine(
    TEST_DB_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(autouse=True)
def setup_database():
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    # Seed 1 test patient
    p = Patient(
        patient_uid="SYN-PAT-API-01",
        name="API Test Patient",
        age=55,
        gender="Male",
        conditions=["Hypertension"],
        allergies=[]
    )
    db.add(p)
    db.commit()
    from tests.auth_helpers import assign_regression_patient
    assign_regression_patient(db, p)
    db.close()
    yield
    Base.metadata.drop_all(bind=engine)


from fastapi.testclient import TestClient

def get_auth_client():
    client = TestClient(app)
    db = TestingSessionLocal()
    try:
        from tests.auth_helpers import authenticate_clinical_fixture
        authenticate_clinical_fixture(client, db)
    finally:
        db.close()
    return client


def test_healthcheck():
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "healthy"
    assert data["database"] == "connected"


def test_dashboard_page():
    client = TestClient(app)
    resp = client.get("/")
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    assert "NurseVoice" in resp.text


def test_list_patients_api():
    client = get_auth_client()
    resp = client.get("/api/patients")
    assert resp.status_code == 200
    patients = resp.json()
    assert len(patients) >= 1
    assert patients[0]["patient_uid"] == "SYN-PAT-API-01"


def test_create_visit_duplicate_prevention(monkeypatch):
    """Minor Correction 3: API returns 409 Conflict on duplicate external_meeting_id."""
    from app.config import settings
    monkeypatch.setattr(settings, "WISPR_MEETING_PATIENTS", {"wispr-notetaker-unique-999": "SYN-PAT-API-01"})
    client = get_auth_client()
    payload = {
        "patient_id": 1,
        "nurse_name": "Sister Anita",
        "mode": "full_consultation",
        "consent_status": "given",
        "external_meeting_id": "wispr-notetaker-unique-999"
    }
    r1 = client.post("/api/visits", json=payload)
    assert r1.status_code == 201

    r2 = client.post("/api/visits", json=payload)
    assert r2.status_code == 409
    assert "already been imported" in r2.json()["detail"]


def test_import_transcript_with_speaker_segments():
    client = get_auth_client()
    v_resp = client.post("/api/visits", json={
        "patient_id": 1,
        "nurse_name": "Sister Anita",
        "mode": "quick_dictation",
        "consent_status": "not_applicable"
    })
    assert v_resp.status_code == 201
    visit_id = v_resp.json()["id"]

    tx_payload = {
        "visit_id": visit_id,
        "raw_text": "BP is 130/80, pulse 76.",
        "source": "wispr_flow",
        "detected_language": "en",
        "speaker_segments": [
            {
                "speaker_raw": "Speaker 1",
                "inferred_role": "Nurse",
                "text": "BP is 130/80, pulse 76.",
                "timestamp_start": None,
                "timestamp_end": None
            }
        ]
    }
    tx_resp = client.post("/api/transcripts/import", json=tx_payload)
    assert tx_resp.status_code == 201
    data = tx_resp.json()
    assert data["source"] == "wispr_flow"
    assert len(data["speaker_segments"]) == 1
    assert data["speaker_segments"][0]["speaker_raw"] == "Speaker 1"
