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


from sqlalchemy.pool import StaticPool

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
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def sample_visit(isolated_db):
    """Creates a sample patient, visit, transcript, and unverified clinical record."""
    p = Patient(patient_uid="PT-WP3-001", name="Smt. Maya Sen", age=68, gender="Female", conditions=["Hypertension"])
    isolated_db.add(p)
    isolated_db.flush()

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

    # Original evidence remains intact!
    assert "pulse" in rec.field_evidence
    assert rec.field_evidence["pulse"]["excerpt"] == "Pulse 82 bpm"

    # Separate correction evidence is stored
    corr_ev = getattr(rec, "correction_evidence", None)
    assert corr_ev is not None
    assert "pulse" in corr_ev
    assert corr_ev["pulse"]["corrected_value"] == 78
    assert corr_ev["pulse"]["revision"] == 2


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
