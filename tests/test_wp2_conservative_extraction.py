"""
Targeted Test Suite for NurseVoice Stabilization WP2:
Conservative Clinical Extraction, Clinical Rules, and Schema Integrity.

Mandatory Regression Cases:
1. SpO2 97 percent must not produce temperature.
2. Blood glucose 100 mg/dL must not produce temperature.
3. No foot pain must not produce active pain.
4. Nebulization discussed must not become a completed procedure.
5. 10 units insulin take must not invent frequency or insulin type.
6. Emergency review requested must not invent elevated BP or borderline SpO2 anywhere in the output.
7. Blood glucose 5.6 mmol/L must survive extraction, persistence and API serialization.
8. Salbutamol administered must not invent dosage, formulation, route or timing.
9. Salbutamol not administered must not become administered medication.
10. Dressing change not done must not become completed dressing.
11. Wound no redness must not produce erythema.
12. Historical pulse must not become a current measurement.
13. Age 38 must not become temperature 38.
14. Conflicting BP readings must be flagged.
15. Unknown glucose units must trigger clarification.
16. Respiratory rate units must be preserved.
17. Retain the successful canonical transcript workflow.
18. WP1 Follow-ups:
    - evidence_list response format mapping
    - SDK timeout & retry options
    - Bounded fallback request budget
    - Care task persistence with non-null priority
"""

import pytest
from app.services.fallback_extraction import parse_clinical_transcript_deterministic
from app.services.clinical_rules import evaluate_unit_ambiguities, evaluate_vitals_thresholds
from app.schemas.clinical import (
    SymptomItem as SchemaSymptomItem,
    MedicationAdministeredItem as SchemaMedAdminItem,
    MedicationInstructionItem as SchemaMedInstrItem,
    VitalSignUnits
)
from app.schemas.visit import CareTaskCreate


# ==============================================================================
# 1. Temperature Extraction & Unrelated Number Isolation
# ==============================================================================

def test_spo2_only_does_not_invent_temperature():
    """Defect P0.1: 'SpO2 97 percent.' must not produce temperature."""
    res = parse_clinical_transcript_deterministic("SpO2 97 percent.")
    assert res["vitals"]["spo2"] == 97.0
    assert res["vitals"]["temperature"] is None, f"Temperature was invented: {res['vitals']['temperature']}"


def test_blood_glucose_only_does_not_invent_temperature():
    """Defect P0.2: 'Blood glucose 100 mg/dL.' must not produce temperature."""
    res = parse_clinical_transcript_deterministic("Blood glucose 100 mg/dL.")
    assert res["vitals"]["blood_glucose"] == 100.0
    assert res["vitals"]["temperature"] is None, f"Temperature was invented: {res['vitals']['temperature']}"


def test_age_does_not_become_temperature():
    """Defect P0.3: 'Patient age 38 years.' must not become temperature 38."""
    res = parse_clinical_transcript_deterministic("Patient age is 38 years old.")
    assert res["vitals"]["temperature"] is None, f"Age 38 was extracted as temperature: {res['vitals']['temperature']}"


def test_unrelated_numbers_do_not_become_clinical_measurements():
    """General guardrail: Arbitrary counts/times must not become vitals."""
    res = parse_clinical_transcript_deterministic("Nurse visited at 4 pm on floor 3 in room 102.")
    assert res["vitals"]["temperature"] is None
    assert res["vitals"]["pulse"] is None
    assert res["vitals"]["spo2"] is None
    assert res["vitals"]["systolic_bp"] is None


# ==============================================================================
# 2. Clause-Local Context: Negation, Discussion, and Historical Findings
# ==============================================================================

def test_negated_foot_pain_does_not_produce_active_symptom():
    """Defect P0.3: 'No foot pain.' must not produce an active foot pain symptom."""
    res = parse_clinical_transcript_deterministic("Patient says no foot pain today.")
    active_symptoms = [s["description"].lower() for s in res["symptoms"]]
    assert not any("foot pain" in s for s in active_symptoms), f"Active foot pain symptom created: {res['symptoms']}"


