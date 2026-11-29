"""
Clinical Safety Rules, Biological Boundaries & Review Thresholds.

Implements:
1. Configurable clinical review thresholds.
2. Flagging extreme or implausible readings for human nurse review (Correction 1).
   CRITICAL GUARDRAIL: Never classifies readings within boundaries as "clinically safe" or "normal".
3. Explicit unit verification: flags ambiguous or omitted units without silent assumptions (Correction 2).
4. Missing field detection for standard geriatric home healthcare documentation.
"""

from typing import Dict, List, Optional, Any
from dataclasses import dataclass


@dataclass
class ThresholdRange:
    min_val: float
    max_val: float
    unit: str
    field_label: str


# Configurable Biological Review Boundaries
# Values outside these bounds represent potential measurement anomalies, transcription errors,
# or severe physiological instability that must be explicitly reviewed by the clinician.
BIOLOGICAL_BOUNDARIES: Dict[str, ThresholdRange] = {
    "systolic_bp": ThresholdRange(60.0, 240.0, "mmHg", "Systolic Blood Pressure"),
    "diastolic_bp": ThresholdRange(40.0, 140.0, "mmHg", "Diastolic Blood Pressure"),
    "pulse": ThresholdRange(40.0, 180.0, "bpm", "Pulse / Heart Rate"),
    "spo2": ThresholdRange(60.0, 100.0, "%", "Oxygen Saturation (SpO2)"),
    "temperature": ThresholdRange(93.0, 106.0, "°F", "Body Temperature"),
    "blood_glucose": ThresholdRange(40.0, 600.0, "mg/dL", "Blood Glucose"),
    "respiratory_rate": ThresholdRange(8.0, 50.0, "breaths/min", "Respiratory Rate"),
}


def evaluate_vitals_thresholds(vitals: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Evaluates vitals against biological boundaries.
    Preserves extreme readings exactly as stated while appending structured amber review flags.
    Does NOT declare in-boundary readings as "safe".
    """
    flags: List[Dict[str, Any]] = []

    # 1. Check each numeric vital against biological limits
    for field, bound in BIOLOGICAL_BOUNDARIES.items():
        val = vitals.get(field)
        if val is not None:
            try:
                num_val = float(val)
                if num_val < bound.min_val or num_val > bound.max_val:
                    flags.append({
                        "field": field,
                        "reason": f"Reading {num_val} {bound.unit} is outside biological plausibility threshold ({bound.min_val}-{bound.max_val} {bound.unit}). Requires human clinical verification.",
                        "raw_value": val
                    })
            except (ValueError, TypeError):
                flags.append({
                    "field": field,
                    "reason": f"Non-numeric value detected for {bound.field_label}.",
                    "raw_value": val
                })

    # 2. Relational checks: Systolic must be greater than Diastolic
    sys_bp = vitals.get("systolic_bp")
    dia_bp = vitals.get("diastolic_bp")
    if sys_bp is not None and dia_bp is not None:
        try:
            if float(sys_bp) <= float(dia_bp):
                flags.append({
                    "field": "blood_pressure",
                    "reason": f"Systolic BP ({sys_bp}) is less than or equal to Diastolic BP ({dia_bp}). Probable transposed entry or measurement artifact.",
                    "raw_value": f"{sys_bp}/{dia_bp}"
                })
        except (ValueError, TypeError):
            pass

    return flags


def evaluate_unit_ambiguities(vitals: Dict[str, Any], explicit_units: Dict[str, Optional[str]]) -> List[Dict[str, Any]]:
    """
    Flags ambiguous or missing measurement units (Correction 2).
    Never silently assumes or infers an ambiguous unit.
    """
    flags: List[Dict[str, Any]] = []

    # Temperature unit check: If temperature is provided without unit or < 45, unit must be confirmed
    temp = vitals.get("temperature")
    if temp is not None:
        unit = explicit_units.get("temperature")
        if not unit:
            flags.append({
                "field": "temperature_unit",
                "reason": "Temperature value recorded without explicit scale (°F vs °C). Nurse verification required.",
                "raw_value": temp
            })
        elif unit.upper() in ["C", "°C"] and float(temp) > 45:
            flags.append({
                "field": "temperature_unit",
                "reason": f"Value {temp}°C is incompatible with Celsius scale. Probable Fahrenheit value.",
                "raw_value": f"{temp} {unit}"
            })

    # Blood glucose timing context check
    glucose = vitals.get("blood_glucose")
    if glucose is not None:
        context = vitals.get("glucose_context")
        if not context or context.lower() in ["unspecified", "unknown", "none", ""]:
            flags.append({
                "field": "glucose_context",
                "reason": "Blood glucose reading recorded without timing context (Fasting, Postprandial, or Random). Clinical interpretation requires context.",
                "raw_value": glucose
            })

    return flags


def detect_missing_standard_fields(vitals: Dict[str, Any], patient_conditions: Optional[List[str]] = None) -> List[str]:
    """
    Identifies standard vital signs that were not mentioned or recorded during the visit.
    """
    missing: List[str] = []
    
    # Core home health vitals checklist
    if vitals.get("systolic_bp") is None or vitals.get("diastolic_bp") is None:
        missing.append("blood_pressure")
    if vitals.get("pulse") is None:
        missing.append("pulse")
    if vitals.get("spo2") is None:
        missing.append("spo2")
    if vitals.get("temperature") is None:
        missing.append("temperature")

    # Condition-specific requirements (e.g. Diabetics need blood glucose)
    if patient_conditions:
        cond_str = " ".join(patient_conditions).lower()
        if "diabet" in cond_str and vitals.get("blood_glucose") is None:
            missing.append("blood_glucose (Diabetic Care)")

    return missing
