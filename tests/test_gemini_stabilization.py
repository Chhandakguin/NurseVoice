"""
Targeted Regression Test Suite for NurseVoice Stabilization WP1 — Gemini Integration.

Mandatory tests:
1. Valid structured response accepted.
2. Invalid structured response rejected safely (returns None / triggers fallback).
3. Missing API key triggers fallback (returns None).
4. Timeout triggers fallback (returns None when request times out).
5. Missing clinical values remain null (no silent invented numbers/defaults).
6. Model-generated verification flags cannot mark a record verified (all verified flags must be False).
7. One live synthetic Gemini extraction returns a valid structured clinical record with extraction_engine identifying Gemini.
"""

import json
from unittest.mock import patch, MagicMock
import pytest

from app.config import settings
from app.services.ai_extraction import (
    extract_with_gemini,
    StructuredExtractionResult,
    SymptomItem,
    CareTaskItem,
    VitalsSchema,
    ExplicitUnitsSchema
)


# ==============================================================================
# 1. Pydantic Schema Defaults & Strict Clinical Rules
# ==============================================================================

def test_symptom_schema_has_no_unsupported_defaults():
    """Requirement 6: SymptomItem must not invent severity or source defaults."""
    symptom = SymptomItem(description="Headache")
    # Must NOT invent 'moderate' or 'patient_reported' if not explicitly stated
    assert symptom.severity is None, f"Expected severity=None, got '{symptom.severity}'"
    assert symptom.source is None, f"Expected source=None, got '{symptom.source}'"


def test_care_task_schema_has_no_invented_due_date():
    """Requirement 6: CareTaskItem must not invent due_date='Today'."""
    task = CareTaskItem(description="Check blood pressure")
    assert task.due_date is None, f"Expected due_date=None, got '{task.due_date}'"


def test_missing_clinical_values_remain_null():
    """Requirement: Unmentioned vitals must remain None in the validated model."""
    vitals = VitalsSchema(systolic_bp=120.0)
    assert vitals.diastolic_bp is None
    assert vitals.pulse is None
    assert vitals.respiratory_rate is None
    assert vitals.spo2 is None
    assert vitals.temperature is None
    assert vitals.blood_glucose is None


# ==============================================================================
# 2. Acceptance of Valid Structured Responses & Safety on Invalid Responses
# ==============================================================================

def test_valid_structured_response_accepted():
    """Requirement 1: Valid structured response conforms and is accepted."""
    mock_payload = {
        "vitals": {
            "systolic_bp": 138.0,
            "diastolic_bp": 86.0,
            "pulse": 82.0,
            "respiratory_rate": None,
            "spo2": 97.0,
            "temperature": 98.4,
            "blood_glucose": None,
            "glucose_context": None
        },
        "explicit_units": {
            "bp": "mmHg",
            "pulse": "bpm",
            "spo2": "percent",
            "temperature": "°F",
            "glucose": None
        },
        "field_evidence": {
            "systolic_bp": {"excerpt": "BP 138 by 86 mmHg", "speaker": "Nurse", "timestamp": None}
        },
        "symptoms": [
            {"description": "foot pain", "severity": "mild", "source": "patient", "evidence": {"excerpt": "mild foot pain"}}
        ],
        "observations": [],
        "procedures": [
            {"name": "Wound Dressing", "notes": "completed", "evidence": {"excerpt": "Dressing completed"}}
        ],
        "medications_administered": [],
        "medication_instructions": [],
        "care_tasks": [
            {"description": "Check dressing", "priority": "routine", "due_date": "tomorrow morning"}
        ]
    }

    mock_resp = MagicMock()
    mock_resp.text = json.dumps(mock_payload)

    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = mock_resp

    with patch("app.config.settings.GEMINI_API_KEY", "mock-valid-key"), \
         patch("google.genai.Client", return_value=mock_client):
        result = extract_with_gemini("Sample transcript")
        assert result is not None
        assert "gemini" in result["extraction_engine"].lower()
        assert result["vitals"]["systolic_bp"] == 138.0
        assert result["symptoms"][0]["description"] == "foot pain"


def test_invalid_structured_response_rejected_safely():
    """Requirement 2: Malformed or mismatched JSON is rejected safely without crashing."""
    mock_resp = MagicMock()
    mock_resp.text = json.dumps({"unrecognized_root": "data", "invalid_types": 123})

    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = mock_resp

    with patch("app.config.settings.GEMINI_API_KEY", "mock-valid-key"), \
         patch("google.genai.Client", return_value=mock_client):
        result = extract_with_gemini("Sample transcript")
        # Must return None so extraction manager safely triggers fallback
        assert result is None


