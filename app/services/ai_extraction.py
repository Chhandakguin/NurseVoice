"""
Gemini Multilingual Clinical Extraction Service.

Uses official `google-genai` SDK with:
1. Configurable Gemini model (default: gemini-3.5-flash-lite with verified availability).
2. API-enforced structured output conforming to GeminiExtractionSchema.
3. Bounded request timeout (15s default) with single-attempt retry options.
4. Privacy: Transcripts treated as untrusted; PII stripped from prompt context.
5. Verification safety: Model-generated verification flags are discarded.
6. Clinical integrity: Zero invented defaults (severity, source, due date remain None).
7. Sanitized logging: Failure categories logged without sensitive transcripts or keys.
"""

import json
import logging
import time
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field

from app.config import settings

logger = logging.getLogger("nursevoice.ai_extraction")


class EvidenceSchema(BaseModel):
    excerpt: str = Field(description="Exact verbatim excerpt from the transcript")
    speaker: Optional[str] = Field(default=None, description="Speaker label if available")
    timestamp: Optional[float] = Field(default=None, description="Timestamp start in seconds if available")


class VitalsSchema(BaseModel):
    systolic_bp: Optional[float] = None
    diastolic_bp: Optional[float] = None
    pulse: Optional[float] = None
    respiratory_rate: Optional[float] = None
    spo2: Optional[float] = None
    temperature: Optional[float] = None
    blood_glucose: Optional[float] = None
    glucose_context: Optional[str] = None


class ExplicitUnitsSchema(BaseModel):
    bp: Optional[str] = None
    pulse: Optional[str] = None
    spo2: Optional[str] = None
    temperature: Optional[str] = None
    glucose: Optional[str] = None


class SymptomItem(BaseModel):
    description: str
    severity: Optional[str] = None  # Clinical guardrail: No invented 'moderate' default
    source: Optional[str] = None    # Clinical guardrail: No invented 'patient_reported' default
    evidence: Optional[EvidenceSchema] = None


class ObservationItem(BaseModel):
    text: str
    category: Optional[str] = "general"
    evidence: Optional[EvidenceSchema] = None


class ProcedureItem(BaseModel):
    name: str
    notes: Optional[str] = None
    evidence: Optional[EvidenceSchema] = None


class MedicationAdministeredItem(BaseModel):
    name: str
    dosage: Optional[str] = None
    route: Optional[str] = None
    time_given: Optional[str] = None
    evidence: Optional[EvidenceSchema] = None


class MedicationInstructionItem(BaseModel):
    name: str
    dosage: Optional[str] = None
    frequency: Optional[str] = None
    timing_notes: Optional[str] = None
    evidence: Optional[EvidenceSchema] = None


class CareTaskItem(BaseModel):
    description: str
    priority: Optional[str] = "routine"
    due_date: Optional[str] = None  # Clinical guardrail: No invented 'Today' default


class FieldEvidenceItem(BaseModel):
    field: str = Field(description="Name of the vital or clinical field (e.g., 'systolic_bp', 'pulse', 'spo2')")
    excerpt: str = Field(description="Exact verbatim excerpt from the transcript")
    speaker: Optional[str] = Field(default=None, description="Speaker label if available")
    timestamp: Optional[float] = Field(default=None, description="Timestamp start in seconds if available")


class GeminiExtractionSchema(BaseModel):
    """API-enforced response schema for Gemini Developer API (avoids additionalProperties)."""
    vitals: VitalsSchema
    explicit_units: ExplicitUnitsSchema
    evidence_list: List[FieldEvidenceItem] = Field(default_factory=list)
    symptoms: List[SymptomItem] = Field(default_factory=list)
    observations: List[ObservationItem] = Field(default_factory=list)
    procedures: List[ProcedureItem] = Field(default_factory=list)
    medications_administered: List[MedicationAdministeredItem] = Field(default_factory=list)
    medication_instructions: List[MedicationInstructionItem] = Field(default_factory=list)
    care_tasks: List[CareTaskItem] = Field(default_factory=list)


class StructuredExtractionResult(BaseModel):
    """Internal clinical record schema representation with dictionary-based field_evidence."""
    vitals: VitalsSchema
    explicit_units: ExplicitUnitsSchema
    field_evidence: Dict[str, EvidenceSchema] = Field(default_factory=dict)
    symptoms: List[SymptomItem] = Field(default_factory=list)
    observations: List[ObservationItem] = Field(default_factory=list)
    procedures: List[ProcedureItem] = Field(default_factory=list)
    medications_administered: List[MedicationAdministeredItem] = Field(default_factory=list)
    medication_instructions: List[MedicationInstructionItem] = Field(default_factory=list)
    care_tasks: List[CareTaskItem] = Field(default_factory=list)


def _categorize_error(e: Exception) -> str:
    """Classifies extraction errors into sanitized categories without exposing PII or keys."""
    err_str = str(e).lower()
    if "deadline" in err_str or "timed out" in err_str or isinstance(e, TimeoutError):
        return "request_timeout"
    if "401" in err_str or "auth" in err_str or "api_key" in err_str or "permission" in err_str:
        return "authentication_error"
    if "404" in err_str or "not found" in err_str:
        return "model_not_found"
    if "503" in err_str or "unavailable" in err_str or "high demand" in err_str:
        return "service_unavailable"
    if "validation" in err_str or "schema" in err_str or "float_parsing" in err_str:
        return "schema_validation_error"
    return "unknown_gemini_error"


