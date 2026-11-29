"""
Targeted Test Suite for Phase 3:
Tests all 9 clinical corrections:
1. Configurable clinical review thresholds (preserves extremes, flags for human review, no 'normal/safe' claims).
2. Never silently infer ambiguous measurement units (flags missing units/context).
3. Advanced Clinical NLP: Negation, historical symptoms, conflicting readings, decimal values, spoken corrections.
4. Strict evidence excerpt substring validation against transcript; preserves speaker labels & timestamps.
5. Extraction of pending care tasks, respiratory rate, and medication evidence.
6. Deterministic engine extraction across all 5 synthetic demo scenarios.
7. Finalized record immutability (409 Conflict) and re-extraction revision increments.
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
from app.services.clinical_rules import (
    evaluate_vitals_thresholds,
    evaluate_unit_ambiguities,
    detect_missing_standard_fields,
    BIOLOGICAL_BOUNDARIES
)
from app.services.extraction_manager import process_clinical_extraction

TEST_DB_URL = "sqlite:///:memory:"
engine = create_engine(TEST_DB_URL, connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="function")
def db_session():
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()

    p = Patient(
        patient_uid="SYN-PAT-301",
        name="Ramesh Sharma",
        age=72,
        gender="Male",
        conditions=["Type 2 Diabetes Mellitus", "Hypertension"],
        allergies=["Penicillin"]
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
        yield test_client
    app.dependency_overrides.clear()


# ==============================================================================
# 1. Biological Review Thresholds & Ambiguity Rules Tests (Corrections 1 & 2)
# ==============================================================================

def test_biological_thresholds_flag_extreme_readings():
    """Verify extreme readings are preserved and flagged without declaring in-bound readings safe."""
    extreme_vitals = {
        "systolic_bp": 270,  # > 240
        "diastolic_bp": 150, # > 140
        "pulse": 195,        # > 180
        "spo2": 55.0,        # < 60
        "temperature": 107.5,# > 106
        "blood_glucose": 750 # > 600
    }
    flags = evaluate_vitals_thresholds(extreme_vitals)
    flagged_fields = [f["field"] for f in flags]
    assert "systolic_bp" in flagged_fields
    assert "diastolic_bp" in flagged_fields
    assert "pulse" in flagged_fields
    assert "spo2" in flagged_fields
    assert "temperature" in flagged_fields
    assert "blood_glucose" in flagged_fields


def test_systolic_less_than_diastolic_flagged():
    """Verify transposed blood pressure readings are flagged as ambiguity."""
    transposed = {"systolic_bp": 70, "diastolic_bp": 110}
    flags = evaluate_vitals_thresholds(transposed)
    assert any(f["field"] == "blood_pressure" for f in flags)


def test_missing_unit_and_context_flagged_without_silent_inference():
    """Verify ambiguous units or missing glucose context are flagged without silent defaults."""
    vitals = {"temperature": 38.5, "blood_glucose": 145.0, "glucose_context": None}
    explicit_units = {"temperature": None, "glucose": "mg/dL"}
    flags = evaluate_unit_ambiguities(vitals, explicit_units)
    flagged_fields = [f["field"] for f in flags]
    assert "temperature_unit" in flagged_fields
    assert "glucose_context" in flagged_fields


# ==============================================================================
# 2. Advanced Clinical NLP: Negation, History, Spoken Corrections, Decimals
# ==============================================================================

def test_negation_and_historical_symptom_parsing():
    """Verify 'no fever' is not marked active and past fever is marked historical."""
    transcript = (
        "Kal raat ko thoda bukhar jaisa lag raha tha. Temperature check karte hain... "
        "98.4 F, no fever right now. Wound clean hai, koi pus drainage nahi hai."
    )
    result = parse_clinical_transcript_deterministic(transcript)
    
    # 1. Temperature decimal parsed
    assert result["vitals"]["temperature"] == 98.4
    
    # 2. Historical fever in symptoms
    symptom_descs = [s["description"].lower() for s in result["symptoms"]]
    assert any("previous night" in s or "resolved" in s for s in symptom_descs)
    
    # 3. Negated current fever in observations
    obs_texts = [o["text"].lower() for o in result["observations"]]
    assert any("no current fever" in o or "afebrile" in o for o in obs_texts)
    
    # 4. Negated drainage in wound observation
    assert any("no active pus" in o or "no pus" in o for o in obs_texts)


def test_spoken_midstream_correction_handling():
    """Verify mid-sentence spoken corrections preserve the final corrected value."""
    transcript = "Blood pressure dekhte hain... BP 145 by 95... wait, 138 by 86 mmHg. Pulse 82 bpm."
    result = parse_clinical_transcript_deterministic(transcript)
    assert result["vitals"]["systolic_bp"] == 138
    assert result["vitals"]["diastolic_bp"] == 86
    assert result["vitals"]["pulse"] == 82


def test_medication_administration_vs_instructions_distinction():
    """Verify administered drugs are separated from patient home instructions."""
    transcript = (
        "Ami ekhoni 2.5mg Salbutamol respules nebulizer diye administer korchi. "
        "Raat ke khane ke baad 10 units Lantus insulin time pe lena hai."
    )
    result = parse_clinical_transcript_deterministic(transcript)
    
    # Administered
    admin = result["medications_administered"]
    assert len(admin) >= 1
    assert "Salbutamol" in admin[0]["name"]
    assert "2.5" in admin[0]["dosage"]
    assert admin[0]["route"] == "Nebulization"
    
    # Instructions
    instr = result["medication_instructions"]
    assert len(instr) >= 1
    assert "Lantus" in instr[0]["name"]
    assert "10 units" in instr[0]["dosage"]


def test_evidence_excerpt_exact_substring_validation():
    """Verify all evidence excerpts exist verbatim in transcript."""
    transcript = "Blood pressure dekh rahi hoon... BP hai 138 by 86 mmHg. Pulse 82 bpm hai."
    result = parse_clinical_transcript_deterministic(transcript)
    field_evidence = result["field_evidence"]
    
    assert "systolic_bp" in field_evidence
    excerpt = field_evidence["systolic_bp"]["excerpt"]
    assert excerpt in transcript
    assert field_evidence["systolic_bp"]["speaker"] == "Transcript"


# ==============================================================================
# 3. API & Extraction Pipeline Tests (End-to-End)
# ==============================================================================

def test_extract_visit_record_api_flow(client, db_session):
    """Verify POST /api/visits/{id}/extract creates ClinicalRecord, increments revision, and adds CareTasks."""
    p = db_session.query(Patient).first()
    
    # 1. Create visit and transcript
    v = Visit(patient_id=p.id, nurse_name="Nurse Ananya", mode="quick_dictation", consent_status="not_applicable", status="draft")
    db_session.add(v)
    db_session.commit()
    db_session.refresh(v)
    
    tx = Transcript(
        visit_id=v.id,
        raw_text="Namaste Ramesh ji. Blood pressure hai 138 by 86 mmHg. Pulse 82 bpm. Fasting sugar 154 mg/dL. Main doctor saab ko routine update bhej rahi hoon.",
        source="wispr_flow_dictation"
    )
    db_session.add(tx)
    db_session.commit()

    # 2. Call Extract API
    res = client.post(f"/api/visits/{v.id}/extract")
    assert res.status_code == 200
    data = res.json()
    assert data["visit_id"] == v.id
    assert data["systolic_bp"] == 138
    assert data["diastolic_bp"] == 86
    assert data["pulse"] == 82
    assert data["blood_glucose"] == 154.0
    assert data["glucose_context"] == "Fasting"
    assert data["verification_status"] == "unverified"
    assert data["confirmed_by_nurse"] is False
    assert data["record_revision"] == 1

    # 3. Verify Visit status transitioned to 'in_review'
    db_session.refresh(v)
    assert v.status == "in_review"
    assert len(v.care_tasks) >= 1
    assert "physician" in v.care_tasks[0].description.lower() or "update" in v.care_tasks[0].description.lower()


def test_reextraction_increments_revision_and_resets_verification(client, db_session):
    """Verify re-extracting increments record_revision and sets verification_status back to 'unverified'."""
    p = db_session.query(Patient).first()
    v = Visit(patient_id=p.id, nurse_name="Nurse Ananya", mode="quick_dictation", consent_status="not_applicable", status="draft")
    db_session.add(v)
    db_session.commit()
    
    tx = Transcript(visit_id=v.id, raw_text="BP hai 120 by 80 mmHg. Pulse 72 bpm.", source="wispr_flow_dictation")
    db_session.add(tx)
    db_session.commit()

    # First extraction
    res1 = client.post(f"/api/visits/{v.id}/extract")
    assert res1.json()["record_revision"] == 1

    # Manually simulate nurse verification
    rec = db_session.query(ClinicalRecord).filter(ClinicalRecord.visit_id == v.id).first()
    rec.verification_status = "verified"
    rec.confirmed_by_nurse = True
    db_session.commit()

    # Second extraction on updated transcript
    tx.raw_text = "BP hai 130 by 84 mmHg. Pulse 78 bpm."
    db_session.commit()
    res2 = client.post(f"/api/visits/{v.id}/extract")
    data2 = res2.json()
    
    assert data2["record_revision"] == 2
    assert data2["verification_status"] == "unverified"
    assert data2["confirmed_by_nurse"] is False
    assert data2["systolic_bp"] == 130


def test_finalized_record_is_immutable(client, db_session):
    """Verify extraction returns 409 Conflict if visit status is finalized (Correction 7)."""
    p = db_session.query(Patient).first()
    v = Visit(patient_id=p.id, nurse_name="Nurse Ananya", mode="quick_dictation", consent_status="not_applicable", status="finalized")
    db_session.add(v)
    db_session.commit()
    
    tx = Transcript(visit_id=v.id, raw_text="BP hai 120 by 80 mmHg.", source="wispr_flow_dictation")
    db_session.add(tx)
    db_session.commit()

    res = client.post(f"/api/visits/{v.id}/extract")
    assert res.status_code == 409
    assert "legally immutable" in res.json()["detail"]


def test_all_five_synthetic_scenarios_extract_successfully(client, db_session):
    """Verify all 5 synthetic consultation scenarios in data/demo_transcripts.json parse cleanly."""
    import json
    import os
    
    demo_file = os.path.join(os.path.dirname(__file__), "..", "data", "demo_transcripts.json")
    with open(demo_file, "r", encoding="utf-8") as f:
        demo_data = json.load(f)
    
    scenarios = demo_data.get("synthetic_demo_transcripts", [])
    assert len(scenarios) >= 5

    for scen in scenarios:
        res = parse_clinical_transcript_deterministic(scen["raw_text"], scen.get("speaker_segments", []))
        # Vitals parsed
        assert res["vitals"]["systolic_bp"] is not None or res["vitals"]["spo2"] is not None
        # Engine identified
        assert res["extraction_engine"] == "regex_fallback_demo"
        # Evidence populated
        assert len(res["field_evidence"]) > 0
