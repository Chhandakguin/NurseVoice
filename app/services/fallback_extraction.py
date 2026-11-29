"""
Deterministic Clinical Extraction Engine (Regex & Rule-Based Fallback).

Implements:
1. Multilingual pattern extraction across Hindi, Bengali, Hinglish, and Indian English.
2. Exact evidence substring validation against original transcript (Correction 4).
3. Preservation of verbatim speaker labels and timestamps (Correction 4).
4. Strict clause-local negation handling: differentiates negative/absent findings (e.g. "no foot pain", "no fever") from active symptoms.
5. Strict number isolation: eliminates range-based temperature guessing; requires explicit keywords or scale units.
6. Decimal value parsing (e.g. 5.6 mmol/L, 98.4°F).
7. Strict distinction between completed procedures, discussions, and planned care tasks.
8. Conservative clinical records: zero invented dosages, frequencies, routes, severity, or care task explanations.
"""

import re
from typing import Dict, List, Any, Optional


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
    start_pos = max(0, raw_text.rfind(".", 0, matched_span[0]) + 1)
    end_pos = raw_text.find(".", matched_span[1])
    if end_pos == -1:
        end_pos = min(len(raw_text), matched_span[1] + 40)
    else:
        end_pos = end_pos + 1
    excerpt = raw_text[start_pos:end_pos].strip()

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
        "glucose": None,
        "respiratory_rate": None
    }
    field_evidence: Dict[str, Any] = {}
    symptoms: List[Dict[str, Any]] = []
    observations: List[Dict[str, Any]] = []
    procedures: List[Dict[str, Any]] = []
    medications_administered: List[Dict[str, Any]] = []
    medication_instructions: List[Dict[str, Any]] = []
    care_tasks: List[Dict[str, Any]] = []

    # --------------------------------------------------------------------------
    # 1. Blood Pressure
    # Honors spoken mid-stream corrections (e.g. "BP 145 by 95... wait, 138 by 86")
    # Preserves extreme readings (e.g. 270 by 150) without range filtering.
    # --------------------------------------------------------------------------
    bp_matches = list(re.finditer(
        r'(?:(?:\b(?:bp|blood pressure|pressure)\b\s*(?:dekhte hain|hai|hocche|is|dekhi|dekhte chai|:|\.\.\.)?\s*)?(\d{2,3})\s*(?:by|\/|-|over)\s*(\d{2,3})(?:\s*(mmhg))?)',
        text, re.IGNORECASE
    ))
    filtered_bp_matches = []
    for match in bp_matches:
        prefix = text[max(0, match.start() - 24):match.start()].lower()
        combined = (prefix + " " + match.group(0).lower()).strip()
        has_keyword = any(token in combined for token in ["bp", "blood pressure", "pressure"])
        has_unit = bool(match.group(3))
        if has_keyword or has_unit:
            filtered_bp_matches.append(match)
    if filtered_bp_matches:
        last_bp = filtered_bp_matches[-1]
        vitals["systolic_bp"] = int(last_bp.group(1))
        vitals["diastolic_bp"] = int(last_bp.group(2))
        explicit_units["bp"] = "mmHg" if last_bp.group(3) else None
        ev = find_exact_evidence(text, segments, re.escape(last_bp.group(0)))
        if ev:
            field_evidence["systolic_bp"] = ev
            field_evidence["diastolic_bp"] = ev
    else:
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
    # Disqualifies historical pulse when explicitly not taken currently.
    # --------------------------------------------------------------------------
    pulse_matches = list(re.finditer(
        r'(?:pulse|heart rate|hr|pulse rate|pr)\s*(?:hai|hocche|is|dekhchi|recorded|was|:)?\s*(\d{2,3})(?:\s*(bpm|beats per minute))?',
        text, re.IGNORECASE
    ))
    valid_pulse_matches = []
    for pm in pulse_matches:
        start_idx = pm.start()
        end_idx = pm.end()
        pre_ctx = text[max(0, start_idx - 35):start_idx].lower()
        post_ctx = text[end_idx:min(len(text), end_idx + 35)].lower()

        # Reject if this reading was explicitly historical
        is_historical = any(h in pre_ctx for h in ["earlier", "previously", "past", "kal raat", "kal ", "aage", "chilo", "tha"])
        is_historical = is_historical or any(h in post_ctx for h in ["yesterday", "earlier", "previously", "last night", "kal"])
        if is_historical:
            continue
        valid_pulse_matches.append(pm)

    if valid_pulse_matches:
        last_pulse = valid_pulse_matches[-1]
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
        raw_u = last_spo2.group(2)
        if raw_u:
            explicit_units["spo2"] = "%" if any(p in raw_u.lower() for p in ["%", "percent", "pratishat", "shatakara"]) else raw_u
        else:
            explicit_units["spo2"] = None
        ev = find_exact_evidence(text, segments, re.escape(last_spo2.group(0)))
        if ev:
            field_evidence["spo2"] = ev

    # --------------------------------------------------------------------------
    # 4. Temperature & Fever History
    # Strict context requirement: eliminates range-based guessing entirely.
    # Requires an explicit temperature keyword OR an unambiguous scale unit (°F/°C/Fahrenheit/Celsius).
    # Disqualifies numbers crossing into other vital signs or distinct clauses.
    # --------------------------------------------------------------------------
    temp_matches = list(re.finditer(
        r'(?:(?:\b(?:temperature|temp|bukhar|jor|fever)\b([^0-9\r\n]{0,35}?))(\d{2,3}(?:\.\d+)?)(?:\s*(°f|°c|fahrenheit|celsius|f|c)\b)?)|'
        r'(?:(\d{2,3}(?:\.\d+)?)\s*(°f|°c|fahrenheit|celsius)\b)',
        text, re.IGNORECASE
    ))
    filtered_temps = []
    for tm in temp_matches:
        intervening = tm.group(1)
        if intervening is not None:
            inv_l = intervening.lower()
            # Disqualify if intervening context crosses another vital sign keyword or a sentence boundary
            if any(w in inv_l for w in ["pulse", "hr", "spo2", "oxygen", "pressure", "bp", "sugar", "glucose", "rate"]):
                continue
            if any(w in inv_l for w in ["no ", "without ", "days", "day ", "since ", "for "]):
                continue
            if re.search(r'[.!?]\s+[A-Za-z]', intervening):
                continue

        if tm.group(1) is not None:
            # First branch: (keyword ... intervening) (val) (unit optional)
            val_str = tm.group(2)
            unit_str = tm.group(3)
        else:
            # Second branch: (val) (unit required)
            val_str = tm.group(4)
            unit_str = tm.group(5)
        if val_str:
            try:
                val_f = float(val_str)
                filtered_temps.append((tm, val_f, unit_str))
            except ValueError:
                pass

    if filtered_temps:
        last_tm, val_f, unit_str = filtered_temps[-1]
        vitals["temperature"] = val_f
        if unit_str:
            explicit_units["temperature"] = "°F" if "f" in unit_str.lower() else ("°C" if "c" in unit_str.lower() else unit_str)
        else:
            explicit_units["temperature"] = None
        ev = find_exact_evidence(text, segments, re.escape(last_tm.group(0)))
        if ev:
            field_evidence["temperature"] = ev

    # Historical fever check: "kal raat bukhar tha", "fever yesterday"
    has_past_fever = bool(re.search(r'\b(?:kal raat|yesterday|earlier|aage|kal)\b.*\b(?:bukhar|jor|fever)\b|\b(?:bukhar|jor|fever)\b.*\b(?:kal raat|yesterday|aage|tha|chilo)\b', text, re.IGNORECASE))
    if has_past_fever and not any("fever" in s.get("description", "").lower() for s in symptoms):
        ev = find_exact_evidence(text, segments, r'\b(?:bukhar|jor|fever)\b')
        symptoms.append({
            "description": "Fever reported during previous night",
            "severity": None,
            "source": None,
            "verified": False,
            "evidence": ev
        })

    # --------------------------------------------------------------------------
    # 5. Blood Glucose & Timing Context
    # Supports decimals (e.g. 5.6 mmol/L) and captures unknown/unsupported units.
    # --------------------------------------------------------------------------
    glucose_match = re.search(
        r'(?:fasting sugar|pp sugar|random sugar|sugar|glucose|blood sugar)\s*(?:hai|aaya tha|is|check kiya)?\s*(\d{1,3}(?:\.\d+)?)(?:\s*([a-zA-Z\/]+(?:\s+[a-zA-Z]+)?))?',
        text, re.IGNORECASE
    )
    if glucose_match:
        try:
            vitals["blood_glucose"] = float(glucose_match.group(1))
            raw_g_unit = (glucose_match.group(2) or "").strip()
            if raw_g_unit:
                if raw_g_unit.lower() == "mg/dl":
                    explicit_units["glucose"] = "mg/dL"
                elif raw_g_unit.lower() == "mmol/l":
                    explicit_units["glucose"] = "mmol/L"
                else:
                    explicit_units["glucose"] = raw_g_unit
            else:
                explicit_units["glucose"] = None

            # Determine context strictly from clinical terminology
            match_str = glucose_match.group(0).lower()
            if re.search(r'\b(?:fasting|bhookhe pet|empty stomach)\b', text, re.IGNORECASE):
                vitals["glucose_context"] = "Fasting"
            elif "pp" in match_str or "postprandial" in match_str or re.search(r'\b(?:khana khane ke baad|post meal)\b', text, re.IGNORECASE):
                vitals["glucose_context"] = "Postprandial"
            elif "random" in match_str:
                vitals["glucose_context"] = "Random"
            else:
                vitals["glucose_context"] = None

            ev = find_exact_evidence(text, segments, re.escape(glucose_match.group(0)))
            if ev:
                field_evidence["blood_glucose"] = ev
        except ValueError:
            pass

    # --------------------------------------------------------------------------
    # 6. Respiratory Rate
    # Preserves respiratory rate units (e.g. breaths/min, bpm).
    # --------------------------------------------------------------------------
    rr_match = re.search(
        r'(?:respiratory rate|rr|breathing rate|shwash)\s*(?:rate)?\s*(?:hai|is|:)?\s*(\d{1,2})(?:\s*(breaths\/min|breaths per minute|\/min|bpm))?',
        text, re.IGNORECASE
    )
    if rr_match:
        vitals["respiratory_rate"] = int(rr_match.group(1))
        raw_rr_unit = rr_match.group(2)
        if raw_rr_unit:
            if "breath" in raw_rr_unit.lower() or "/min" in raw_rr_unit.lower():
                explicit_units["respiratory_rate"] = "breaths/min"
            elif "bpm" in raw_rr_unit.lower():
                explicit_units["respiratory_rate"] = "bpm"
            else:
                explicit_units["respiratory_rate"] = raw_rr_unit
        else:
            explicit_units["respiratory_rate"] = None

        ev = find_exact_evidence(text, segments, re.escape(rr_match.group(0)))
        if ev:
            field_evidence["respiratory_rate"] = ev

    # --------------------------------------------------------------------------
    # 7. Symptoms (Active Complaints) with Clause-Local Negation
    # Splits text into clauses to avoid false negation across sentences.
    # --------------------------------------------------------------------------
    clauses = re.split(r'(?<!\d)\.(?!\d)|[,\n!?;]+|\b(?:and|but|kintu|lekin|ab|tobuo)\b', text, flags=re.IGNORECASE)
    for clause in clauses:
        c_clean = clause.strip()
        if not c_clean:
            continue

        # Check pain: e.g. "mild foot pain", "chest pain", "dard"
        pain_m = re.search(
            r'\b(?:(mild|moderate|severe|sharp|dull|thoda|halka|khub)\s+)?(foot|leg|pair|hat|chest|buk|back|head|joint)\s+(pain|dard|ache|yantrana)\b|\b(?:(mild|moderate|severe|sharp|dull|thoda|halka|khub)\s+)?(pain|dard|ache|yantrana)\s+(?:in\s+(?:the\s+)?)?(foot|leg|pair|hat|chest|buk|back|head|joint)\b',
            c_clean, re.IGNORECASE
        )
        if pain_m:
            # Check negation in this clause
            is_negated = bool(re.search(r'\b(?:no|nahi|nei|without|koi|kono|zero|denies)\b', c_clean, re.IGNORECASE))
            if not is_negated:
                raw_match = pain_m.group(0)
                sev_token = pain_m.group(1) or pain_m.group(4)
                loc_token = (pain_m.group(2) or pain_m.group(6) or "extremity").capitalize()
                sev_norm = sev_token.lower() if sev_token else None
                if sev_norm in ["mild", "thoda", "halka"]:
                    sev_final = "mild"
                elif sev_norm in ["severe", "khub"]:
                    sev_final = "severe"
                elif sev_norm == "moderate":
                    sev_final = "moderate"
                else:
                    sev_final = None

                desc = f"{sev_token.capitalize()} {loc_token} pain" if sev_token else f"{loc_token} pain"
                ev = find_exact_evidence(text, segments, re.escape(raw_match))
                if not any(loc_token.lower() in s.get("description", "").lower() for s in symptoms):
                    symptoms.append({
                        "description": desc,
                        "severity": sev_final,
                        "source": None,
                        "verified": False,
                        "evidence": ev
                    })

        # Chest discomfort / breathlessness
        if re.search(r'\b(?:buke chaap|chest tightness|shwash nite koshto|shortness of breath|breathlessness)\b', c_clean, re.IGNORECASE):
            if not re.search(r'\b(?:no|kono|koi|nahi|nei|without)\b', c_clean, re.IGNORECASE):
                ev = find_exact_evidence(text, segments, r'\b(?:buke chaap|chest tightness|breathlessness|shortness of breath)\b')
                symptoms.append({
                    "description": "Shortness of breath / chest discomfort",
                    "severity": None,
                    "source": None,
                    "verified": False,
                    "evidence": ev
                })

        # Dizziness / lightheadedness
        if re.search(r'\b(?:matha ghurche|dizziness|chakkar)\b', c_clean, re.IGNORECASE):
            if not re.search(r'\b(?:no|kono|nahi|nei)\b', c_clean, re.IGNORECASE):
                is_hist = bool(re.search(r'\b(?:earlier|previously|kal|past|aage)\b', c_clean, re.IGNORECASE))
                desc = "Lightheadedness / dizziness (historical)" if is_hist else "Lightheadedness / dizziness"
                ev = find_exact_evidence(text, segments, r'\b(?:matha ghurche|dizziness|chakkar)\b')
                symptoms.append({
                    "description": desc,
                    "severity": None,
                    "source": None,
                    "verified": False,
                    "evidence": ev
                })

        # Nausea
        if re.search(r'\b(?:nausea|vomiting tendency|bomi)\b', c_clean, re.IGNORECASE):
            if not re.search(r'\b(?:no|kono|nahi|nei)\b', c_clean, re.IGNORECASE):
                sev = "mild" if "mild" in c_clean.lower() else None
                ev = find_exact_evidence(text, segments, r'\b(?:nausea|bomi)\b')
                symptoms.append({
                    "description": "Mild Nausea" if sev == "mild" else "Nausea",
                    "severity": sev,
                    "source": None,
                    "verified": False,
                    "evidence": ev
                })

    # --------------------------------------------------------------------------
    # 8. Nursing Observations (Wounds, Drainage, General)
    # Extracts ONLY stated clinical findings; does NOT hallucinate "erythema noted" on negated redness.
    # --------------------------------------------------------------------------
    if re.search(r'\b(?:wound|ghao|khot)\b', text, re.IGNORECASE):
        wound_ev = find_exact_evidence(text, segments, r'\b(?:wound|ghao|khot)\b')
        findings = []
        if re.search(r'\b(?:clean|saaf|porishkar)\b', text, re.IGNORECASE):
            findings.append("clean")

        # Check drainage / pus negation
        if re.search(r'\b(?:no pus|koi pus.*nahi|pus nei|no drainage|koi drainage nahi)\b', text, re.IGNORECASE):
            findings.append("no active pus or drainage noted")
        elif re.search(r'\b(?:pus|discharge|drainage)\b', text, re.IGNORECASE):
            findings.append("discharge/drainage observed")

        # Check redness / erythema negation: "no redness" must NOT produce "erythema noted"
        if re.search(r'\b(?:no redness|koi redness.*nahi|redness nei|no erythema)\b', text, re.IGNORECASE):
            pass
        elif re.search(r'\b(?:redness|erythema|laal)\b', text, re.IGNORECASE):
            findings.append("erythema noted")

        if findings:
            is_surgical = bool(re.search(r'\b(?:surgical|surgery|operation|stitches|sutures|tanke)\b', text, re.IGNORECASE))
            prefix = "Surgical wound inspected: " if is_surgical else "Wound inspected: "
            obs_desc = prefix + ", ".join(findings) + "."
            observations.append({
                "text": obs_desc,
                "category": "wound",
                "verified": False,
                "evidence": wound_ev
            })

    # Negated fever observation: "no fever", "bukhar nahi"
    if re.search(r'\b(?:no fever|bukhar nahi|jor nei|afebrile)\b', text, re.IGNORECASE):
        ev = find_exact_evidence(text, segments, r'\b(?:no fever|bukhar nahi|jor nei|afebrile)\b')
        observations.append({
            "text": "Patient is afebrile; no current fever reported.",
            "category": "respiratory",
            "verified": False,
            "evidence": ev
        })

    # --------------------------------------------------------------------------
    # 9. Procedures Carried Out During Visit vs Planned / Negated Procedures
    # Strictly distinguishes completed actions from discussions and negated tasks.
    # --------------------------------------------------------------------------
    sentences = re.split(r'(?<!\d)\.(?!\d)|[\n!?;]+', text)
    for s_item in sentences:
        s_clean = s_item.strip()
        if not s_clean:
            continue

        # Check dressing change: must be completed and NOT negated
        if re.search(r'\bdressing\b', s_clean, re.IGNORECASE):
            is_negated_dressing = bool(re.search(r'\b(?:not done|nahi kiya|not completed|not performed|nahi kora)\b', s_clean, re.IGNORECASE))
            is_future_or_planned = bool(re.search(r'\b(?:tomorrow|kal|agami kal|future|planned|plan|schedule|will be|to be done)\b', s_clean, re.IGNORECASE))
            if is_negated_dressing:
                continue
            if is_future_or_planned:
                due = "Tomorrow morning" if re.search(r'\b(?:tomorrow morning|kal subah)\b', s_clean, re.IGNORECASE) else "Tomorrow"
                care_tasks.append({
                    "description": "Perform planned wound dressing change.",
                    "priority": "routine",
                    "due_date": due
                })
                continue

            dressing_completed = re.search(
                r'\b(?:dressing(?:\s+change)?\s*(?:completed|done|kiya|kora holo|korlam|korechi)|dressing change completed|sterile dressing applied|ointment lagaya)\b',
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

    # Nebulization check: distinguishes completed from discussion ("nebulization discussed") and negation ("no nebulization performed")
    for s_item in sentences:
        s_clean = s_item.strip()
        if not s_clean:
            continue
        if re.search(r'\b(?:nebulizer|nebulization)\b', s_clean, re.IGNORECASE):
            is_negated = bool(re.search(r'\b(?:no|nahi|kono|nei|not)\b', s_clean, re.IGNORECASE))
            is_discussed = bool(re.search(r'\b(?:discussed|counseled|counselled|advice|alochona)\b', s_clean, re.IGNORECASE))
            is_future = bool(re.search(r'\b(?:tomorrow|kal|future|planned|plan|schedule)\b', s_clean, re.IGNORECASE))

            if is_negated or is_discussed:
                continue
            elif is_future:
                care_tasks.append({
                    "description": "Administer planned nebulization as scheduled.",
                    "priority": "routine",
                    "due_date": "Tomorrow"
                })
            else:
                # Require explicit administration verb for completed procedure
                if re.search(r'\b(?:diye|dilam|given|administered|injected|diya|performed|completed)\b', s_clean, re.IGNORECASE):
                    ev = find_exact_evidence(text, segments, r'\b(?:nebulizer|nebulization)\b')
                    procedures.append({
                        "name": "Nebulization Therapy",
                        "notes": "Nebulization therapy administered during visit.",
                        "verified": False,
                        "evidence": ev
                    })

    # --------------------------------------------------------------------------
    # 10. Medications Administered (On-Site by Nurse)
    # Strictly checks administration verbs and does NOT invent route, dosage, or timing!
    # --------------------------------------------------------------------------
    salb_match = re.search(r'\bsalbutamol\b', text, re.IGNORECASE)
    if salb_match:
        # Check clause containing salbutamol for administration vs negation
        salb_clause = ""
        for c in re.split(r'(?<!\d)\.(?!\d)|[,\n!?;]+', text):
            if "salbutamol" in c.lower():
                salb_clause = c
                break

        is_negated = bool(re.search(r'\b(?:not|nahi|no|nei)\b', salb_clause, re.IGNORECASE))
        has_admin_verb = bool(re.search(r'\b(?:diye|dilam|given|administered|injected|diya|lagaya)\b', salb_clause, re.IGNORECASE))

        if has_admin_verb and not is_negated:
            dose_m = re.search(r'(\d+(?:\.\d+)?\s*(?:mg|ml|respules?))\s*(?:of\s*)?salbutamol|salbutamol\s*(?:respules?)?\s*(\d+(?:\.\d+)?\s*(?:mg|ml|respules?))?|(\d+(?:\.\d+)?\s*(?:mg|ml))\s*salbutamol', salb_clause, re.IGNORECASE)
            extracted_dose = None
            if dose_m:
                for g in dose_m.groups():
                    if g:
                        extracted_dose = g
                        break

            # Route: only set if explicitly stated (e.g. nebulizer, oral, iv)
            extracted_route = None
            if re.search(r'\b(?:nebulizer|nebulization|respule)\b', salb_clause, re.IGNORECASE):
                extracted_route = "Nebulization"
            elif re.search(r'\b(?:oral|mouth)\b', salb_clause, re.IGNORECASE):
                extracted_route = "Oral"

            ev = find_exact_evidence(text, segments, r'\bsalbutamol\b')
            medications_administered.append({
                "name": "Salbutamol",
                "dosage": extracted_dose,
                "route": extracted_route,
                "time_given": None,
                "verified": False,
                "evidence": ev
            })

    # --------------------------------------------------------------------------
    # 11. Medication Instructions (Advice for Patient / Family)
    # Never infers Lantus from unspecified insulin, and never invents frequency!
    # --------------------------------------------------------------------------
    inst_matches = list(re.finditer(
        r'(\d+(?:\.\d+)?\s*(?:units?|mg|ml|tablets?|capsules?))\s*(?:of\s*)?([A-Za-z]{3,20}(?:\s+[A-Za-z]{3,20})?)\s*(?:lena hai|khaben|take|daily|at night|bedtime|raat ko)?',
        text, re.IGNORECASE
    ))
    for im in inst_matches:
        dose = im.group(1)
        drug = im.group(2).strip()
        d_lower = drug.lower()
        if d_lower in ["salbutamol", "ointment", "cream"]:
            continue

        start_idx = im.start()
        end_idx = im.end()
        clause_ctx = text[max(0, start_idx - 20):min(len(text), end_idx + 40)].lower()
        if not re.search(r'\b(?:lena hai|khaben|take|prescribed|instruction|daily|night|bedtime)\b', clause_ctx, re.IGNORECASE):
            continue

        freq = None
        timing_notes = None
        if re.search(r'\b(?:once daily at bedtime)\b', clause_ctx, re.IGNORECASE):
            freq = "Once daily"
            timing_notes = "At bedtime"
        elif re.search(r'\b(?:bedtime|raat ko)\b', clause_ctx, re.IGNORECASE):
            timing_notes = "At bedtime"
            if re.search(r'\b(?:daily|roj|har din)\b', clause_ctx, re.IGNORECASE):
                freq = "Once daily"
        elif re.search(r'\b(?:twice daily|bd|do bar)\b', clause_ctx, re.IGNORECASE):
            freq = "Twice daily"
        elif re.search(r'\b(?:daily|roj|har din|once daily)\b', clause_ctx, re.IGNORECASE):
            freq = "Once daily"

        drug_name = "Lantus (Insulin Glargine)" if "lantus" in d_lower else ("Insulin" if "insulin" in d_lower else drug.title())
        ev = find_exact_evidence(text, segments, re.escape(im.group(0)))

        medication_instructions.append({
            "name": drug_name,
            "dosage": dose,
            "frequency": freq,
            "timing_notes": timing_notes,
            "verified": False,
            "evidence": ev
        })

    # Fallback for generic insulin instruction
    if not medication_instructions and re.search(r'\b(?:lantus|insulin)\b', text, re.IGNORECASE) and re.search(r'\b(?:lena hai|take|khaben)\b', text, re.IGNORECASE):
        dose_m = re.search(r'(\d+(?:\.\d+)?\s*units?)\s*(?:of\s*)?(?:lantus|insulin)|(?:lantus|insulin)\s*(\d+(?:\.\d+)?\s*units?)', text, re.IGNORECASE)
        extracted_dose = (dose_m.group(1) or dose_m.group(2)) if dose_m else None
        ev = find_exact_evidence(text, segments, r'\b(?:lantus|insulin)\b')
        has_lantus = bool(re.search(r'\blantus\b', text, re.IGNORECASE))

        # Check explicit frequency
        freq = None
        timing_notes = None
        if re.search(r'\b(?:once daily at bedtime)\b', text, re.IGNORECASE):
            freq = "Once daily"
            timing_notes = "At bedtime"
        elif re.search(r'\b(?:bedtime|raat ko)\b', text, re.IGNORECASE):
            timing_notes = "At bedtime"
            if re.search(r'\b(?:daily|roj|har din)\b', text, re.IGNORECASE):
                freq = "Once daily"
        elif re.search(r'\b(?:daily|roj)\b', text, re.IGNORECASE):
            freq = "Once daily"

        medication_instructions.append({
            "name": "Lantus (Insulin Glargine)" if has_lantus else "Insulin",
            "dosage": extracted_dose,
            "frequency": freq,
            "timing_notes": timing_notes,
            "verified": False,
            "evidence": ev
        })

    # --------------------------------------------------------------------------
    # 12. Care Tasks (Pending Actions for Nurse / Care Team)
    # No invented clinical explanations (e.g. no invented "regarding vital trends").
    # --------------------------------------------------------------------------
    if re.search(r'\b(?:emergency review|urgent review|emergency doctor|inform.*emergency)\b', text, re.IGNORECASE):
        ev = find_exact_evidence(text, segments, r'\b(?:emergency review|urgent review|emergency doctor|inform.*emergency)\b')
        care_tasks.append({
            "description": "Emergency physician review requested.",
            "priority": "urgent",
            "due_date": "Immediate",
            "evidence": ev
        })

    if re.search(r'\b(?:doctor.*update|inform.*doctor|doctor.*inform)\b', text, re.IGNORECASE) and not any("emergency" in t["description"].lower() for t in care_tasks):
        ev = find_exact_evidence(text, segments, r'\b(?:doctor.*update|inform.*doctor|doctor.*inform)\b')
        care_tasks.append({
            "description": "Inform attending physician of visit update.",
            "priority": "routine",
            "due_date": None,
            "evidence": ev
        })

    # Scheduled dressing check
    if re.search(r'\b(?:dressing check|check dressing)\b', text, re.IGNORECASE):
        if not any("dressing" in t["description"].lower() for t in care_tasks):
            due = "Tomorrow morning" if re.search(r'\b(?:tomorrow morning|kal subah)\b', text, re.IGNORECASE) else "Tomorrow"
            ev = find_exact_evidence(text, segments, r'\b(?:dressing check|check dressing)\b')
            care_tasks.append({
                "description": "Check wound dressing as scheduled.",
                "priority": "routine",
                "due_date": due,
                "evidence": ev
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