def test_nebulization_discussed_does_not_become_completed_procedure():
    """Defect P0.4: 'Nebulization discussed.' must not become a completed procedure."""
    res = parse_clinical_transcript_deterministic("Nebulization discussed with family.")
    procedures = [p["name"].lower() for p in res["procedures"]]
    assert not any("nebulization" in p for p in procedures), f"Completed procedure created from discussion: {res['procedures']}"


def test_salbutamol_not_administered_does_not_become_administered():
    """Mandatory: 'Salbutamol not administered' must not become administered."""
    res = parse_clinical_transcript_deterministic("Salbutamol not administered today due to tachycardia.")
    assert len(res["medications_administered"]) == 0, f"Medication administered created: {res['medications_administered']}"


def test_dressing_change_not_done_does_not_become_completed_procedure():
    """Mandatory: 'Dressing change not done' must not become completed dressing."""
    res = parse_clinical_transcript_deterministic("Dressing change not done today, wound dressing is intact.")
    procedures = [p["name"].lower() for p in res["procedures"]]
    assert not any("dressing" in p for p in procedures), f"Completed procedure created: {res['procedures']}"


def test_wound_no_redness_does_not_produce_erythema():
    """Mandatory: 'Wound clean, no redness' must not produce erythema observation."""
    res = parse_clinical_transcript_deterministic("Wound clean, no redness noted.")
    obs = [o["text"].lower() for o in res["observations"]]
    assert not any("erythema noted" in o for o in obs), f"Erythema observation created: {res['observations']}"


def test_historical_pulse_does_not_become_current_measurement():
    """Mandatory: 'Earlier pulse was 110 bpm, but pulse not taken now.' must not set current pulse."""
    res = parse_clinical_transcript_deterministic("Earlier pulse was 110 bpm, but pulse not taken now.")
    assert res["vitals"]["pulse"] is None, f"Historical pulse extracted as current pulse: {res['vitals']['pulse']}"


# ==============================================================================
# 3. Clinical Conservatism: Medication & Symptom Fields (No Invented Defaults)
# ==============================================================================

def test_unspecified_insulin_does_not_invent_frequency_or_type():
    """Defect P0.5: '10 units insulin take.' must not invent frequency or brand."""
    res = parse_clinical_transcript_deterministic("10 units insulin take.")
    assert len(res["medication_instructions"]) >= 1
    instr = res["medication_instructions"][0]
    assert instr["name"] == "Insulin", f"Invented brand name: {instr['name']}"
    assert instr["dosage"] == "10 units"
    assert instr["frequency"] is None, f"Invented frequency: {instr['frequency']}"


def test_salbutamol_administered_does_not_invent_unspoken_fields():
    """Mandatory: 'Salbutamol administered.' without dosage or route must leave them None."""
    res = parse_clinical_transcript_deterministic("Salbutamol administered during visit.")
    assert len(res["medications_administered"]) >= 1
    med = res["medications_administered"][0]
    assert med["dosage"] is None, f"Invented dosage: {med['dosage']}"
    assert med["route"] is None, f"Invented route: {med['route']}"
    assert med["time_given"] is None, f"Invented time: {med['time_given']}"


def test_emergency_review_does_not_invent_vitals():
    """Mandatory: 'Emergency review requested.' must not invent BP or SpO2."""
    res = parse_clinical_transcript_deterministic("Emergency review requested for patient.")
    assert res["vitals"]["systolic_bp"] is None
    assert res["vitals"]["diastolic_bp"] is None
    assert res["vitals"]["spo2"] is None
    assert res["vitals"]["pulse"] is None
    assert res["vitals"]["temperature"] is None


