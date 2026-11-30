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
        from tests.auth_helpers import authenticate_clinical_fixture
        authenticate_clinical_fixture(c, p5_db_session)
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
    from tests.auth_helpers import assign_regression_patient
    assign_regression_patient(db, p)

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
        verified_vitals={key: True for key in ("blood_pressure", "pulse", "spo2", "temperature", "blood_glucose", "respiratory_rate")},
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
    from tests.auth_helpers import assign_regression_patient
    assign_regression_patient(p5_db_session, p)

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
        verified_vitals={key: True for key in ("blood_pressure", "pulse", "spo2", "temperature", "blood_glucose", "respiratory_rate")},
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
    from tests.auth_helpers import assign_regression_patient
    assign_regression_patient(p5_db_session, p)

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
    res = p5_client.put(f"/api/patients/{p.id}/visits/{v.id}/care-tasks/{task1.id}/completion", json={"is_completed": True})
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "success"
    assert data["is_completed"] is True

    # Check persistence
    p5_db_session.refresh(task1)
    assert task1.is_completed is True

    repeat = p5_client.put(f"/api/patients/{p.id}/visits/{v.id}/care-tasks/{task1.id}/completion", json={"is_completed": True})
    assert repeat.json()["is_completed"] is True
    assert len(v.audit_logs) == 1
    historical = p5_client.get(f"/api/visits/{v.id}/handover").json()
    assert any("Pending" in point and task1.description in point for point in historical["recommendation"]["key_points"])

    # Toggle back to uncompleted
    res2 = p5_client.put(f"/api/patients/{p.id}/visits/{v.id}/care-tasks/{task1.id}/completion", json={"is_completed": False})
    assert res2.status_code == 200
    assert res2.json()["is_completed"] is False
    p5_db_session.refresh(task1)
    assert task1.is_completed is False


def test_toggle_invalid_care_task_returns_404(p5_client, p5_db_session):
    """Toggling a non-existent task returns HTTP 404."""
    res = p5_client.put("/api/patients/1/visits/1/care-tasks/99999/completion", json={"is_completed": True})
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

def test_verified_outputs_preserve_units_and_unknowns(p5_client, p5_db_session):
    import fitz

    patient, visit, record, tasks = _seed_finalized_test_patient_and_visit(p5_db_session)
    patient.allergies = []
    record.temperature = 37
    record.blood_glucose = 5.6
    record.respiratory_rate = None
    record.not_measured_fields = {"respiratory_rate": True}
    record.measurement_units = {**record.measurement_units, "temperature": "°C", "glucose": "mmol/L"}
    tasks[1].is_verified = False
    p5_db_session.commit()
    handover = p5_client.get(f"/api/visits/{visit.id}/handover").json()
    assert "Verified 5" in handover["assessment"]["summary"]
    assert "not recorded" in handover["background"]["summary"].lower()
    assert tasks[1].description not in str(handover)
    history = p5_client.get(f"/patient/{patient.id}/history").text
    assert "37.0°F" not in history
    response = p5_client.get(f"/api/visits/{visit.id}/pdf")
    with fitz.open(stream=response.content, filetype="pdf") as document:
        content = " ".join(" ".join(page.get_text().split()) for page in document)
    for term in ("°C", "mmol/L", "Fasting", "Not Measured", "Metformin", "Tomorrow morning", "unavailable"):
        assert term in content

def test_longitudinal_scope_and_incompatible_units(p5_client, p5_db_session):
    patient, visit, record, tasks = _seed_finalized_test_patient_and_visit(p5_db_session)
    draft = Visit(patient_id=patient.id, status="draft")
    other = Patient(patient_uid="SYN-OTHER", name="Synthetic second patient", age=55, gender="Female")
    p5_db_session.add_all([draft, other])
    p5_db_session.flush()
    older = Visit(patient_id=patient.id, status="finalized")
    foreign = Visit(patient_id=other.id, status="finalized")
    p5_db_session.add_all([older, foreign])
    p5_db_session.flush()
    for entry, pulse, unit in [(older, 1.2, "Hz"), (foreign, 199, "bpm")]:
        p5_db_session.add(ClinicalRecord(visit_id=entry.id, pulse=pulse, confirmed_by_nurse=True,
            verification_status="finalized", verified_vitals={"pulse": True}, measurement_units={"pulse": unit}))
    p5_db_session.add(CareTask(visit_id=draft.id, description="Draft task", is_verified=True))
    tasks[0].is_verified = False
    p5_db_session.commit()
    result = p5_client.get(f"/api/patients/{patient.id}/handover").json()
    assert "2 finalized clinical visits" in result["situation"]["summary"]
    for excluded in ("Draft task", tasks[0].description, "Pulse Trajectory", "199 bpm"):
        assert excluded not in str(result)
    visits = p5_client.get(f"/api/patients/{patient.id}/history-data").json()["visits"]
    assert {entry["visit_id"] for entry in visits} == {visit.id, draft.id, older.id}
    url = f"/api/patients/{other.id}/visits/{visit.id}/care-tasks/{tasks[1].id}/completion"
    assert p5_client.put(url, json={"is_completed": False}).status_code == 404


