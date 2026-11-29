"""
Conversational Clinical Correction & Intent Parser.

Supports:
1. Multilingual voice/text corrections across English, Hindi, Hinglish, Bengali, and Bengali-English.
2. Field-level mutations (vitals, symptoms, observations, procedures, medications).
3. Previews proposed changes before application (Correction B5).
4. Rejects ambiguous or unsupported commands without mutating the record.
5. Operates 100% offline via regex/rules, with optional Gemini assistance when configured.
"""

import re
import logging
from typing import Dict, Any, Optional, List, Tuple
from pydantic import BaseModel, Field

logger = logging.getLogger("nursevoice.correction_parser")


class CorrectionPreviewResult(BaseModel):
    is_valid: bool
    command_raw: str
    target_field: Optional[str] = None
    target_category: str = "vital"  # vital, symptom, observation, procedure, medication
    current_value: Optional[Any] = None
    proposed_value: Optional[Any] = None
    proposed_unit: Optional[str] = None
    action: str = "update"  # update, add, remove, acknowledge_extreme
    explanation: str
    confidence: float = 1.0


def parse_conversational_correction(
    command_text: str,
    current_record_dict: Dict[str, Any]
) -> CorrectionPreviewResult:
    """
    Parses conversational voice/text command and generates a structured preview diff.
    Rejects unsupported or ambiguous commands without modifying the record.
    """
    cmd = (command_text or "").strip()
    if not cmd:
        return CorrectionPreviewResult(
            is_valid=False,
            command_raw=cmd,
            explanation="Empty correction command received. Please speak or type a valid clinical correction."
        )

    lower_cmd = cmd.lower()
    vitals = current_record_dict.get("vitals") or current_record_dict

    # --------------------------------------------------------------------------
    # 1. Pulse / Heart Rate (English, Hindi, Bengali)
    # Examples:
    # "Change pulse to 78"
    # "Pulse 78 kardo"
    # "Pulse rate 76 korun"
    # "Heart rate 80 bpm likhun"
    # --------------------------------------------------------------------------
    pulse_m = re.search(r'\b(?:pulse|heart rate|hr)\b.*?(?:to|hobe|koro|karo|korun|likhun|set|change|hai)?\s*(\d{2,3})(?:\s*(?:bpm|beats per minute))?', lower_cmd)
    if pulse_m:
        val = int(pulse_m.group(1))
        curr = vitals.get("pulse")
        return CorrectionPreviewResult(
            is_valid=True,
            command_raw=cmd,
            target_field="pulse",
            target_category="vital",
            current_value=curr,
            proposed_value=val,
            proposed_unit="bpm",
            action="update",
            explanation=f"Update pulse / heart rate from {curr or 'unrecorded'} to {val} bpm."
        )

    # --------------------------------------------------------------------------
    # 2. Blood Pressure (English, Hindi, Bengali)
    # Examples:
    # "Change BP to 130 by 84"
    # "Blood pressure 120/80 likho"
    # "BP 138 over 86 korun"
    # --------------------------------------------------------------------------
    bp_m = re.search(r'\b(?:bp|blood pressure|pressure)\b.*?(?:to|hobe|koro|karo|korun|likhun|set|change|hai)?\s*(\d{2,3})\s*(?:by|\/|-|over)\s*(\d{2,3})(?:\s*mmhg)?', lower_cmd)
    if bp_m:
        sys_val = int(bp_m.group(1))
        dia_val = int(bp_m.group(2))
        curr_sys = vitals.get("systolic_bp")
        curr_dia = vitals.get("diastolic_bp")
        curr_str = f"{curr_sys}/{curr_dia}" if curr_sys else "unrecorded"
        return CorrectionPreviewResult(
            is_valid=True,
            command_raw=cmd,
            target_field="blood_pressure",
            target_category="vital",
            current_value=curr_str,
            proposed_value={"systolic_bp": sys_val, "diastolic_bp": dia_val},
            proposed_unit="mmHg",
            action="update",
            explanation=f"Update blood pressure from {curr_str} to {sys_val}/{dia_val} mmHg."
        )

    # --------------------------------------------------------------------------
    # 3. Oxygen Saturation / SpO2
    # Examples:
    # "Change SpO2 to 98"
    # "Oxygen 96 percent koro"
    # "SpO2 97 percent korun"
    # --------------------------------------------------------------------------
    spo2_m = re.search(r'\b(?:spo2|oxygen saturation|saturation|o2)\b.*?(?:to|hobe|koro|karo|korun|likhun|set|change|hai)?\s*(\d{2,3}(?:\.\d+)?)(?:\s*%)?', lower_cmd)
    if spo2_m:
        val = float(spo2_m.group(1))
        curr = vitals.get("spo2")
        return CorrectionPreviewResult(
            is_valid=True,
            command_raw=cmd,
            target_field="spo2",
            target_category="vital",
            current_value=curr,
            proposed_value=val,
            proposed_unit="%",
            action="update",
            explanation=f"Update oxygen saturation (SpO2) from {curr or 'unrecorded'} to {val}%."
        )

    # --------------------------------------------------------------------------
    # 4. Body Temperature
    # Examples:
    # "Change temperature to 98.6"
    # "Temp 99.2 F likhun"
    # "Bukhar 100 degree kardo"
    # --------------------------------------------------------------------------
    temp_m = re.search(r'\b(?:temperature|temp|bukhar|jor)\b.*?(?:to|hobe|koro|karo|korun|likhun|set|change|hai)?\s*(\d{2,3}(?:\.\d+)?)(?:\s*(f|c|°f|°c|degree))?', lower_cmd)
    if temp_m:
        val = float(temp_m.group(1))
        unit_str = temp_m.group(2)
        unit = "°C" if unit_str and "c" in unit_str.lower() else "°F"
        curr = vitals.get("temperature")
        return CorrectionPreviewResult(
            is_valid=True,
            command_raw=cmd,
            target_field="temperature",
            target_category="vital",
            current_value=curr,
            proposed_value=val,
            proposed_unit=unit,
            action="update",
            explanation=f"Update body temperature from {curr or 'unrecorded'} to {val} {unit}."
        )

    # --------------------------------------------------------------------------
    # 5. Blood Glucose & Timing Context
    # Examples:
    # "Update sugar to 140 fasting"
    # "Change blood glucose to 160 post meal"
    # "Sugar 120 fasting koro"
    # --------------------------------------------------------------------------
    sugar_m = re.search(r'\b(?:sugar|glucose|blood sugar)\b.*?(?:to|hobe|koro|karo|korun|likhun|set|change|hai)?\s*(\d{2,3}(?:\.\d+)?)(?:\s*(mg\/dl|mmol\/l))?(?:\s*(fasting|pp|postprandial|random|khana khane ke baad|bhookhe pet))?', lower_cmd)
    if sugar_m:
        val = float(sugar_m.group(1))
        unit = sugar_m.group(2) or "mg/dL"
        ctx_str = sugar_m.group(3)
        context = "Fasting" if ctx_str and ("fast" in ctx_str or "bhookhe" in ctx_str) else ("Postprandial" if ctx_str and ("pp" in ctx_str or "post" in ctx_str or "baad" in ctx_str) else None)
        curr = vitals.get("blood_glucose")
        return CorrectionPreviewResult(
            is_valid=True,
            command_raw=cmd,
            target_field="blood_glucose",
            target_category="vital",
            current_value=curr,
            proposed_value={"blood_glucose": val, "glucose_context": context},
            proposed_unit=unit,
            action="update",
            explanation=f"Update blood glucose from {curr or 'unrecorded'} to {val} {unit}" + (f" ({context})" if context else " (timing unspecified)") + "."
        )

    # --------------------------------------------------------------------------
    # 6. Respiratory Rate
    # Examples:
    # "Respiratory rate 18 kardo"
    # "Breathing rate change to 20"
    # --------------------------------------------------------------------------
    rr_m = re.search(r'\b(?:respiratory rate|breathing rate|rr|shwash)\b.*?(?:to|hobe|koro|karo|korun|likhun|set|change|hai)?\s*(\d{1,2})', lower_cmd)
    if rr_m:
        val = int(rr_m.group(1))
        curr = vitals.get("respiratory_rate")
        return CorrectionPreviewResult(
            is_valid=True,
            command_raw=cmd,
            target_field="respiratory_rate",
            target_category="vital",
            current_value=curr,
            proposed_value=val,
            proposed_unit="breaths/min",
            action="update",
            explanation=f"Update respiratory rate from {curr or 'unrecorded'} to {val} breaths/min."
        )

    # --------------------------------------------------------------------------
    # 7. Add Medication Instruction / Administered
    # Examples:
    # "Add 10 units Lantus bedtime"
    # "Add medication Paracetamol 650mg SOS"
    # --------------------------------------------------------------------------
    add_med_m = re.search(r'\b(?:add|insert|likho|duto|notun)\b.*?\b(?:medication|medicine|tab|tablet|capsule|injection)?\s*(\d+(?:\.\d+)?\s*(?:units?|mg|ml|tablets?))?\s*([A-Za-z]{3,20})\s*(bedtime|night|raat|daily|sos|once daily)?', lower_cmd)
    if add_med_m:
        dose = add_med_m.group(1) or "Dose as directed"
        drug = add_med_m.group(2).strip().title()
        timing = "Once daily"
        if add_med_m.group(3):
            t_str = add_med_m.group(3).lower()
            if "night" in t_str or "bedtime" in t_str or "raat" in t_str:
                timing = "Once daily at bedtime"
            elif "sos" in t_str:
                timing = "As needed (SOS)"

        return CorrectionPreviewResult(
            is_valid=True,
            command_raw=cmd,
            target_field="medication_instructions",
            target_category="medication",
            current_value=None,
            proposed_value={
                "name": drug,
                "dosage": dose,
                "frequency": timing,
                "timing_notes": "Added via nurse correction."
            },
            action="add",
            explanation=f"Add medication instruction: {drug} ({dose}, {timing})."
        )

    # --------------------------------------------------------------------------
    # 8. Remove or Dismiss Symptom
    # Examples:
    # "Remove symptom dizziness"
    # "Dizziness symptom hatao"
    # --------------------------------------------------------------------------
    rem_sym_m = re.search(r'\b(?:remove|delete|hatao|bad|cancel)\b.*?\b(?:symptom)?\s*([a-zA-Z\s]{3,25})\b', lower_cmd)
    if rem_sym_m:
        sym_name = rem_sym_m.group(1).strip()
        return CorrectionPreviewResult(
            is_valid=True,
            command_raw=cmd,
            target_field="symptoms",
            target_category="symptom",
            current_value=sym_name,
            proposed_value=None,
            action="remove",
            explanation=f"Remove symptom matching '{sym_name}' from documentation."
        )

    # --------------------------------------------------------------------------
    # 9. Acknowledge Genuinely Extreme Reading (Correction B10)
    # Examples:
    # "Acknowledge extreme BP"
    # "Confirm extreme blood pressure reading 270/150"
    # --------------------------------------------------------------------------
    if re.search(r'\b(?:acknowledge|accept|confirm|retain)\b.*?\b(?:extreme|high|reading|flag)\b', lower_cmd):
        return CorrectionPreviewResult(
            is_valid=True,
            command_raw=cmd,
            target_field="flagged_ambiguities",
            target_category="acknowledgement",
            current_value="Unacknowledged extreme reading flag",
            proposed_value="Clinician verified genuine extreme reading",
            action="acknowledge_extreme",
            explanation="Explicit clinician acknowledgement of genuine extreme physiological reading."
        )

    # --------------------------------------------------------------------------
    # 10. Unsupported / Ambiguous Command
    # --------------------------------------------------------------------------
    return CorrectionPreviewResult(
        is_valid=False,
        command_raw=cmd,
        explanation=f"Command '{cmd}' is ambiguous or unsupported. Please specify the vital or medication name and the new value (e.g. 'Change pulse to 78' or 'Update BP to 130 by 84')."
    )
