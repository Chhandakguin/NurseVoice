"""Session, assignment and patient disclosure acceptance tests on independent SQLite files."""
from datetime import datetime, timedelta

import fitz
import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.database import get_db, init_db
from app.main import app
from app.models import AuditLog, CareTask, ClinicalRecord, Patient, Transcript, Visit
from app.models.auth import UserSession
from app.security import hash_password
from tests.auth_helpers import TEST_PASSWORD, assign, login, make_user, submit_login


@pytest.fixture
def clinic(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "COOKIE_SECURE", False)
    engine = create_engine("sqlite:///" + (tmp_path / "clinic.sqlite").as_posix())
    init_db(bind=engine)
    sessions = sessionmaker(bind=engine)
    with sessions.begin() as db:
        for i in (1, 2):
            patient = Patient(name=f"Portal patient {i}", patient_uid=f"SYN-SEC-{i}", age=43, gender="Female")
            db.add(patient)
            db.flush()
            assign(db, make_user(db, f"staff{i}"), patient)
            make_user(db, f"patient{i}", "patient", patient)
            for state, confirmed in (("finalized", True), ("draft", False), ("finalized", False)):
                visit = Visit(patient_id=patient.id, status=state)
                db.add(visit)
                db.flush()
                drug = f"Verified care {i}" if confirmed else "Internal draft"
                db.add_all([ClinicalRecord(visit_id=visit.id, verification_status=state,
                            confirmed_by_nurse=confirmed, pulse=78, verified_vitals={"pulse": True},
                            medication_instructions=[{"name": drug, "timing_notes": "with lunch", "verified": True},
                                                     {"name": "Unverified drug", "verified": False}]),
                            Transcript(visit_id=visit.id, raw_text="Private transcript"),
                            AuditLog(visit_id=visit.id, action="Internal audit"),
                            CareTask(visit_id=visit.id, description="Unverified task")])

    def isolated():
        with sessions() as db:
            yield db

    app.dependency_overrides[get_db] = isolated
    try:
        yield TestClient(app), sessions
    finally:
        app.dependency_overrides.pop(get_db)
        engine.dispose()


def test_hash_is_salted_argon2id():
    encoded = hash_password(TEST_PASSWORD)
    assert encoded.startswith("$argon2id$")
    assert PasswordHasher().verify(encoded, TEST_PASSWORD)
    assert hash_password(TEST_PASSWORD) != encoded


def test_login_rejection_success_cookie_digest_and_logout(clinic):
    client, sessions = clinic
    assert submit_login(client, "staff1", "incorrect").status_code in (400, 401)
    response = submit_login(client, "staff1")
    assert response.status_code == 303
    cookie = next(item for item in response.headers.get_list("set-cookie") if item.startswith("nv_session="))
    assert "httponly" in cookie.lower() and "samesite=" in cookie.lower()
    token = client.cookies["nv_session"]
    with sessions() as db:
        row = db.query(UserSession).one()
        assert row.token_digest != token and len(row.token_digest) == 64
    from tests.auth_helpers import csrf
    header = csrf(client.get("/dashboard").text, "meta")
    assert client.post("/logout", follow_redirects=False).status_code == 403
    assert client.post("/logout", headers={"X-CSRF-Token": header}, follow_redirects=False).status_code == 303
    client.cookies.set("nv_session", token)
    assert client.get("/api/patients").status_code == 401


@pytest.mark.parametrize("field", ["expires_at", "revoked_at"])
def test_expiry_and_revocation(clinic, field):
    client, sessions = clinic
    login(client, "staff1")
    with sessions.begin() as db:
        setattr(db.query(UserSession).one(), field, datetime.utcnow() - timedelta(seconds=5))
    assert client.get("/api/patients").status_code == 401


def test_login_csrf_and_throttle(clinic):
    client, _ = clinic
    assert client.post("/login", data={"username": "staff1", "password": TEST_PASSWORD}).status_code == 403
    for _ in range(16):
        response = submit_login(client, "staff1", "wrong")
        if response.status_code == 429:
            break
    assert response.status_code == 429


def test_unauthenticated_surfaces(clinic):
    client, _ = clinic
    assert client.get("/").status_code == 200
    for url in ("/dashboard", "/patient/dashboard", "/documentation", "/visit/1/verify"):
        response = client.get(url, follow_redirects=False)
        assert response.status_code in (302, 303, 307)
        assert response.headers["location"].split("?")[0].endswith("/login")
    for url in ("/api/patients", "/api/visits/1", "/api/visits/1/pdf", "/api/wispr/status"):
        assert client.get(url).status_code == 401


def test_staff_assignment_and_identity(clinic):
    client, sessions = clinic
    login(client, "staff1")
    assert [p["id"] for p in client.get("/api/patients").json()] == [1]
    assert all(v["patient_id"] == 1 for v in client.get("/api/visits").json())
    for url in ("/api/patients/2", "/api/visits/4", "/api/visits/4/pdf",
                "/api/patients/2/history-data", "/documentation?visit_id=4", "/visit/4/verify"):
        assert client.get(url).status_code in (403, 404)
    assert client.post("/api/visits", json={"patient_id": 2}).status_code in (403, 404)
    response = client.post("/api/visits", json={"patient_id": 1, "nurse_name": "Forged nurse", "actor": "Other"})
    assert response.status_code == 201
    with sessions() as db:
        visit = db.get(Visit, response.json()["id"])
        assert visit.nurse_name == "Staff1" and visit.staff_user_id
        assert visit.audit_logs and all(a.actor_user_id == visit.staff_user_id and a.actor == "Staff1" for a in visit.audit_logs)
    assert client.post("/api/visits", headers={"X-CSRF-Token": "incorrect"}, json={"patient_id": 1}).status_code == 403


def test_read_only_portal_and_pdf(clinic):
    client, _ = clinic
    login(client, "patient1")
    page = client.get("/patient/dashboard")
    assert "no-store" in page.headers["cache-control"]
    pdf = client.get("/patient/visits/1/pdf")
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    with fitz.open(stream=pdf.content, filetype="pdf") as doc:
        pdf_text = " ".join(p.get_text() for p in doc)
    for text in (page.text, pdf_text):
        for expected in ("Portal patient 1", "Verified care 1", "with lunch", "78"):
            assert expected in text
        for hidden in ("Private transcript", "Internal audit", "Unverified task", "Unverified drug", "Internal draft", "Verified care 2"):
            assert hidden not in text
    for url in ("/api/visits/1", "/api/patients/1/history-data", "/api/visits/1/pdf",
                "/patient/visits/2/pdf", "/patient/visits/3/pdf", "/patient/visits/4/pdf"):
        assert client.get(url).status_code in (403, 404)
    for url, body in (("/api/visits", {"patient_id": 1}), ("/api/visits/1/extract", {}),
                      ("/api/visits/1/finalize", {"expected_revision": 1})):
        assert client.post(url, json=body).status_code == 403
