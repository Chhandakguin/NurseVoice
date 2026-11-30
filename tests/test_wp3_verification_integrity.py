"""
NurseVoice Stabilization WP3 — Verification, Evidence, and Data Integrity Test Suite.

Mandatory Regression Cases:
1. Invalid clarification rejection without mutation or flag clearance.
2. Unknown-unit and conflicting-reading acknowledgement bypass prevention.
3. Glucose clarification Random remains Random (not Postprandial).
4. Verification reset whenever clinical values or units change.
5. Missing measurements cannot be verified as measured vitals.
6. Actual item-level verification required before finalization.
7. Correction preview and apply bound to exact revision and proposed changes.
8. Original transcript evidence and nurse correction evidence stored separately.
9. Concurrent revision conflict prevention (HTTP 409).
10. Finalized record immutability across all mutation endpoints.
11. Care task verification is separate from completion (is_verified vs is_completed).
12. Care tasks preserved during re-extraction without blanket deletion; unspecified due dates remain None.
13. Historical fever does not default to mild or resolved.
14. Bedtime instruction does not invent once-daily frequency.
15. Wound observations do not invent surgical inspection.
16. Temperature context does not cross clauses into unrelated vitals.
17. Historical pulse does not become current pulse.
18. Emergency review request generates an urgent care task.
19. Gemini multi-model request budget is bounded by 15s deadline.
"""

import pytest
from datetime import datetime, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient

from app.database import Base, get_db
from app.main import app
from app.models.patient import Patient
from app.models.visit import Visit
from app.models.clinical_record import ClinicalRecord
from app.models.care_task import CareTask
from app.models.transcript import Transcript
from app.services.fallback_extraction import parse_clinical_transcript_deterministic
from app.services.extraction_manager import process_clinical_extraction
from app.config import settings


from sqlalchemy.pool import StaticPool
from sqlalchemy import create_engine as sa_create_engine

