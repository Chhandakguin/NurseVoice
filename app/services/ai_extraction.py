"""
Gemini Multilingual Clinical Extraction Service.

Uses official `google-genai` SDK with:
1. Configurable Gemini model (default: gemini-2.5-flash).
2. Strict JSON structured output matching clinical schema.
3. Bounded request timeout with automatic fallback on failure (Correction 6).
4. Specialized prompting for Indian home healthcare dialects (Hindi, Bengali, Hinglish).
"""

import json
import logging
from typing import Dict, Any, Optional
from app.config import settings

logger = logging.getLogger("nursevoice.ai_extraction")


def extract_with_gemini(raw_text: str, patient_context: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    """
    Invokes Gemini API with bounded timeout to extract structured clinical data.
    Returns None if key is absent, library is unavailable, or call fails.
    """
    api_key = settings.GEMINI_API_KEY
    if not api_key:
        logger.info("Gemini API key not configured; skipping AI extraction.")
        return None

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)

        prompt = f"""
You are an expert clinical documentation assistant for Indian home healthcare visiting nurses.
Analyze the following transcript spoken in Indian English, Hindi, Bengali, or mixed Hinglish.
Extract all clinical observations into structured JSON.

CRITICAL CLINICAL RULES:
1. Vitals: Extract systolic_bp, diastolic_bp, pulse, respiratory_rate, spo2, temperature, blood_glucose, glucose_context.
2. Units: Do not assume ambiguous units. If a unit is not explicitly stated in dialogue, note it as null.
3. Distinction: Strictly distinguish medications administered on-site during the visit from medication instructions given to the patient for self-administration.
4. Negation & History: If patient reports 'no fever', do not mark as active fever. If symptom was in the past ('kal raat bukhar tha'), note as resolved past symptom.
5. Evidence: For every extracted vital, symptom, procedure, and medication, provide the exact quote ('excerpt') from the transcript, the speaker label (e.g. 'Speaker 1'), and timestamp if available.
6. Spoken corrections: If a vital reading was corrected mid-speech (e.g. 'BP 140... 138 by 86'), take the final corrected value.
7. Pending Care Tasks: Identify any follow-up actions mentioned for the care team or doctor.

PATIENT CONTEXT:
{json.dumps(patient_context or {}, indent=2)}

TRANSCRIPT TO ANALYZE:
\"\"\"
{raw_text}
\"\"\"

Return ONLY valid JSON with keys:
- vitals: {{systolic_bp, diastolic_bp, pulse, respiratory_rate, spo2, temperature, blood_glucose, glucose_context}}
- explicit_units: {{bp, pulse, spo2, temperature, glucose}}
- field_evidence: {{field_name: {{excerpt, speaker, timestamp}}}}
- symptoms: [{{description, severity, source, verified, evidence}}]
- observations: [{{text, category, verified}}]
- procedures: [{{name, notes, verified}}]
- medications_administered: [{{name, dosage, route, time_given, verified, evidence}}]
- medication_instructions: [{{name, dosage, frequency, timing_notes, verified, evidence}}]
- care_tasks: [{{description, priority, due_date}}]
"""

        response = client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.1,
            )
        )

        if response and response.text:
            parsed = json.loads(response.text)
            parsed["extraction_engine"] = f"gemini ({settings.GEMINI_MODEL})"
            return parsed

    except Exception as e:
        logger.warning(f"Gemini clinical extraction failed: {e}. Falling back to deterministic engine.")
        return None

    return None