# ==============================================================================
# 3. Missing Key & Timeout Gateways
# ==============================================================================

def test_missing_api_key_triggers_fallback():
    """Requirement 3: When GEMINI_API_KEY is empty/None, function immediately returns None."""
    with patch("app.config.settings.GEMINI_API_KEY", None):
        result = extract_with_gemini("Patient BP 120/80")
        assert result is None


def test_timeout_triggers_fallback():
    """Requirement 4: Request exceeding timeout raises exception and returns None."""
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = TimeoutError("Request timed out after 15s")

    with patch("app.config.settings.GEMINI_API_KEY", "mock-valid-key"), \
         patch("google.genai.Client", return_value=mock_client):
        result = extract_with_gemini("Patient BP 120/80")
        assert result is None


# ==============================================================================
# 4. Clinical Verification Integrity Gateway
# ==============================================================================

def test_model_generated_verification_flags_cannot_mark_record_verified():
    """Requirement 6: Verification flags hallucinated by Gemini must be stripped to False."""
    mock_payload = {
        "vitals": {"systolic_bp": 120.0},
        "explicit_units": {"bp": "mmHg"},
        "field_evidence": {},
        "symptoms": [{"description": "cough", "verified": True}],  # Model trying to verify itself
        "observations": [{"text": "alert", "verified": True}],
        "procedures": [{"name": "injection", "verified": True}],
        "medications_administered": [{"name": "Paracetamol", "verified": True}],
        "medication_instructions": [{"name": "Cetirizine", "verified": True}],
        "care_tasks": []
    }

    mock_resp = MagicMock()
    mock_resp.text = json.dumps(mock_payload)

    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = mock_resp

    with patch("app.config.settings.GEMINI_API_KEY", "mock-valid-key"), \
         patch("google.genai.Client", return_value=mock_client):
        result = extract_with_gemini("Sample transcript")
        assert result is not None
        # All items MUST have verified == False
        assert result["symptoms"][0]["verified"] is False
        assert result["observations"][0]["verified"] is False
        assert result["procedures"][0]["verified"] is False
        assert result["medications_administered"][0]["verified"] is False
        assert result["medication_instructions"][0]["verified"] is False


# ==============================================================================
# 5. Live Synthetic Gemini Extraction Test
# ==============================================================================

@pytest.mark.live
def test_live_synthetic_gemini_extraction():
    """
    Requirement 7: Live synthetic Gemini extraction returns a valid structured clinical record.
    extraction_engine must explicitly identify Gemini.
    Fallback to regex must FAIL this test.
    """
    if not settings.GEMINI_API_KEY:
        pytest.skip("GEMINI_API_KEY is not configured in settings")

    synthetic_transcript = (
        "Aaj patient Ramesh Sharma ka blood pressure 138 by 86 mmHg hai. "
        "Pulse rate 82 bpm record hua, SpO2 97 percent hai, aur temperature 98.4 Fahrenheit hai. "
        "Patient reports mild foot pain near right heel. Wound dressing completed on left knee. "
        "Dressing check scheduled for tomorrow morning."
    )

    result = extract_with_gemini(synthetic_transcript, patient_context={"age": 72, "gender": "Male"})

    assert result is not None, "Live Gemini extraction returned None (fell back to regex or failed)"
    engine = result.get("extraction_engine", "")
    assert "gemini" in engine.lower(), f"Expected Gemini extraction engine, got: {engine}"

    # Verify structured vitals
    vitals = result.get("vitals", {})
    assert vitals.get("systolic_bp") == 138
    assert vitals.get("diastolic_bp") == 86
    assert vitals.get("pulse") == 82
    assert vitals.get("spo2") == 97
    assert vitals.get("temperature") == 98.4

    # Verify units
    units = result.get("explicit_units", {})
    assert units.get("bp") == "mmHg"
    assert units.get("pulse") == "bpm"
    assert units.get("spo2") in ["%", "percent"]
    assert units.get("temperature") in ["°F", "Fahrenheit", "F"]

    # Verify symptoms & procedures & tasks
    symptoms = result.get("symptoms", [])
    assert any("foot pain" in s.get("description", "").lower() for s in symptoms)

    procedures = result.get("procedures", [])
    assert any("dressing" in p.get("name", "").lower() for p in procedures)

    care_tasks = result.get("care_tasks", [])
    assert any("dressing" in t.get("description", "").lower() for t in care_tasks)