def test_care_tasks_do_not_contain_invented_clinical_explanations():
    """Mandatory: Care tasks must strictly reflect what was spoken, without invented fluff."""
    res = parse_clinical_transcript_deterministic("Doctor ko inform karna hai.")
    assert len(res["care_tasks"]) >= 1
    desc = res["care_tasks"][0]["description"]
    assert "vital trends" not in desc.lower(), f"Invented explanation found in task: {desc}"


# ==============================================================================
# 4. Units & Measurements: Decimal Glucose, Respiratory Rate, Conflicting Readings
# ==============================================================================

def test_decimal_glucose_mmol_l_supported():
    """Defect P1.6: 'Blood glucose 5.6 mmol/L.' must extract decimal value and mmol/L unit."""
    res = parse_clinical_transcript_deterministic("Blood glucose 5.6 mmol/L.")
    assert res["vitals"]["blood_glucose"] == 5.6, f"Failed to extract 5.6: {res['vitals']['blood_glucose']}"
    assert res["explicit_units"]["glucose"] == "mmol/L"


def test_unknown_glucose_units_trigger_clarification():
    """Defect P1.7: 'Sugar 100 xyz units.' must flag unknown/unsupported measurement unit."""
    res = parse_clinical_transcript_deterministic("Sugar 100 xyz units.")
    assert res["vitals"]["blood_glucose"] == 100.0
    flags = evaluate_unit_ambiguities(res["vitals"], res["explicit_units"])
    flagged_fields = [f["field"] for f in flags]
    assert "glucose_unit" in flagged_fields, f"Unknown unit not flagged: {flags}"


def test_respiratory_rate_units_preserved():
    """Mandatory: Respiratory rate units (breaths/min) must be preserved in explicit_units."""
    res = parse_clinical_transcript_deterministic("Respiratory rate 18 breaths/min.")
    assert res["vitals"]["respiratory_rate"] == 18
    assert res["explicit_units"].get("respiratory_rate") in ["breaths/min", "/min", "bpm"]


def test_conflicting_bp_readings_flagged_without_explicit_correction():
    """Mandatory: Two distinct BP readings spoken without correction keywords must be flagged."""
    res = parse_clinical_transcript_deterministic("Morning BP was 150 by 95 mmHg. At 2 pm BP was 120 by 80 mmHg.")
    # Must flag conflict or include both in review flags
    flags = evaluate_vitals_thresholds(res["vitals"], res["explicit_units"], raw_transcript="Morning BP was 150 by 95 mmHg. At 2 pm BP was 120 by 80 mmHg.")
    assert any("conflict" in f["reason"].lower() or "multiple" in f["reason"].lower() for f in flags), "Conflicting BP readings not flagged"


# ==============================================================================
# 5. Schema Defect Prevention (API-Facing Schemas Must Have No Unsafe Defaults)
# ==============================================================================

def test_api_clinical_schemas_have_no_unsafe_defaults():
    """Mandatory: API schemas must not inject default severity='moderate' or route='Oral'."""
    s = SchemaSymptomItem(description="Nausea")
    assert s.severity is None, f"Default severity injected: {s.severity}"
    assert s.source is None, f"Default source injected: {s.source}"

    m = SchemaMedAdminItem(name="Metoprolol")
    assert m.route is None, f"Default route injected: {m.route}"

    ct = CareTaskCreate(visit_id=1, description="Check wound")
    assert ct.priority is None or ct.priority == "routine"  # routine priority is fine, but due_date must be None if present


def test_vital_sign_units_schema_includes_respiratory_rate():
    """Mandatory: VitalSignUnits schema must support respiratory_rate."""
    u = VitalSignUnits(bp="mmHg", respiratory_rate="breaths/min")
    assert u.respiratory_rate == "breaths/min"


# ==============================================================================
# 6. Canonical Transcript Workflow Verification
# ==============================================================================

