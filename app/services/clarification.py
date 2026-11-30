"""Reconcile an explicit nursing clarification with measurement and review state."""
import math
import re

from app.services.clinical_rules import evaluate_unit_ambiguities, evaluate_vitals_thresholds

# Input sanity bounds are deliberately wider than the clinical review thresholds.
# Extreme documented readings within these limits still trigger human review.
LIMITS = {
    "pulse": (0, 400), "respiratory_rate": (0, 200), "spo2": (0, 100),
    "temperature": (10, 140), "blood_glucose": (0, 3000),
    "systolic_bp": (0, 400), "diastolic_bp": (0, 300),
}
INTEGER_FIELDS = {"pulse", "respiratory_rate", "systolic_bp", "diastolic_bp"}
BP = {"systolic_bp", "diastolic_bp", "blood_pressure"}
METADATA = {
    "temperature_unit": ("temperature", {"f": "°F", "°f": "°F", "fahrenheit": "°F",
                                        "c": "°C", "°c": "°C", "celsius": "°C"}),
    "glucose_unit": ("glucose", {"mg/dl": "mg/dL", "mmol/l": "mmol/L"}),
    "glucose_context": (None, {"random": "Random", "fasting": "Fasting",
                               "postprandial": "Postprandial", "pp": "Postprandial"}),
}


def _number(field, value):
    number = float(value)
    minimum, maximum = LIMITS[field]
    if not math.isfinite(number) or not minimum <= number <= maximum:
        raise ValueError(f"Value outside allowed input range for {field}.")
    if field in INTEGER_FIELDS:
        if not number.is_integer():
            raise ValueError(f"{field} requires a whole number.")
        return int(number)
    return number


def reconcile_measured_state(record, field, unmeasured=False):
    if field not in LIMITS and field not in METADATA and field != "blood_pressure":
        return
    related = {field}
    answered = {field}
    unmeasured_fields = dict(record.not_measured_fields or {})
    if field in BP:
        related.add("blood_pressure")
        if field == "blood_pressure":
            related |= BP
            answered |= BP
        elif record.systolic_bp is not None and record.diastolic_bp is not None:
            answered.add("blood_pressure")
        unmeasured_fields.pop("blood_pressure", None)
    for key in answered:
        unmeasured_fields.pop(key, None)
    if unmeasured:
        unmeasured_fields[field] = True
    record.not_measured_fields = unmeasured_fields

    if field in {"temperature", "temperature_unit"}:
        related |= {"temperature", "temperature_unit"}
    if field in {"blood_glucose", "glucose_unit"}:
        related |= {"blood_glucose", "glucose_unit", "glucose_context"}
    if unmeasured:
        answered |= related - BP
    record.missing_fields = [m for m in record.missing_fields or []
                             if m.split(" (", 1)[0] not in answered]
    values = {key: getattr(record, key) for key in LIMITS}
    values["glucose_context"] = record.glucose_context
    units = record.measurement_units or {}
    flags = evaluate_vitals_thresholds(values, units) + evaluate_unit_ambiguities(values, units)
    # Changing a unit cannot resolve a conflicting reading, and a numeric answer
    # cannot resolve an existing uncertainty about a unit or timing.
    retained = []
    for flag in record.flagged_ambiguities or []:
        key = flag.get("field")
        if key not in related:
            retained.append(flag)
        elif not unmeasured and key != field:
            if key in METADATA or (key in LIMITS and "conflict" in str(flag.get("reason")).lower()):
                retained.append(flag)
    keys = {f.get("field") for f in retained}
    record.flagged_ambiguities = retained + [f for f in flags if f["field"] in related and f["field"] not in keys]


def apply_clarification(record, payload):
    field = payload.field
    if field not in LIMITS and field not in METADATA and field != "blood_pressure":
        raise ValueError(f"Unsupported clarification field '{field}'.")
    value = (payload.value or "").strip()
    if payload.not_measured:
        if field in METADATA or value:
            raise ValueError("Only a measurement without a supplied value can be marked not measured.")
        if not (payload.clinical_rationale or "").strip():
            raise ValueError("A clinical rationale is required for an unmeasured vital.")
        columns = ("systolic_bp", "diastolic_bp") if field == "blood_pressure" else (field,)
        for column in columns:
            setattr(record, column, None)
        if field == "blood_glucose":
            record.glucose_context = None
    elif field in METADATA:
        key, choices = METADATA[field]
        answer = choices.get(value.lower())
        if answer is None:
            raise ValueError(f"Invalid clarification for {field}.")
        if key:
            record.measurement_units = {**(record.measurement_units or {}), key: answer}
        else:
            record.glucose_context = answer
    elif field == "blood_pressure":
        pair = re.fullmatch(r"(\d{1,3})\s*(?:/|by|over|-)\s*(\d{1,3})", value, re.I)
        if not pair:
            raise ValueError("Blood pressure requires a systolic/diastolic pair.")
        systolic, diastolic = _number("systolic_bp", pair[1]), _number("diastolic_bp", pair[2])
        record.systolic_bp, record.diastolic_bp = systolic, diastolic
    else:
        setattr(record, field, _number(field, value))
    reconcile_measured_state(record, field, payload.not_measured)