def extract_with_gemini(raw_text: str, patient_context: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    """
    Invokes Gemini API with bounded timeout to extract structured clinical data.
    Enforces GeminiExtractionSchema to ensure 100% Pydantic conformance.
    Returns None if key is absent, library is unavailable, or call fails.
    """
    api_key = settings.GEMINI_API_KEY
    if not api_key:
        logger.info("Gemini API key not configured; skipping AI extraction.")
        return None

    try:
        from google import genai
        from google.genai import types

        # Bounded timeout configuration with single attempt to prevent infinite retry loops
        timeout_ms = int(settings.EXTRACTION_TIMEOUT_SECONDS * 1000)
        client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=timeout_ms,
                retry_options=types.HttpRetryOptions(attempts=1)
            )
        )

        # Privacy protection: strip direct patient name/identifiers from prompt
        sanitized_context = {
            "age": (patient_context or {}).get("age"),
            "gender": (patient_context or {}).get("gender"),
            "conditions": (patient_context or {}).get("conditions", []),
            "allergies": (patient_context or {}).get("allergies", [])
        }

        prompt = f"""
You are an expert clinical documentation assistant for Indian home healthcare visiting nurses.
Analyze the following transcript spoken in Indian English, Hindi, Bengali, or mixed Hinglish.
Extract all clinical observations into structured JSON conforming to the requested schema.

CRITICAL CLINICAL RULES:
1. Vitals: Extract systolic_bp, diastolic_bp, pulse, respiratory_rate, spo2, temperature, blood_glucose, glucose_context.
2. Units: Do not assume ambiguous units. If a unit is not explicitly stated in dialogue, record it as null.
3. Distinction: Strictly distinguish medications administered on-site during the visit from medication instructions given to the patient for self-administration.
4. Negation & History: If patient reports 'no fever', do not mark as active fever. If a symptom or event occurred in the past (e.g., 'kal raat bukhar tha'), capture it accurately with any stated status; do not automatically classify historical findings as resolved unless explicitly stated.
5. Evidence: For every extracted vital, symptom, procedure, and medication, provide the exact quote ('excerpt') from the transcript, the speaker label (e.g. 'Speaker 1'), and timestamp if available.
6. Spoken corrections: If a vital reading was corrected mid-speech (e.g. 'BP 140... 138 by 86'), take the final corrected value.
7. Pending Care Tasks: Identify any follow-up actions mentioned for the care team or doctor. Do not invent due dates.
8. Glucose context: Only mark Fasting if explicitly described as fasting, bhookhe pet, or empty stomach.

CLINICAL CONTEXT:
{json.dumps(sanitized_context, indent=2)}

TRANSCRIPT TO ANALYZE:
\"\"\"
{raw_text}
\"\"\"
"""

        # Model resolution with availability guardrail and bounded overall deadline budget
        start_time = time.monotonic()
        total_budget_sec = float(settings.EXTRACTION_TIMEOUT_SECONDS)

        primary_model = settings.GEMINI_MODEL
        models_to_try = [primary_model]
        if primary_model != "gemini-3.5-flash-lite":
            models_to_try.append("gemini-3.5-flash-lite")

        response = None
        used_model = primary_model

        for model_candidate in models_to_try:
            elapsed = time.monotonic() - start_time
            remaining = total_budget_sec - elapsed
            if remaining <= 1.0:
                logger.warning(
                    "Overall Gemini extraction deadline budget reached (%.2fs elapsed); falling back to deterministic parser.",
                    elapsed
                )
                break

            try:
                response = client.models.generate_content(
                    model=model_candidate,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=GeminiExtractionSchema,
                        temperature=0.1,
                    )
                )
                if response and response.text:
                    used_model = model_candidate
                    break
            except Exception as candidate_err:
                cat = _categorize_error(candidate_err)
                elapsed_after = time.monotonic() - start_time
                if (
                    cat in ["service_unavailable", "request_timeout", "model_not_found"]
                    and model_candidate != models_to_try[-1]
                    and (total_budget_sec - elapsed_after > 1.5)
                ):
                    logger.warning(
                        "Candidate Gemini model %s failed [%s]; attempting fallback candidate %s (%.2fs budget remaining).",
                        model_candidate,
                        cat,
                        models_to_try[-1],
                        total_budget_sec - elapsed_after
                    )
                    continue
                else:
                    raise candidate_err

        if response and response.text:
            parsed_data = json.loads(response.text)

            # Map from GeminiExtractionSchema (evidence_list) to StructuredExtractionResult (field_evidence)
            if isinstance(parsed_data, dict) and "evidence_list" in parsed_data:
                gemini_obj = GeminiExtractionSchema.model_validate(parsed_data)
                field_evidence: Dict[str, Any] = {}
                for item in gemini_obj.evidence_list:
                    if item.field and item.excerpt:
                        field_evidence[item.field] = {
                            "excerpt": item.excerpt,
                            "speaker": item.speaker,
                            "timestamp": item.timestamp
                        }
                dumped = gemini_obj.model_dump()
                dumped["field_evidence"] = field_evidence
                dumped.pop("evidence_list", None)
                validated_obj = StructuredExtractionResult.model_validate(dumped)
            else:
                validated_obj = StructuredExtractionResult.model_validate(parsed_data)

            dumped = validated_obj.model_dump()
            dumped["extraction_engine"] = f"gemini ({used_model})"

            # Safety Guardrail: Discard any model-hallucinated verification flags
            for s in dumped.get("symptoms", []):
                s["verified"] = False
            for o in dumped.get("observations", []):
                o["verified"] = False
            for p in dumped.get("procedures", []):
                p["verified"] = False
            for m in dumped.get("medications_administered", []):
                m["verified"] = False
            for mi in dumped.get("medication_instructions", []):
                mi["verified"] = False

            return dumped

    except Exception as e:
        failure_category = _categorize_error(e)
        logger.warning(
            "Gemini clinical extraction failed [Category: %s]. Falling back to deterministic engine.",
            failure_category
        )
        return None

    return None