def test_empty_findings_export_and_finalization_time(p5_client, p5_db_session):
    import fitz
    from app.models.audit_log import AuditLog

    patient, visit, record, tasks = _seed_finalized_test_patient_and_visit(p5_db_session)
    for field in ("symptoms", "observations", "procedures", "medications_administered", "medication_instructions"):
        setattr(record, field, [])
    record.temperature = None
    record.measurement_units = {}
    for task in tasks:
        task.is_verified = False
    p5_db_session.add(AuditLog(visit_id=visit.id, revision=record.record_revision, action="finalized",
                               timestamp=datetime(2024, 1, 2, 3, 4, 5)))
    p5_db_session.commit()
    with fitz.open(stream=p5_client.get(f"/api/visits/{visit.id}/pdf").content, filetype="pdf") as doc:
        text = " ".join(page.get_text() for page in doc)
    assert "2024-01-02 03:04:05 UTC" in text and "PDF generated" in text
    assert "Not Recorded" in text and "Routine assessment" not in text
    assert "°F" not in text and "mg/dL" not in text
    record.confirmed_by_nurse = False
    p5_db_session.commit()
    assert p5_client.get(f"/api/visits/{visit.id}/pdf").status_code == 400
    assert p5_client.get(f"/api/visits/{visit.id}/handover").status_code == 400

def test_competing_corrections_advance_revision_once(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from fastapi import HTTPException
    from app.routes.verification import apply_conversational_correction, preview_conversational_correction
    from app.schemas.verification import CorrectionApplyPayload, CorrectionPreviewPayload

    engine = create_engine("sqlite:///" + (tmp_path / "race.sqlite").as_posix())
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)
    with session() as db:
        _, visit, record, _ = _seed_finalized_test_patient_and_visit(db)
        visit.status = "in_review"
        record.verification_status = "unverified"
        visit_id = visit.id
        db.commit()
        preview_conversational_correction(visit_id, CorrectionPreviewPayload(command_text="Change pulse to 78"), db)
    barrier = Barrier(2)
    def apply():
        with session() as db:
            barrier.wait(timeout=5)
            try:
                apply_conversational_correction(visit_id, CorrectionApplyPayload(
                    expected_revision=1, command_text="Change pulse to 78"), db)
                return 200
            except HTTPException as error:
                return error.status_code
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = [executor.submit(apply) for _ in range(2)]
        assert sorted(result.result() for result in results) == [200, 409]
    with session() as db:
        assert db.query(ClinicalRecord).one().record_revision == 2
    engine.dispose()

def test_long_pdf_preserves_verified_markup_as_text(p5_client, p5_db_session):
    import fitz

    _, visit, record, _ = _seed_finalized_test_patient_and_visit(p5_db_session)
    record.observations = [
        {"text": f"Synthetic finding {index}: A < B & C", "verified": True}
        for index in range(90)]
    record.observations.append({"text": "unverified marker", "verified": False})
    p5_db_session.commit()
    with fitz.open(stream=p5_client.get(f"/api/visits/{visit.id}/pdf").content, filetype="pdf") as doc:
        assert len(doc) > 1
        for number, page in enumerate(doc, start=1):
            assert f"Page {number} of {len(doc)}" in page.get_text()
        text = " ".join(page.get_text() for page in doc)
        assert "Synthetic finding 89: A < B & C" in text
        assert "unverified marker" not in text

def test_verified_medication_times_survive_export(p5_client, p5_db_session):
    import fitz

    patient, visit, record, _ = _seed_finalized_test_patient_and_visit(p5_db_session)
    record.medications_administered = [{"name": "Synthetic A", "time_given": "08:25", "verified": True}]
    record.medication_instructions = [{"name": "Synthetic B", "timing_notes": "After evening meal", "verified": True}]
    p5_db_session.commit()
    html = p5_client.get(f"/patient/{patient.id}/history").text
    pdf = p5_client.get(f"/api/visits/{visit.id}/pdf")
    with fitz.open(stream=pdf.content, filetype="pdf") as document:
        text = " ".join(page.get_text() for page in document)
    for timing in ("08:25", "After evening meal"):
        assert timing in html
        assert timing in text
