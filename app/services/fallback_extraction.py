"""
Deterministic Clinical Extraction Engine (Regex & Rule-Based Fallback).

Implements:
1. Multilingual pattern extraction across Hindi, Bengali, Hinglish, and Indian English.
2. Exact evidence substring validation against original transcript (Correction 4).
3. Preservation of verbatim speaker labels and timestamps (Correction 4).
4. Negation handling: differentiates negative/absent findings (e.g. "no fever", "koi drainage nahi") from active symptoms (Correction 3).
5. Spoken correction detection: resolves mid-conversation corrections (e.g. "140... 138 by 86") (Correction 3).
6. Decimal value parsing (e.g. 2.5mg, 98.4°F) (Correction 3).
7. Strict distinction between medications administered on-site vs medication instructions (Correction 5).
8. Respiratory rate and pending care task extraction (Correction 5).
"""

import re
from typing import Dict, List, Any, Optional, Tuple


def find_exact_evidence(raw_text: str, segments: List[Dict[str, Any]], target_pattern: str) -> Optional[Dict[str, Any]]:
    """
    Finds exact substring evidence in raw_text or speaker segments.
    Validates that the excerpt exists verbatim in the transcript.
    Preserves actual speaker labels and timestamps without inventing clinical roles.
    """
    match = re.search(target_pattern, raw_text, re.IGNORECASE)
    if not match:
        return None

    matched_span = match.span()
    # Extract surrounding sentence or clause (up to 80 chars)
    start_pos = max(0, raw_text.rfind(".", 0, matched_span[0]) + 1)
    end_pos = raw_text.find(".", matched_span[1])
    if end_pos == -1:
        end_pos = min(len(raw_text), matched_span[1] + 40)
    else:
        end_pos = end_pos + 1
    excerpt = raw_text[start_pos:end_pos].strip()

    # Look for matching speaker segment if available
    speaker_label = "Transcript"
    timestamp = None
    if segments:
        for seg in segments:
            seg_text = seg.get("text", "")
            if match.group(0).lower() in seg_text.lower():
                speaker_label = seg.get("speaker_raw", "Speaker")
                timestamp = seg.get("timestamp_start")
                break

    return {
        "excerpt": excerpt,
        "speaker": speaker_label,
        "timestamp": timestamp
    }


