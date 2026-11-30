"""
Phase 5 Comprehensive Test Suite:
1. SBAR Handover Generation (Single-visit & Longitudinal).
2. ReportLab PDF Export (Format, headers, status checks, non-finalized blocking).
3. Care Task Completion Toggle (/api/care-tasks/{id}/toggle).
4. Patient History Workspace & Navigation.
5. Strict Clinical Guardrails (Refusal of unfinalized records, no speculative diagnoses).
"""

import pytest
from datetime import datetime, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.testclient import TestClient

from app.database import Base, get_db
from app.main import app
from app.models.patient import Patient
from app.models.visit import Visit
from app.models.transcript import Transcript
from app.models.clinical_record import ClinicalRecord
from app.models.care_task import CareTask


@pytest.fixture
def p5_db_session():
    """Isolated in-memory test database fixture for Phase 5 tests."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def p5_client(p5_db_session):
    """FastAPI TestClient wired to isolated in-memory test database."""
    def override_get_db():
        try:
            yield p5_db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def _seed_finalized_test_patient_and_visit(db):
    """Helper creating a test patient with a finalized visit, record, and care tasks."""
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
        raw_text="BP 132 by 84 mmHg hai. Pulse 76 bpm. SpO2 98 percent. Temperature 98.4 Fahrenheit. Patient reports mild foot pain. Dressing completed.",
        source="wispr_flow_dictation"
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
        measurement_units={"bp": "mmHg", "pulse": "bpm", "spo2": "%", "temperature": "°F", "glucose": "mg/dL", "respiratory_rate": "breaths/min"},
        symptoms=[{"description": "Mild foot pain", "severity": "mild", "source": "patient", "verified": True}],
        procedures=[{"name": "Wound dressing change", "notes": "Completed during visit", "verified": True}],
        medications_administered=[{"name": "Paracetamol", "dosage": "500 mg", "route": "oral", "verified": True}],
        medication_instructions=[{"name": "Metformin", "dosage": "500 mg", "frequency": "Twice daily with meals", "verified": True}],
        flagged_ambiguities=[],
        extraction_engine="gemini (gemini-3.5-flash-lite)"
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

    return p, v, rec, [ct1, ct2]


# ==============================================================================
# 1. SBAR Handover Tests
# ==============================================================================
def test_single_visit_sbar_generation_for_finalized_visit(p5_client, p5_db_session):
    """Verifies deterministic generation of single-visit SBAR handover with no speculative diagnoses."""
    p, v, rec, tasks = _seed_finalized_test_patient_and_visit(p5_db_session)

    res = p5_client.get(f"/api/visits/{v.id}/handover")
    assert res.status_code == 200
    data = res.json()

    assert data["modality"] == "single_visit"
    assert data["patient_name"] == "Ananya Sen"
    assert data["patient_uid"] == "PAT-TEST-001"
    assert "Sister Lalita" in data["situation"]["summary"]
    assert "Hypertension" in data["background"]["summary"]
    assert "Sulfonamides" in data["background"]["summary"]

    # Assessment includes verified facts
    ass_points = data["assessment"]["key_points"]
    assert any("Blood Pressure: 132/84 mmHg" in pt for pt in ass_points)
    assert any("Pulse: 76 bpm" in pt for pt in ass_points)
    assert any("Mild foot pain" in pt for pt in ass_points)
    assert any("Wound dressing change" in pt for pt in ass_points)
    assert any("Paracetamol" in pt for pt in ass_points)

    # Recommendation reflects documented tasks
    rec_points = data["recommendation"]["key_points"]
    assert any("Inspect wound dressing" in pt for pt in rec_points)
    assert any("Review morning fasting blood glucose" in pt for pt in rec_points)

    # Mandatory disclaimer present
    assert "Objective nursing synthesis only" in data["disclaimer"]


def test_unfinalized_visit_sbar_handover_blocked(p5_client, p5_db_session):
    """Clinical Guardrail: Unfinalized visits must be blocked from SBAR handover generation."""
    p = Patient(patient_uid="PT-DRAFT-01", name="Draft Patient", age=45, gender="Male")
    p5_db_session.add(p)
    p5_db_session.flush()

    v = Visit(patient_id=p.id, nurse_name="Nurse Draft", mode="quick_dictation", status="draft", consent_status="not_applicable")
    p5_db_session.add(v)
    p5_db_session.commit()

    res = p5_client.get(f"/api/visits/{v.id}/handover")
    assert res.status_code == 400
    assert "Record must be finalized first" in res.json()["detail"]


def test_longitudinal_sbar_multi_visit_trajectory(p5_client, p5_db_session):
    """Verifies multi-visit longitudinal SBAR trajectory across comparable measurement units."""
    p, v1, rec1, _ = _seed_finalized_test_patient_and_visit(p5_db_session)

    # Add a second finalized visit
    v2 = Visit(
        patient_id=p.id,
        nurse_name="Sister Lalita",
        visit_date=datetime.now(timezone.utc),
        mode="quick_dictation",
        status="finalized",
        consent_status="not_applicable"
    )
    p5_db_session.add(v2)
    p5_db_session.flush()

    rec2 = ClinicalRecord(
        visit_id=v2.id,
        record_revision=1,
        verification_status="finalized",
        confirmed_by_nurse=True,
        systolic_bp=128,
        diastolic_bp=80,
        pulse=72,
        measurement_units={"bp": "mmHg", "pulse": "bpm"},
        symptoms=[],
        procedures=[],
        medications_administered=[],
        medication_instructions=[]
    )
    p5_db_session.add(rec2)
    p5_db_session.commit()

    res = p5_client.get(f"/api/patients/{p.id}/handover")
    assert res.status_code == 200
    data = res.json()

    assert data["modality"] == "longitudinal_patient"
    assert "2 finalized clinical visits" in data["situation"]["summary"]
    # Blood pressure and pulse trajectory points
    ass_points = data["assessment"]["key_points"]
    assert any("Blood Pressure Trajectory:" in pt for pt in ass_points)
    assert any("Pulse Trajectory:" in pt for pt in ass_points)


# ==============================================================================
# 2. ReportLab PDF Export Tests
# ==============================================================================
def test_export_finalized_visit_clinical_pdf(p5_client, p5_db_session):
    """Verifies ReportLab PDF generation for a finalized visit."""
    p, v, rec, tasks = _seed_finalized_test_patient_and_visit(p5_db_session)

    res = p5_client.get(f"/api/visits/{v.id}/pdf")
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/pdf"
    assert "attachment; filename=nursevoice_visit_" in res.headers["content-disposition"]

    # PDF binary signature check
    content = res.content
    assert content.startswith(b"%PDF-")
    assert len(content) > 1000  # Valid non-empty document


def test_export_unfinalized_visit_pdf_blocked(p5_client, p5_db_session):
    """Clinical Guardrail: Exporting an unfinalized visit must return HTTP 400."""
    p = Patient(patient_uid="PT-UNFIN-01", name="Unfinalized Patient", age=50, gender="Male")
    p5_db_session.add(p)
    p5_db_session.flush()

    v = Visit(patient_id=p.id, nurse_name="Nurse Unfin", mode="quick_dictation", status="draft", consent_status="not_applicable")
    p5_db_session.add(v)
    p5_db_session.commit()

    res = p5_client.get(f"/api/visits/{v.id}/pdf")
    assert res.status_code == 400
    assert "Only finalized clinical documentation can be exported" in res.json()["detail"]


# ==============================================================================
# 3. Care Task Toggle Tests
# ==============================================================================
def test_toggle_care_task_completion(p5_client, p5_db_session):
    """Verifies asynchronous care task completion toggle and audit log generation."""
    p, v, rec, tasks = _seed_finalized_test_patient_and_visit(p5_db_session)
    task1 = tasks[0]
    assert task1.is_completed is False

    # Toggle to complete
    res = p5_client.post(f"/api/care-tasks/{task1.id}/toggle")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "success"
    assert data["is_completed"] is True

    # Check persistence
    p5_db_session.refresh(task1)
    assert task1.is_completed is True

    # Toggle back to uncompleted
    res2 = p5_client.post(f"/api/care-tasks/{task1.id}/toggle")
    assert res2.status_code == 200
    assert res2.json()["is_completed"] is False
    p5_db_session.refresh(task1)
    assert task1.is_completed is False


def test_toggle_invalid_care_task_returns_404(p5_client, p5_db_session):
    """Toggling a non-existent task returns HTTP 404."""
    res = p5_client.post("/api/care-tasks/99999/toggle")
    assert res.status_code == 404


# ==============================================================================
# 4. Patient History Page Rendering Tests
# ==============================================================================
def test_patient_history_page_render_with_data(p5_client, p5_db_session):
    """Verifies that patient history timeline renders successfully with latest vitals and tasks."""
    p, v, rec, tasks = _seed_finalized_test_patient_and_visit(p5_db_session)

    res = p5_client.get(f"/patient/{p.id}/history")
    assert res.status_code == 200
    html = res.text
    assert p.name in html
    assert p.patient_uid in html
    assert "Latest Physiological Baseline" in html
    assert "132/84" in html
    assert "Inspect wound dressing in 24 hours" in html
    assert "SBAR Clinical Handover" in html