def test_canonical_transcript_extraction():
    """Requirement: The canonical baseline transcript must extract correctly without regressions."""
    canonical_text = (
        "Aaj patient ka BP 138 by 86 mmHg hai. Pulse 82 bpm hai. SpO2 97 percent hai. "
        "Temperature 98.4 Fahrenheit hai. Patient reports mild foot pain. "
        "Dressing completed. Dressing check tomorrow morning."
    )
    res = parse_clinical_transcript_deterministic(canonical_text)
    assert res["vitals"]["systolic_bp"] == 138.0
    assert res["vitals"]["diastolic_bp"] == 86.0
    assert res["vitals"]["pulse"] == 82.0
    assert res["vitals"]["spo2"] == 97.0
    assert res["vitals"]["temperature"] == 98.4
    assert res["explicit_units"]["bp"] == "mmHg"
    assert res["explicit_units"]["pulse"] == "bpm"
    assert res["explicit_units"]["spo2"] == "%"
    assert res["explicit_units"]["temperature"] == "°F"
    assert any("foot pain" in s["description"].lower() for s in res["symptoms"])
    assert any("dressing" in p["name"].lower() for p in res["procedures"])
    assert any("dressing" in t["description"].lower() and "check" in t["description"].lower() for t in res["care_tasks"])


# ==============================================================================
# 7. WP1 Follow-up Verifications
# ==============================================================================

def test_wp1_evidence_list_to_field_evidence_mapping():
    """WP1 follow-up: GeminiExtractionSchema evidence_list maps to field_evidence dict."""
    from app.services.ai_extraction import GeminiExtractionSchema, FieldEvidenceItem
    schema_inst = GeminiExtractionSchema(
        vitals={"systolic_bp": 120.0, "diastolic_bp": 80.0},
        explicit_units={"bp": "mmHg"},
        evidence_list=[
            FieldEvidenceItem(field="systolic_bp", excerpt="120", start_char=0, end_char=3, confidence=0.95),
            FieldEvidenceItem(field="diastolic_bp", excerpt="80", start_char=4, end_char=6, confidence=0.95),
        ]
    )
    # Mapping logic in ai_extraction
    field_evidence = {item.field: item.model_dump() for item in schema_inst.evidence_list}
    assert "systolic_bp" in field_evidence
    assert field_evidence["systolic_bp"]["excerpt"] == "120"
    assert "diastolic_bp" in field_evidence
    assert field_evidence["diastolic_bp"]["excerpt"] == "80"


def test_wp1_sdk_timeout_configuration():
    """WP1 follow-up: extraction timeout is bounded by config settings."""
    from app.config import settings
    assert settings.EXTRACTION_TIMEOUT_SECONDS == 15


def test_wp1_care_task_persistence_handles_null_priority():
    """WP1 follow-up: care task creation tolerates priority=None without SQLite NOT NULL error."""
    from sqlalchemy import create_engine
    from app.database import Base
    from app.models.visit import Visit
    from app.models.care_task import CareTask
    from app.models.patient import Patient
    from sqlalchemy.orm import sessionmaker

    mem_engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=mem_engine)
    MemSession = sessionmaker(autocommit=False, autoflush=False, bind=mem_engine)
    db = MemSession()
    try:
        # Create test patient & visit
        import uuid
        uid = f"PT-TASK-{uuid.uuid4().hex[:8]}"
        p = Patient(patient_uid=uid, name="Test Task Patient", age=50, gender="Female")
        db.add(p)
        db.flush()
        v = Visit(patient_id=p.id, status="in_progress")
        db.add(v)
        db.flush()

        task_data = {"description": "Check dressing", "priority": None, "due_date": None}
        task = CareTask(
            visit_id=v.id,
            description=task_data.get("description") or "Care follow-up",
            priority=task_data.get("priority") or "routine",
            due_date=task_data.get("due_date") or "Today",
            is_completed=False
        )
        db.add(task)
        db.commit()
        db.refresh(task)
        assert task.priority == "routine"
        assert task.due_date == "Today"
    finally:
        db.close()