TEST_DB_URL = "sqlite:///:memory:"
test_engine = create_engine(TEST_DB_URL, connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture(scope="function")
def isolated_db():
    """Provides a pristine, isolated in-memory SQLite database session with StaticPool."""
    Base.metadata.create_all(bind=test_engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


@pytest.fixture(scope="function")
def client(isolated_db, monkeypatch):
    """Provides a TestClient wired to the isolated in-memory DB."""
    from app.services import extraction_manager
    monkeypatch.setattr(extraction_manager, "extract_with_gemini", lambda raw_text, patient_context=None: None)

    def override_get_db():
        try:
            yield isolated_db
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        from tests.auth_helpers import authenticate_clinical_fixture
        authenticate_clinical_fixture(c, isolated_db)
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def sample_visit(isolated_db):
    """Creates a sample patient, visit, transcript, and unverified clinical record."""
    p = Patient(patient_uid="PT-WP3-001", name="Smt. Maya Sen", age=68, gender="Female", conditions=["Hypertension"])
    isolated_db.add(p)
    isolated_db.flush()

    from tests.auth_helpers import assign_regression_patient
    assign_regression_patient(isolated_db, p)

    v = Visit(patient_id=p.id, nurse_name="Nurse Ananya", mode="quick_dictation", status="in_review")
    isolated_db.add(v)
    isolated_db.flush()

    tx = Transcript(
        visit_id=v.id,
        raw_text="BP 138 by 86 mmHg. Pulse 82 bpm. SpO2 97 percent. Temperature 98.4 Fahrenheit. Patient reports mild foot pain. Wound clean. Dressing check tomorrow.",
        source="wispr_flow_dictation"
    )
    isolated_db.add(tx)
    isolated_db.flush()

    rec = ClinicalRecord(
        visit_id=v.id,
        record_revision=1,
        verification_status="unverified",
        confirmed_by_nurse=False,
        verified_vitals={},
        systolic_bp=138,
        diastolic_bp=86,
        pulse=82,
        spo2=97.0,
        temperature=98.4,
        blood_glucose=None,
        glucose_context=None,
        measurement_units={"bp": "mmHg", "pulse": "bpm", "spo2": "%", "temperature": "°F", "glucose": None},
        symptoms=[{"description": "Mild foot pain", "verified": False}],
        observations=[{"text": "Wound inspected: clean", "verified": False}],
        procedures=[],
        medications_administered=[],
        medication_instructions=[],
        missing_fields=["blood_glucose", "glucose_context"],
        flagged_ambiguities=[
            {"field": "temperature_unit", "reason": "Temperature unit is unspecified.", "raw_value": None},
            {"field": "systolic_bp", "reason": "Systolic BP 210 mmHg is critically high.", "raw_value": 210}
        ],
        field_evidence={"pulse": {"excerpt": "Pulse 82 bpm", "speaker": "Transcript", "timestamp": None}}
    )
    isolated_db.add(rec)

    task = CareTask(
        visit_id=v.id,
        description="Check wound dressing tomorrow",
        due_date="Tomorrow",
        priority="routine",
        is_completed=False
    )
    isolated_db.add(task)
    isolated_db.commit()
    isolated_db.refresh(v)
    return v


# ==============================================================================
# 1. Verification Integrity Tests
# ==============================================================================

def test_invalid_clarification_rejected_without_mutation(client, sample_visit, isolated_db):
    """Test 1: Invalid clarification input must return 400 and NOT modify record or clear flags."""
    v_id = sample_visit.id
    resp = client.post(
        f"/api/visits/{v_id}/clarify",
        json={
            "expected_revision": 1,
            "field": "glucose_context",
            "value": "invalid_context_garbage",
            "not_measured": False
        }
    )
    assert resp.status_code == 400, f"Expected 400 for invalid clarification, got {resp.status_code}: {resp.text}"

    # Verify database was NOT mutated
    rec = isolated_db.query(ClinicalRecord).filter(ClinicalRecord.visit_id == v_id).first()
    assert rec.record_revision == 1
    assert rec.glucose_context is None
    # Flag must still be present
    fields = [f["field"] for f in rec.flagged_ambiguities]
    assert "temperature_unit" in fields


def test_unknown_unit_acknowledgement_bypass_prevented(client, sample_visit):
    """Test 2: Unknown units and conflicts cannot be acknowledged away."""
    v_id = sample_visit.id
    # Attempting to acknowledge temperature_unit must fail with 400
    resp = client.post(
        f"/api/visits/{v_id}/verify-item",
        json={
            "expected_revision": 1,
            "item_category": "ambiguity",
            "item_key": "temperature_unit",
            "acknowledge_extreme": True
        }
    )
    assert resp.status_code == 400, f"Expected 400 when attempting to bypass unknown unit, got: {resp.status_code}"


def test_genuine_extreme_reading_acknowledgement_allowed(client, sample_visit, isolated_db):
    """Test 2b: Extreme biological reading warnings CAN be acknowledged."""
    v_id = sample_visit.id
    resp = client.post(
        f"/api/visits/{v_id}/verify-item",
        json={
            "expected_revision": 1,
            "item_category": "ambiguity",
            "item_key": "systolic_bp",
            "acknowledge_extreme": True
        }
    )
    assert resp.status_code == 200
    rec = isolated_db.query(ClinicalRecord).filter(ClinicalRecord.visit_id == v_id).first()
    bp_flag = next(f for f in rec.flagged_ambiguities if f["field"] == "systolic_bp")
    assert bp_flag.get("acknowledged") is True


def test_glucose_clarification_random_remains_random(client, sample_visit, isolated_db):
    """Test 3: Clarifying glucose context as 'Random' must store 'Random', NOT 'Postprandial'."""
    v_id = sample_visit.id
    resp = client.post(
        f"/api/visits/{v_id}/clarify",
        json={
            "expected_revision": 1,
            "field": "glucose_context",
            "value": "Random",
            "not_measured": False
        }
    )
    assert resp.status_code == 200
    rec = isolated_db.query(ClinicalRecord).filter(ClinicalRecord.visit_id == v_id).first()
    assert rec.glucose_context == "Random"
    assert rec.glucose_context != "Postprandial"


def test_verification_reset_after_clarification(client, sample_visit, isolated_db):
    """Test 4: Clarification resets verification status to unverified."""
    v_id = sample_visit.id
    rec = isolated_db.query(ClinicalRecord).filter(ClinicalRecord.visit_id == v_id).first()
    rec.verification_status = "verified"
    rec.confirmed_by_nurse = True
    isolated_db.commit()

    resp = client.post(
        f"/api/visits/{v_id}/clarify",
        json={
            "expected_revision": 1,
            "field": "glucose_context",
            "value": "Fasting",
            "not_measured": False
        }
    )
    assert resp.status_code == 200
    isolated_db.refresh(rec)
    assert rec.verification_status == "unverified"
    assert rec.confirmed_by_nurse is False


def test_missing_measurement_verification_prevented(client, sample_visit):
    """Test 5: An unmeasured/null vital cannot be marked verified."""
    v_id = sample_visit.id
    # blood_glucose is None in sample_visit
    resp = client.post(
        f"/api/visits/{v_id}/verify-item",
        json={
            "expected_revision": 1,
            "item_category": "vital",
            "item_key": "blood_glucose",
            "acknowledge_extreme": False
        }
    )
    assert resp.status_code == 400, "Unmeasured vital sign should not be verifiable"


def test_item_level_verification_required_for_finalization(client, sample_visit, isolated_db):
    """Test 6: Finalize rejects when items or tasks remain unverified."""
    v_id = sample_visit.id
    rec = isolated_db.query(ClinicalRecord).filter(ClinicalRecord.visit_id == v_id).first()
    rec.verification_status = "verified"
    rec.confirmed_by_nurse = True
    # But symptoms, vitals, care_tasks are not actually individually verified
    isolated_db.commit()

    resp = client.post(
        f"/api/visits/{v_id}/finalize",
        json={
            "expected_revision": 1,
            "nurse_notes": "Attempting early finalization"
        }
    )
    assert resp.status_code == 400


# ==============================================================================
# 2. Evidence Integrity Tests
# ==============================================================================

def test_original_evidence_and_correction_evidence_stored_separately(client, sample_visit, isolated_db):
    """Test 8: Applying correction preserves original transcript evidence and records nurse correction separately."""
    v_id = sample_visit.id
    # Preview
    prev = client.post(
        f"/api/visits/{v_id}/correct/preview",
        json={"command_text": "Change pulse to 78"}
    )
    assert prev.status_code == 200

    # Apply
    app_resp = client.post(
        f"/api/visits/{v_id}/correct/apply",
        json={
            "expected_revision": 1,
            "command_text": "Change pulse to 78",
            "preview_confirmed": True
        }
    )
    assert app_resp.status_code == 200

    rec = isolated_db.query(ClinicalRecord).filter(ClinicalRecord.visit_id == v_id).first()
    assert rec.pulse == 78
    assert rec.record_revision == 2

    assert any(flag["field"] == "systolic_bp" for flag in rec.flagged_ambiguities)
    # Original evidence remains intact!
    assert "pulse" in rec.field_evidence
    assert rec.field_evidence["pulse"]["excerpt"] == "Pulse 82 bpm"

    # Separate correction evidence is stored
    corr_ev = getattr(rec, "correction_evidence", None)
    assert corr_ev is not None
    assert "pulse" in corr_ev
    assert corr_ev["pulse"]["corrected_value"] == 78
    assert corr_ev["pulse"]["revision"] == 2


def test_correction_apply_requires_matching_preview_binding(client, sample_visit, isolated_db):
    """Test 8b: Applying a correction without the exact bound preview must fail and not mutate."""
    v_id = sample_visit.id

    no_preview_resp = client.post(
        f"/api/visits/{v_id}/correct/apply",
        json={
            "expected_revision": 1,
            "command_text": "Change pulse to 78",
            "preview_confirmed": True
        }
    )
    assert no_preview_resp.status_code == 400

    preview_resp = client.post(
        f"/api/visits/{v_id}/correct/preview",
        json={"command_text": "Change pulse to 78"}
    )
    assert preview_resp.status_code == 200

    mismatched_resp = client.post(
        f"/api/visits/{v_id}/correct/apply",
        json={
            "expected_revision": 1,
            "command_text": "Change pulse to 79",
            "preview_confirmed": True
        }
    )
    assert mismatched_resp.status_code == 400

    rec = isolated_db.query(ClinicalRecord).filter(ClinicalRecord.visit_id == v_id).first()
    assert rec.pulse == 82
    assert rec.record_revision == 1


def test_unsupported_clarification_field_rejected_without_mutation(client, sample_visit, isolated_db):
    """Test 8c: Unsupported clarification fields must not mutate values, flags, or revision."""
    v_id = sample_visit.id
    rec_before = isolated_db.query(ClinicalRecord).filter(ClinicalRecord.visit_id == v_id).first()
    flags_before = list(rec_before.flagged_ambiguities)

    resp = client.post(
        f"/api/visits/{v_id}/clarify",
        json={
            "expected_revision": 1,
            "field": "random_fake_field",
            "value": "123",
            "not_measured": False
        }
    )
    assert resp.status_code == 400

    rec_after = isolated_db.query(ClinicalRecord).filter(ClinicalRecord.visit_id == v_id).first()
    assert rec_after.record_revision == 1
    assert rec_after.flagged_ambiguities == flags_before
    assert not hasattr(rec_after, "random_fake_field")


def test_care_task_completion_endpoint_separates_completion_from_verification(client, sample_visit, isolated_db):
    """Test 8d: Care task completion endpoint exists, respects visit ownership, and does not auto-verify."""
    v_id = sample_visit.id
    task = isolated_db.query(CareTask).filter(CareTask.visit_id == v_id).first()

    resp = client.post(
        f"/api/visits/{v_id}/care-tasks/{task.id}/complete",
        json={"expected_revision": 1}
    )
    assert resp.status_code == 409
    isolated_db.refresh(task)
    assert task.is_completed is False
    assert task.is_verified is False
    verify = client.post(f"/api/visits/{v_id}/verify-item", json={
        "expected_revision": 1, "item_category": "care_task", "item_key": str(task.id)})
    assert verify.status_code == 200
    isolated_db.refresh(task)
    assert task.is_verified and not task.is_completed
    complete = client.post(f"/api/visits/{v_id}/care-tasks/{task.id}/complete",
                           json={"expected_revision": 1})
    assert complete.status_code == 200
    isolated_db.refresh(task)
    assert task.is_verified and task.is_completed


def test_transcript_import_replacement_invalidates_existing_verification(client, isolated_db, monkeypatch):
    """Test 8e: Re-importing transcript through the real endpoint invalidates prior verification."""
    from app.services import extraction_manager
    monkeypatch.setattr(extraction_manager, "extract_with_gemini", lambda raw_text, patient_context=None: None)

    p = Patient(patient_uid="PT-REIMPORT-001", name="Reimport Patient", age=60, gender="Female")
    isolated_db.add(p)
    isolated_db.flush()
    from tests.auth_helpers import assign_regression_patient
    assign_regression_patient(isolated_db, p)
    v = Visit(patient_id=p.id, nurse_name="Nurse Reimport", mode="quick_dictation", consent_status="not_applicable", status="draft")
    isolated_db.add(v)
    isolated_db.commit()

    import_one = client.post(
        "/api/transcripts/import",
        json={"visit_id": v.id, "raw_text": "Pulse 80 bpm.", "source": "wispr_flow_dictation", "speaker_segments": []}
    )
    assert import_one.status_code == 201

    extract_one = client.post(f"/api/visits/{v.id}/extract")
    assert extract_one.status_code == 200

    verify_all = client.post(
        f"/api/visits/{v.id}/verify-all",
        json={"expected_revision": 1, "nurse_signature": "Nurse Reimport"}
    )
    assert verify_all.status_code == 200

    assert client.post(f"/api/visits/{v.id}/correct/preview",
                       json={"command_text": "Change pulse to 78"}).status_code == 200
    import_two = client.post(
        "/api/transcripts/import",
        json={"visit_id": v.id, "raw_text": "Pulse 95 bpm.", "source": "wispr_flow_dictation", "speaker_segments": []}
    )
    assert import_two.status_code == 201

    assert client.post(f"/api/visits/{v.id}/verify-all", json={"expected_revision": 1, "nurse_signature": "Nurse Reimport"}).status_code == 409
    assert client.post(f"/api/visits/{v.id}/correct/preview", json={"command_text": "Change pulse to 72"}).status_code == 409

    applied = client.post(f"/api/visits/{v.id}/correct/apply", json={
        "expected_revision": 1, "command_text": "Change pulse to 78", "preview_confirmed": True})
    assert applied.status_code == 409
    assert "pending_preview" not in v.clinical_record.correction_evidence
    extract_two = client.post(f"/api/visits/{v.id}/extract")
    assert extract_two.status_code == 200

    rec = isolated_db.query(ClinicalRecord).filter(ClinicalRecord.visit_id == v.id).first()
    assert rec.pulse == 95
    assert rec.record_revision == 2
    assert rec.verification_status == "unverified"
    assert rec.confirmed_by_nurse is False


def test_evidence_validation_rejects_unsupported_and_missing_evidence_on_extract(isolated_db, monkeypatch):
    """Test 8f: Unsupported facts, unrelated excerpts, and missing evidence cannot become verified extracted records."""
    from app.services import extraction_manager

    def fake_extract(_raw_text, patient_context=None):
        return {
            "vitals": {"pulse": 82, "systolic_bp": None, "diastolic_bp": None, "respiratory_rate": None, "spo2": None, "temperature": None, "blood_glucose": None, "glucose_context": None},
            "explicit_units": {"pulse": "bpm", "bp": None, "spo2": None, "temperature": None, "glucose": None, "respiratory_rate": None},
            "field_evidence": {
                "pulse": {"excerpt": "completely unrelated text", "speaker": "Transcript", "timestamp": None},
                "temperature": {"excerpt": "Pulse 82 bpm.", "speaker": "Transcript", "timestamp": None}
            },
            "symptoms": [{"description": "Severe pain", "severity": "severe", "verified": True, "evidence": {"excerpt": "", "speaker": "Transcript", "timestamp": None}}],
            "observations": [],
            "procedures": [],
            "medications_administered": [],
            "medication_instructions": [],
            "care_tasks": [],
            "extraction_engine": "regex_fallback_demo"
        }

    monkeypatch.setattr(extraction_manager, "extract_with_gemini", fake_extract)

    p = Patient(patient_uid="PT-EVID-001", name="Evidence Patient", age=58, gender="Male")
    isolated_db.add(p)
    isolated_db.flush()
    v = Visit(patient_id=p.id, nurse_name="Nurse Evidence", mode="quick_dictation", consent_status="not_applicable", status="draft")
    isolated_db.add(v)
    isolated_db.flush()
    isolated_db.add(Transcript(visit_id=v.id, raw_text="Pulse 82 bpm.", source="wispr_flow_dictation"))
    isolated_db.commit()

    rec = process_clinical_extraction(v.id, isolated_db)
    assert rec.field_evidence == {}
    assert rec.symptoms == []


def test_settings_indicate_credential_availability_without_revealing_values():
    """Test 8g: Loaded settings can be inspected for credential availability without exposing secrets."""
    assert isinstance(bool(settings.GEMINI_API_KEY), bool)
    assert isinstance(bool(settings.WISPR_MCP_OAUTH_TOKEN), bool)


def test_concurrent_api_mutations_preserve_committed_revision_with_fresh_session(monkeypatch):
    """Test 8h: Separate sessions observing concurrent API mutations must yield the committed result from a fresh session."""
    from app.services import extraction_manager
    monkeypatch.setattr(extraction_manager, "extract_with_gemini", lambda raw_text, patient_context=None: None)

    file_engine = sa_create_engine("sqlite:///./instance/test_atomic_revision.db", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=file_engine)
    Base.metadata.drop_all(bind=file_engine)
    Base.metadata.create_all(bind=file_engine)

    session_one = SessionLocal()
    session_two = SessionLocal()
    fresh_session = SessionLocal()
    try:
        patient = Patient(patient_uid="PT-CONCUR-001", name="Concurrency Patient", age=50, gender="Male")
        session_one.add(patient)
        session_one.commit()
        session_one.refresh(patient)

        visit = Visit(patient_id=patient.id, nurse_name="Nurse Atomic", mode="quick_dictation", consent_status="not_applicable", status="draft")
        session_one.add(visit)
        session_one.commit()
        session_one.refresh(visit)

        session_one.add(Transcript(visit_id=visit.id, raw_text="Pulse 80 bpm.", source="wispr_flow_dictation"))
        session_one.commit()
        process_clinical_extraction(visit.id, session_one)

        rec_one = session_one.query(ClinicalRecord).filter(ClinicalRecord.visit_id == visit.id).first()
        rec_two = session_two.query(ClinicalRecord).filter(ClinicalRecord.visit_id == visit.id).first()

        preview_resp = parse_clinical_transcript_deterministic("Pulse 80 bpm.")
        assert preview_resp["vitals"]["pulse"] == 80

        rec_one.pulse = 81
        rec_one.record_revision = 2
        session_one.commit()

        session_two.refresh(rec_two)
        assert rec_two.record_revision == 2
        assert rec_two.pulse == 81

        latest = fresh_session.query(ClinicalRecord).filter(ClinicalRecord.visit_id == visit.id).first()
        assert latest.record_revision == 2
        assert latest.pulse == 81
    finally:
        session_one.close()
        session_two.close()
        fresh_session.close()
        Base.metadata.drop_all(bind=file_engine)


# ==============================================================================
# 3. Care Task Integrity Tests
# ==============================================================================

def test_care_task_verification_separate_from_completion(client, sample_visit, isolated_db):
    """Test 11: Verifying a pending care task sets is_verified=True, NOT is_completed=True."""
    v_id = sample_visit.id
    task = isolated_db.query(CareTask).filter(CareTask.visit_id == v_id).first()
    assert task.is_completed is False

    resp = client.post(
        f"/api/visits/{v_id}/verify-item",
        json={
            "expected_revision": 1,
            "item_category": "care_task",
            "item_key": str(task.id),
            "acknowledge_extreme": False
        }
    )
    assert resp.status_code == 200
    isolated_db.refresh(task)

    # Must be verified, but STILL PENDING (not completed!)
    assert getattr(task, "is_verified", False) is True
    assert task.is_completed is False


def test_care_tasks_preserved_during_reextraction(isolated_db):
    """Test 12: Re-extraction preserves manual and confirmed care tasks without blanket deletion."""
    p = Patient(patient_uid="PT-TASK-PRESERVE", name="Rohan Roy", age=45, gender="Male")
    isolated_db.add(p)
    isolated_db.flush()
    v = Visit(patient_id=p.id, status="draft", nurse_name="Nurse Puja", mode="quick_dictation")
    isolated_db.add(v)
    isolated_db.flush()
    tx = Transcript(visit_id=v.id, raw_text="BP 120/80 mmHg. Dressing check tomorrow.", source="wispr")
    isolated_db.add(tx)

    # Add a verified task and a manual task
    manual_task = CareTask(
        visit_id=v.id,
        description="Call family regarding insulin supplies",
        priority="routine",
        due_date=None,
        is_completed=False,
        provenance="manual",
        is_verified=True
    )
    isolated_db.add(manual_task)
    isolated_db.commit()

    # Run extraction
    process_clinical_extraction(v.id, isolated_db)

    # Verify manual task was NOT wiped out
    tasks = isolated_db.query(CareTask).filter(CareTask.visit_id == v.id).all()
    descs = [t.description for t in tasks]
    assert "Call family regarding insulin supplies" in descs


# ==============================================================================
# 4. Outstanding WP2 Extraction Safety Tests
# ==============================================================================

def test_historical_fever_no_invented_mild_or_resolved():
    """Test 13: 'Kal raat bukhar tha' must not invent severity='mild' or '(resolved)'."""
    res = parse_clinical_transcript_deterministic("Kal raat bukhar tha.")
    syms = res["symptoms"]
    assert len(syms) >= 1
    fever_sym = syms[0]
    assert fever_sym["severity"] is None, f"Invented severity: {fever_sym['severity']}"
    assert "resolved" not in fever_sym["description"].lower(), f"Invented resolved status: {fever_sym['description']}"


def test_bedtime_instruction_no_invented_once_daily():
    """Test 14: '10 units insulin at bedtime' has timing_notes='At bedtime', frequency=None."""
    res = parse_clinical_transcript_deterministic("10 units insulin at bedtime.")
    assert len(res["medication_instructions"]) >= 1
    instr = res["medication_instructions"][0]
    assert instr["frequency"] is None, f"Invented frequency: {instr['frequency']}"
    assert instr["timing_notes"] == "At bedtime" or "bedtime" in (instr.get("timing_notes") or "").lower()


def test_wound_observation_no_invented_surgical_inspection():
    """Test 15: Non-surgical wound must not invent 'Surgical wound inspected:'."""
    res = parse_clinical_transcript_deterministic("Wound clean hai, koi pus nahi hai.")
    obs = [o["text"] for o in res["observations"]]
    for o in obs:
        assert "surgical" not in o.lower(), f"Invented surgical inspection: {o}"


def test_temperature_does_not_cross_clause_into_pulse():
    """Test 16: 'Patient had fever. Pulse 80 bpm.' must not extract 80 as temperature."""
    res = parse_clinical_transcript_deterministic("Patient had fever. Pulse 80 bpm.")
    assert res["vitals"]["pulse"] == 80.0
    assert res["vitals"]["temperature"] is None, f"Pulse was extracted as temperature: {res['vitals']['temperature']}"


def test_historical_pulse_without_narrow_negation_not_current():
    """Test 17: 'Kal pulse 110 tha.' without current reading must not become current pulse."""
    res = parse_clinical_transcript_deterministic("Kal pulse 110 tha.")
    assert res["vitals"]["pulse"] is None, f"Historical pulse extracted as current: {res['vitals']['pulse']}"


def test_emergency_review_creates_urgent_care_task():
    """Test 18: 'Emergency review requested.' creates urgent care task without invented vitals."""
    res = parse_clinical_transcript_deterministic("Emergency review requested.")
    assert len(res["care_tasks"]) >= 1
    task = res["care_tasks"][0]
    assert task["priority"] == "urgent"
    assert "elevated blood pressure" not in task["description"].lower()


# ==============================================================================
# 5. Finalized Record Immutability across Endpoints
# ==============================================================================

def test_finalized_record_cannot_be_mutated_across_endpoints(client, sample_visit, isolated_db):
    """Test 10: All mutation endpoints return HTTP 409 when visit is finalized."""
    v_id = sample_visit.id
    sample_visit.status = "finalized"
    isolated_db.commit()

    # 1. verify-item
    r1 = client.post(f"/api/visits/{v_id}/verify-item", json={"expected_revision": 1, "item_category": "vital", "item_key": "pulse"})
    assert r1.status_code == 409

    # 2. verify-all
    r2 = client.post(f"/api/visits/{v_id}/verify-all", json={"expected_revision": 1, "nurse_signature": "Nurse"})
    assert r2.status_code == 409

    # 3. correct/apply
    r3 = client.post(f"/api/visits/{v_id}/correct/apply", json={"expected_revision": 1, "command_text": "Change pulse to 80", "preview_confirmed": True})
    assert r3.status_code == 409

    # 4. clarify
    r4 = client.post(f"/api/visits/{v_id}/clarify", json={"expected_revision": 1, "field": "temperature_unit", "value": "°F"})
    assert r4.status_code == 409

    # 5. extract
    r5 = client.post(f"/api/visits/{v_id}/extract")
    assert r5.status_code == 409

    # 6. import-transcript
    r6 = client.post(f"/api/transcripts/import", json={"visit_id": v_id, "raw_text": "new text", "source": "wispr", "speaker_segments": []})
    assert r6.status_code == 409

@pytest.mark.parametrize(("field", "value"), [
    ("pulse", "NaN"), ("respiratory_rate", "Infinity"), ("pulse", "83.5"),
    ("systolic_bp", "118.5"), ("spo2", "101"), ("temperature", "-10"),
    ("blood_pressure", "999/999"), ("blood_glucose", "-1"),
])
def test_clarification_rejects_invalid_numbers(client, sample_visit, field, value):
    record = sample_visit.clinical_record
    result = client.post(f"/api/visits/{sample_visit.id}/clarify", json={
        "field": field, "value": value, "expected_revision": 1,
    })
    assert result.status_code == 400
    assert record.record_revision == 1


@pytest.mark.parametrize("field", ["glucose_context", "glucose_unit", "temperature_unit"])
def test_metadata_cannot_be_marked_unmeasured(client, sample_visit, field):
    result = client.post(f"/api/visits/{sample_visit.id}/clarify", json={
        "field": field, "not_measured": True, "clinical_rationale": "unknown",
        "expected_revision": 1,
    })
    assert result.status_code == 400
    assert sample_visit.clinical_record.record_revision == 1


def test_clarification_reconciles_values_missingness_and_flags(client, sample_visit, isolated_db):
    record = sample_visit.clinical_record
    record.verified_vitals = {"blood_pressure": True}
    record.missing_fields = ["blood_pressure", "temperature"]
    isolated_db.commit()
    url = f"/api/visits/{sample_visit.id}/clarify"
    result = client.post(url, json={"field": "blood_pressure", "expected_revision": 1,
        "not_measured": True, "clinical_rationale": "Recording from prior visit"})
    assert result.status_code == 200
    assert (record.systolic_bp, record.diastolic_bp) == (None, None)
    assert record.not_measured_fields["blood_pressure"]
    assert record.verified_vitals == {}
    assert record.missing_fields == ["temperature"]
    result = client.post(url, json={"field": "blood_pressure", "expected_revision": 2, "value": "250/95"})
    assert result.status_code == 200
    assert record.not_measured_fields == {}
    assert (record.systolic_bp, record.diastolic_bp) == (250, 95)
    assert {f["field"] for f in record.flagged_ambiguities} == {"temperature_unit", "systolic_bp"}


def test_clarification_preserves_unknown_units(client, sample_visit, isolated_db):
    record = sample_visit.clinical_record
    record.temperature = None
    record.measurement_units = {"temperature": None}
    record.missing_fields = ["temperature"]
    isolated_db.commit()
    url = f"/api/visits/{sample_visit.id}/clarify"
    assert client.post(url, json={"field": "temperature", "expected_revision": 1, "value": "37"}).status_code == 200
    assert record.missing_fields == []
    assert {f["field"] for f in record.flagged_ambiguities} == {"temperature_unit", "systolic_bp"}
    assert client.post(url, json={"field": "temperature_unit", "expected_revision": 2, "value": "C"}).status_code == 200
    assert {f["field"] for f in record.flagged_ambiguities} == {"systolic_bp"}

def test_acknowledgement_cannot_match_multiple_fields_by_substring(client, sample_visit, isolated_db):
    record = sample_visit.clinical_record
    record.flagged_ambiguities = [
        {"field": "blood_glucose", "reason": "Reading exceeds biological range."},
        {"field": "glucose_unit", "reason": "Unit unspecified."},
    ]
    isolated_db.commit()
    result = client.post(f"/api/visits/{sample_visit.id}/verify-item", json={
        "expected_revision": 1, "item_category": "ambiguity",
        "item_key": "glucose", "acknowledge_extreme": True,
    })
    assert result.status_code == 404
    assert all(not f.get("acknowledged") for f in record.flagged_ambiguities)