def parse_clinical_transcript_deterministic(raw_text: str, speaker_segments: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """
    Extracts structured clinical data from transcript using deterministic patterns.
    Operates 100% offline with zero external dependencies.
    """
    text = raw_text or ""
    segments = speaker_segments or []

    vitals: Dict[str, Any] = {
        "systolic_bp": None,
        "diastolic_bp": None,
        "pulse": None,
        "respiratory_rate": None,
        "spo2": None,
        "temperature": None,
        "blood_glucose": None,
        "glucose_context": None
    }
    explicit_units: Dict[str, Optional[str]] = {
        "bp": None,
        "pulse": None,
        "spo2": None,
        "temperature": None,
        "glucose": None
    }
    field_evidence: Dict[str, Any] = {}
    symptoms: List[Dict[str, Any]] = []
    observations: List[Dict[str, Any]] = []
    procedures: List[Dict[str, Any]] = []
    medications_administered: List[Dict[str, Any]] = []
    medication_instructions: List[Dict[str, Any]] = []
    care_tasks: List[Dict[str, Any]] = []

    # --------------------------------------------------------------------------
    # 1. Blood Pressure (Handles spoken corrections: e.g. "BP 145 by 95... wait, 138 by 86")
    # Preserves extreme readings (e.g. 270 by 150) without range filtering.
    # --------------------------------------------------------------------------
    # Match various formats: 138 by 86, 138/86, 138 over 86, 270 by 150
    bp_matches = list(re.finditer(
        r'(?:(?:bp|blood pressure|pressure)\s*(?:dekhte hain|hai|hocche|is|dekhi|dekhte chai|:|\.\.\.)?\s*)?(\d{2,3})\s*(?:by|\/|-|over)\s*(\d{2,3})(?:\s*(mmhg))?',
        text, re.IGNORECASE
    ))
    # Incomplete BP matches (e.g. "systolic BP is 150" or "BP 140")
    if bp_matches:
        # Take the last mentioned reading to honor spoken mid-stream corrections
        last_bp = bp_matches[-1]
        vitals["systolic_bp"] = int(last_bp.group(1))
        vitals["diastolic_bp"] = int(last_bp.group(2))
        explicit_units["bp"] = "mmHg" if last_bp.group(3) else None
        ev = find_exact_evidence(text, segments, re.escape(last_bp.group(0)))
        if ev:
            field_evidence["systolic_bp"] = ev
            field_evidence["diastolic_bp"] = ev
    else:
        # Check for isolated systolic or diastolic mention
        sys_only = re.search(r'\b(?:systolic|upper)\s*(?:bp|pressure)?\s*(?:is|hai|:)?\s*(\d{2,3})(?:\s*(mmhg))?', text, re.IGNORECASE)
        dia_only = re.search(r'\b(?:diastolic|lower)\s*(?:bp|pressure)?\s*(?:is|hai|:)?\s*(\d{2,3})(?:\s*(mmhg))?', text, re.IGNORECASE)
        if sys_only:
            vitals["systolic_bp"] = int(sys_only.group(1))
            explicit_units["bp"] = "mmHg" if sys_only.group(2) else None
            ev = find_exact_evidence(text, segments, re.escape(sys_only.group(0)))
            if ev:
                field_evidence["systolic_bp"] = ev
        if dia_only:
            vitals["diastolic_bp"] = int(dia_only.group(1))
            if not explicit_units.get("bp"):
                explicit_units["bp"] = "mmHg" if dia_only.group(2) else None
            ev = find_exact_evidence(text, segments, re.escape(dia_only.group(0)))
            if ev:
                field_evidence["diastolic_bp"] = ev

    # --------------------------------------------------------------------------
    # 2. Pulse / Heart Rate
    # --------------------------------------------------------------------------
    pulse_matches = list(re.finditer(
        r'(?:pulse|heart rate|hr|pulse rate)\s*(?:hai|hocche|is|dekhchi|recorded|:)?\s*(\d{2,3})(?:\s*(bpm|beats per minute))?',
        text, re.IGNORECASE
    ))
    if pulse_matches:
        last_pulse = pulse_matches[-1]
        vitals["pulse"] = int(last_pulse.group(1))
        explicit_units["pulse"] = "bpm" if last_pulse.group(2) else None
        ev = find_exact_evidence(text, segments, re.escape(last_pulse.group(0)))
        if ev:
            field_evidence["pulse"] = ev

    # --------------------------------------------------------------------------
    # 3. Oxygen Saturation (SpO2)
    # --------------------------------------------------------------------------
    spo2_matches = list(re.finditer(
        r'(?:spo2|oxygen saturation|oxygen|saturation|o2)\s*(?:hai|hocche|is|dekhte chai|recorded|:)?\s*(\d{2,3}(?:\.\d+)?)\s*(%|percent(?:age)?|pratishat|shatakara)?',
        text, re.IGNORECASE
    ))
    if spo2_matches:
        last_spo2 = spo2_matches[-1]
        vitals["spo2"] = float(last_spo2.group(1))
        explicit_units["spo2"] = "%" if last_spo2.group(2) else None
        ev = find_exact_evidence(text, segments, re.escape(last_spo2.group(0)))
        if ev:
            field_evidence["spo2"] = ev

    # --------------------------------------------------------------------------
    # 4. Temperature & Fever History (Handles negation & history)
    # Strictly avoids confusing pulse (e.g. "Pulse 98 bpm") with temperature.
    # --------------------------------------------------------------------------
    # Disqualify numbers immediately adjacent to "pulse", "hr", or "bpm"
    temp_matches = list(re.finditer(
        r'(?:(?:temperature|temp|bukhar|jor)\s*(?:check karte hain|dekhchi|hai|is|recorded|:)?\s*|(?<=\b))(\d{2,3}(?:\.\d+)?)(?:\s*(f|c|°f|°c|fahrenheit|celsius))?\b',
        text, re.IGNORECASE
    ))
    filtered_temps = []
    for tm in temp_matches:
        full_match = tm.group(0)
        val_str = tm.group(1)
        unit_str = tm.group(2)
        start_idx = tm.start()
        end_idx = tm.end()

        # Check preceding context (e.g. if "pulse" is within 15 chars before number without temperature keyword)
        pre_ctx = text[max(0, start_idx - 15):start_idx].lower()
        post_ctx = text[end_idx:min(len(text), end_idx + 10)].lower()
        if "pulse" in pre_ctx or "hr" in pre_ctx or "bpm" in post_ctx:
            continue

        try:
            val_f = float(val_str)
            # If explicit temperature unit, or has explicit temperature prefix keyword in match/pre_ctx
            has_temp_word = bool(re.search(r'\b(?:temperature|temp|bukhar|jor)\b', full_match + " " + pre_ctx, re.IGNORECASE))
            if unit_str or has_temp_word or (34.0 <= val_f <= 43.0) or (94.0 <= val_f <= 108.0):
                filtered_temps.append((tm, val_f, unit_str))
        except ValueError:
            pass

    if filtered_temps:
        last_tm, val_f, unit_str = filtered_temps[-1]
        vitals["temperature"] = val_f
        if unit_str:
            explicit_units["temperature"] = "°F" if "f" in unit_str.lower() else ("°C" if "c" in unit_str.lower() else None)
        else:
            explicit_units["temperature"] = None  # Preserve unknown unit as None!
        ev = find_exact_evidence(text, segments, re.escape(last_tm.group(0)))
        if ev:
            field_evidence["temperature"] = ev

    # Negation: "no fever right now" or "fever nahi hai"
    if re.search(r'\b(?:no fever|fever nahi|bukhar nahi|jor nei)\b', text, re.IGNORECASE):
        ev = find_exact_evidence(text, segments, r'\b(?:no fever|fever nahi|bukhar nahi|jor nei)\b')
        observations.append({
            "text": "Patient is currently afebrile (no fever)",
            "category": "general",
            "verified": False,
            "evidence": ev
        })
    # Historical symptom: "kal raat ko thoda bukhar jaisa lag raha tha"
    if re.search(r'\b(?:kal raat|yesterday|gata kaal)\b.*\b(?:bukhar|fever|jor)\b', text, re.IGNORECASE):
        ev = find_exact_evidence(text, segments, r'\b(?:kal raat|yesterday|gata kaal)\b.*\b(?:bukhar|fever|jor)\b')
        symptoms.append({
            "description": "Patient reports subjective feverishness previous night (resolved)",
            "severity": "mild",
            "source": "patient_reported",
            "verified": False,
            "evidence": ev
        })

    # --------------------------------------------------------------------------
    # 5. Blood Glucose & Timing Context
    # Strictly checks for explicit fasting keywords ("fasting", "bhookhe pet", "empty stomach").
    # Does NOT infer Fasting from "subah" / "morning" alone.
    # --------------------------------------------------------------------------
    glucose_match = re.search(
        r'(?:fasting sugar|pp sugar|random sugar|sugar|glucose|blood sugar)\s*(?:hai|aaya tha|is|check kiya)?\s*(\d{2,3}(?:\.\d+)?)(?:\s*(mg\/dl|mmol\/l))?',
        text, re.IGNORECASE
    )
    if glucose_match:
        vitals["blood_glucose"] = float(glucose_match.group(1))
        explicit_units["glucose"] = glucose_match.group(2) if glucose_match.group(2) else None
        
        # Determine context strictly from clinical terminology
        match_str = glucose_match.group(0).lower()
        if re.search(r'\b(?:fasting|bhookhe pet|empty stomach)\b', text, re.IGNORECASE):
            vitals["glucose_context"] = "Fasting"
        elif "pp" in match_str or "postprandial" in match_str or re.search(r'\b(?:khana khane ke baad|post meal)\b', text, re.IGNORECASE):
            vitals["glucose_context"] = "Postprandial"
        elif "random" in match_str:
            vitals["glucose_context"] = "Random"
        else:
            vitals["glucose_context"] = None  # Leave None to trigger ambiguity flag (Correction 2)

        ev = find_exact_evidence(text, segments, re.escape(glucose_match.group(0)))
        if ev:
            field_evidence["blood_glucose"] = ev

    # --------------------------------------------------------------------------
    # 6. Respiratory Rate
    # --------------------------------------------------------------------------
    rr_match = re.search(
        r'(?:respiratory rate|rr|breathing rate|shwash)\s*(?:rate)?\s*(?:hai|is|:)?\s*(\d{1,2})(?:\s*(breaths\/min|bpm))?',
        text, re.IGNORECASE
    )
    if rr_match:
        vitals["respiratory_rate"] = int(rr_match.group(1))
        ev = find_exact_evidence(text, segments, re.escape(rr_match.group(0)))
        if ev:
            field_evidence["respiratory_rate"] = ev

    # --------------------------------------------------------------------------
    # 7. Symptoms (Active Complaints) - Handles Negation (e.g. "no chest tightness")
    # --------------------------------------------------------------------------
    # Pain complaints: supports mild foot pain, chest pain, leg pain, etc. in any word order
    pain_match = re.search(
        r'\b(?:(mild|moderate|severe|sharp|dull|thoda|halka|khub)\s+)?(foot|leg|pair|hat|chest|buk|back|head|joint)\s+(pain|dard|ache|yantrana)\b|\b(?:(mild|moderate|severe|sharp|dull|thoda|halka|khub)\s+)?(pain|dard|ache|yantrana)\s+(?:in\s+(?:the\s+)?)?(foot|leg|pair|hat|chest|buk|back|head|joint)\b',
        text, re.IGNORECASE
    )
    if pain_match:
        # Check negation
        if not re.search(r'\b(?:no|nahi|nei|without|koi)\s+(?:pain|dard|ache|yantrana)\b', text, re.IGNORECASE):
            raw_match_str = pain_match.group(0)
            sev_token = pain_match.group(1) or pain_match.group(4) or ""
            loc_token = pain_match.group(2) or pain_match.group(6) or "affected area"
            
            sev_lower = sev_token.lower()
            if sev_lower in ["mild", "thoda", "halka"]:
                severity = "mild"
            elif sev_lower in ["severe", "khub", "sharp"]:
                severity = "severe"
            elif sev_lower == "moderate":
                severity = "moderate"
            else:
                severity = "mild" if "mild" in raw_match_str.lower() else "moderate"

            loc_name = loc_token.capitalize()
            desc = f"{sev_token.capitalize()} {loc_name} pain".strip() if sev_token else f"{loc_name} pain"
            
            ev = find_exact_evidence(text, segments, re.escape(raw_match_str)) or find_exact_evidence(text, segments, r'\b(?:mild\s+)?(?:foot\s+)?pain\b')
            symptoms.append({
                "description": desc,
                "severity": severity,
                "source": "patient_reported",
                "verified": False,
                "evidence": ev
            })
    elif re.search(r'\b(?:dard|pain|ache)\b.*\b(?:foot|leg|pair|hat|chest|buk)\b', text, re.IGNORECASE):
        # Fallback for generic pain mentions
        if not re.search(r'\b(?:no|nahi|nei|without)\s+(?:pain|dard|ache)\b', text, re.IGNORECASE):
            ev = find_exact_evidence(text, segments, r'\b(?:dard|pain)\b')
            symptoms.append({
                "description": "Localized extremity pain",
                "severity": "mild",
                "source": "patient_reported",
                "verified": False,
                "evidence": ev
            })

    # Chest discomfort / breathlessness: Check negation "no chest tightness", "buk e kono chap nei"
    if re.search(r'\b(?:buke chaap|chest tightness|shwash nite koshto|shortness of breath|breathlessness)\b', text, re.IGNORECASE):
        if not re.search(r'\b(?:no|kono|kono rokom|koi|nahi|nei)\s+(?:buke chaap|chest tightness|breathlessness|shortness of breath)\b|\b(?:chest tightness|breathlessness)\b\s+(?:nahi|nei)\b', text, re.IGNORECASE):
            ev = find_exact_evidence(text, segments, r'\b(?:buke chaap|shwash nite koshto|shortness of breath)\b')
            symptoms.append({
                "description": "Shortness of breath / chest discomfort",
                "severity": "severe",
                "source": "patient_reported",
                "verified": False,
                "evidence": ev
            })

    if re.search(r'\b(?:matha ghurche|dizziness|chakkar)\b', text, re.IGNORECASE):
        if not re.search(r'\b(?:no|kono|nahi|nei)\s+(?:dizziness|chakkar)\b|\b(?:dizziness|chakkar)\b\s+(?:nahi|nei)\b', text, re.IGNORECASE):
            ev = find_exact_evidence(text, segments, r'\b(?:matha ghurche|dizziness|chakkar)\b')
            symptoms.append({
                "description": "Lightheadedness / dizziness",
                "severity": "moderate",
                "source": "patient_reported",
                "verified": False,
                "evidence": ev
            })

    # --------------------------------------------------------------------------
    # 8. Nursing Observations (Wounds, Drainage, General)
    # Extracts ONLY stated clinical findings; does NOT hallucinate "erythema" or ointments.
    # Strictly requires an explicit wound mention (never triggers solely on "dressing").
    # --------------------------------------------------------------------------
    if re.search(r'\b(?:wound|ghao|khot)\b', text, re.IGNORECASE):
        wound_ev = find_exact_evidence(text, segments, r'\b(?:wound|ghao|khot)\b')
        # Check for explicit statements
        findings = []
        if re.search(r'\b(?:clean|saaf|porishkar)\b', text, re.IGNORECASE):
            findings.append("clean")
        if re.search(r'\b(?:no pus|koi pus.*nahi|pus nei|no drainage|koi drainage nahi)\b', text, re.IGNORECASE):
            findings.append("no active pus or drainage noted")
        elif re.search(r'\b(?:pus|discharge|drainage)\b', text, re.IGNORECASE):
            findings.append("discharge/drainage observed")
        if re.search(r'\b(?:redness|erythema|laal)\b', text, re.IGNORECASE):
            findings.append("erythema noted")

        if findings:
            obs_desc = "Surgical wound inspected: " + ", ".join(findings) + "."
            observations.append({
                "text": obs_desc,
                "category": "wound",
                "verified": False,
                "evidence": wound_ev
            })
        elif re.search(r'\b(?:wound\s+(?:inspection|check|site)|inspected\s+wound)\b', text, re.IGNORECASE):
            observations.append({
                "text": "Surgical wound site inspected during visit.",
                "category": "wound",
                "verified": False,
                "evidence": wound_ev
            })

    # --------------------------------------------------------------------------
    # 9. Procedures Carried Out During Visit vs Planned / Negated Procedures
    # --------------------------------------------------------------------------
    # Check if dressing was actually done vs planned or negated
    # Inspect sentence-by-sentence to avoid conflating a completed dressing with a future scheduled dressing check
    sentences = re.split(r'[.\n!?;]+', text)
    for s_item in sentences:
        s_clean = s_item.strip()
        if not s_clean:
            continue
        is_future_or_planned = bool(re.search(r'\b(?:tomorrow|kal|agami kal|future|planned|plan|schedule|will be|to be done)\b', s_clean, re.IGNORECASE))
        if is_future_or_planned:
            continue

        dressing_completed = re.search(
            r'\b(?:dressing(?:\s+change)?\s*(?:completed|done|kiya|kora holo|korlam|korechi)|dressing change|sterile dressing applied|ointment lagaya)\b',
            s_clean, re.IGNORECASE
        )
        if dressing_completed:
            ev = find_exact_evidence(text, segments, re.escape(dressing_completed.group(0)))
            med_match = re.search(r'\b([a-zA-Z]+(?:\s+[a-zA-Z]+)?)\s*(?:ointment|cream|lotion)\b', text, re.IGNORECASE)
            ointment_name = med_match.group(0) if med_match else None
            notes = f"{ointment_name} applied; sterile dressing performed." if ointment_name else "Dressing completed."
            procedures.append({
                "name": "Wound Dressing Change",
                "notes": notes,
                "verified": False,
                "evidence": ev
            })
            break

    # Nebulization check: distinguishes "nebulization diya/dilam" (completed) from "no nebulization performed" (negated) or "nebulization planned" (planned)
    neb_match = re.search(r'\b(?:nebulizer|nebulization)\b', text, re.IGNORECASE)
    if neb_match:
        # Check negation first: "no nebulization performed", "nebulization nahi diya"
        is_negated_neb = bool(re.search(r'\b(?:no|nahi|kono|nei)\s+(?:nebulizer|nebulization)\b|\b(?:nebulizer|nebulization)\b\s+(?:nahi|nei|performed nahi|not performed|was not given)\b', text, re.IGNORECASE))
        is_future = bool(re.search(r'\b(?:tomorrow|kal|future|planned|plan|schedule)\b', text, re.IGNORECASE))
        
        if is_negated_neb:
            # Negated: Do NOT extract as completed procedure
            pass
        elif is_future:
            # Belongs in care tasks, NOT completed procedures
            care_tasks.append({
                "description": "Administer planned nebulization as scheduled.",
                "priority": "routine",
                "due_date": "Tomorrow"
            })
        else:
            ev = find_exact_evidence(text, segments, r'\b(?:nebulizer|nebulization)\b')
            procedures.append({
                "name": "Nebulization Therapy",
                "notes": "Nebulization therapy administered during visit.",
                "verified": False,
                "evidence": ev
            })

    # --------------------------------------------------------------------------
    # 10. Medications Administered (On-Site by Nurse)
    # Never infers dosage: if dosage is not spoken, dosage remains None!
    # --------------------------------------------------------------------------
    if re.search(r'\bsalbutamol\b', text, re.IGNORECASE) and re.search(r'\b(?:diye|dilam|given|administered|injected|diya)\b', text, re.IGNORECASE):
        dose_m = re.search(r'(\d+(?:\.\d+)?\s*(?:mg|ml|respules?))\s*(?:of\s*)?salbutamol|salbutamol\s*(?:respules?)?\s*(\d+(?:\.\d+)?\s*(?:mg|ml|respules?))?|(\d+(?:\.\d+)?\s*(?:mg|ml))\s*salbutamol', text, re.IGNORECASE)
        extracted_dose = None
        if dose_m:
            for g in dose_m.groups():
                if g:
                    extracted_dose = g
                    break
        ev = find_exact_evidence(text, segments, r'\bsalbutamol\b')
        medications_administered.append({
            "name": "Salbutamol Respules",
            "dosage": extracted_dose,  # Preserves None if no dose was spoken!
            "route": "Nebulization",
            "time_given": "During home visit",
            "verified": False,
            "evidence": ev
        })
    else:
        admin_matches = list(re.finditer(
            r'(?:(?:given|administered|diyechi|diye|dilam|injected)\s+)?(\d+(?:\.\d+)?\s*(?:mg|ml|mcg|units?|respules?))?\s*([A-Za-z]{3,20})\s+(?:given|administered|diyechi|diye|dilam|lagaya)',
            text, re.IGNORECASE
        ))
        for am in admin_matches:
            dose = am.group(1) or None
            drug = am.group(2).strip()
            ev = find_exact_evidence(text, segments, re.escape(am.group(0)))
            medications_administered.append({
                "name": drug.title(),
                "dosage": dose,
                "route": "Nebulization" if "salbutamol" in drug.lower() or (dose and "respule" in dose.lower()) else "Oral/Injectable",
                "time_given": "During home visit",
                "verified": False,
                "evidence": ev
            })

    # --------------------------------------------------------------------------
    # 11. Medication Instructions (Advice for Patient / Family)
    # Never infers Lantus from unspecified insulin!
    # --------------------------------------------------------------------------
    inst_matches = list(re.finditer(
        r'(\d+(?:\.\d+)?\s*(?:units?|mg|ml|tablets?|capsules?))\s*(?:of\s*)?([A-Za-z]{3,20}(?:\s+[A-Za-z]{3,20})?)\s*(?:lena hai|khaben|take|daily|at night|bedtime|raat ko)',
        text, re.IGNORECASE
    ))
    for im in inst_matches:
        dose = im.group(1)
        drug = im.group(2).strip()
        ev = find_exact_evidence(text, segments, re.escape(im.group(0)))
        timing = "Once daily"
        if re.search(r'\b(?:night|bedtime|raat)\b', im.group(0), re.IGNORECASE):
            timing = "Once daily at bedtime"
        
        # Determine drug name accurately
        d_lower = drug.lower()
        if "lantus" in d_lower:
            drug_name = "Lantus (Insulin Glargine)"
        elif "insulin" in d_lower:
            drug_name = "Insulin"
        else:
            drug_name = drug.title()

        medication_instructions.append({
            "name": drug_name,
            "dosage": dose,
            "frequency": timing,
            "timing_notes": f"Take as instructed: {im.group(0)}.",
            "verified": False,
            "evidence": ev
        })

    # Fallback for insulin/lantus instruction if structure differed
    if not medication_instructions and re.search(r'\b(?:lantus|insulin)\b', text, re.IGNORECASE) and re.search(r'\b(?:lena hai|take|khaben)\b', text, re.IGNORECASE):
        dose_m = re.search(r'(\d+(?:\.\d+)?\s*units?)\s*(?:of\s*)?(?:lantus|insulin)|(?:lantus|insulin)\s*(\d+(?:\.\d+)?\s*units?)', text, re.IGNORECASE)
        extracted_dose = (dose_m.group(1) or dose_m.group(2)) if dose_m else None
        ev = find_exact_evidence(text, segments, r'\b(?:lantus|insulin)\b')
        has_lantus = bool(re.search(r'\blantus\b', text, re.IGNORECASE))
        medication_instructions.append({
            "name": "Lantus (Insulin Glargine)" if has_lantus else "Insulin",
            "dosage": extracted_dose,
            "frequency": "Once daily at bedtime",
            "timing_notes": "Prescribed insulin schedule.",
            "verified": False,
            "evidence": ev
        })

    # --------------------------------------------------------------------------
    # 12. Care Tasks (Pending Actions for Nurse / Care Team)
    # --------------------------------------------------------------------------
    if re.search(r'\b(?:doctor.*update|inform.*doctor|doctor.*inform)\b', text, re.IGNORECASE):
        care_tasks.append({
            "description": "Send clinical update to attending physician regarding visit findings and vital trends.",
            "priority": "routine",
            "due_date": "Today"
        })
    if re.search(r'\b(?:emergency review|inform korchi emergency)\b', text, re.IGNORECASE):
        care_tasks.append({
            "description": "Urgent physician notification: Elevated blood pressure and borderline SpO2 requiring review.",
            "priority": "urgent",
            "due_date": "Immediate"
        })
    # Scheduled care tasks: e.g. "Dressing check tomorrow morning", "BP check tomorrow", etc.
    sched_task = re.search(
        r'\b(?:dressing(?:\s+change|\s+check)?|wound check|bp check|sugar check)\s+(?:planned\s+|for\s+)?(?:tomorrow|kal|agami kal)\s*(morning|shokal|afternoon|dupur|evening|sandhya)?\b|\b(?:tomorrow|kal|agami kal)\s*(morning|shokal|afternoon|dupur|evening|sandhya)?\s*(?:mein\s+)?(?:dressing(?:\s+change|\s+check)?|wound check|bp check|sugar check)\b',
        text, re.IGNORECASE
    )
    if sched_task:
        task_str = sched_task.group(0).strip()
        due = "Tomorrow"
        if re.search(r'\b(?:morning|shokal)\b', task_str, re.IGNORECASE):
            due = "Tomorrow morning"
        elif re.search(r'\b(?:afternoon|dupur)\b', task_str, re.IGNORECASE):
            due = "Tomorrow afternoon"
        elif re.search(r'\b(?:evening|sandhya)\b', task_str, re.IGNORECASE):
            due = "Tomorrow evening"
        
        desc = "Check wound dressing as scheduled." if "dressing" in task_str.lower() else task_str.capitalize()
        care_tasks.append({
            "description": desc,
            "priority": "routine",
            "due_date": due
        })

    return {
        "vitals": vitals,
        "explicit_units": explicit_units,
        "field_evidence": field_evidence,
        "symptoms": symptoms,
        "observations": observations,
        "procedures": procedures,
        "medications_administered": medications_administered,
        "medication_instructions": medication_instructions,
        "care_tasks": care_tasks,
        "extraction_engine": "regex_fallback_demo"
    }
