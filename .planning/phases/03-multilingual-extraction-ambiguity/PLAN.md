# Phase 3 Plan: Multilingual Clinical Extraction & Ambiguity Flagging (Revised)

**Milestone:** Phase 3  
**Target:** Multilingual clinical extraction engine converting Indian healthcare dialogues (Hindi, Bengali, English, Hinglish) into structured clinical records with strict evidence traceability, negation handling, biological review thresholds, explicit unit verification, and zero-key deterministic fallback.  
**Specification:** Adheres to Phase 3 roadmap, clinical safety guardrails, `docs/design/SKILL.md` Part B, and 9 targeted corrections.

---

## 1. Targeted Corrections Incorporated into Phase 3

1. **Configurable Clinical Review Thresholds (Correction 1):**
   - Configurable biological threshold limits in `clinical_rules.py`.
   - Preserve extreme readings exactly as stated (never clamp or drop them).
   - Flag extreme or implausible values for human nurse review.
   - **Crucial Rule:** Never classify readings within standard ranges as "clinically safe" or "normal" (only a licensed clinician can evaluate clinical safety in context).
2. **No Silent Unit Inferences (Correction 2):**
   - If a measurement unit is ambiguous or unspecified in the spoken dialogue (e.g. glucose without mg/dL vs mmol/L, or temperature without °F vs °C), do NOT silently invent or assume a default.
   - Record `raw_unit: null` and flag in `flagged_ambiguities` for explicit nurse confirmation.
3. **Advanced Clinical NLP Patterns (Correction 3):**
   - **Negation:** Detect phrases like *"no fever"*, *"koi pus drainage nahi hai"*, *"no chest pain"*, *"shwash nite kono koshto nei"* and classify as negative/resolved symptoms or observations.
   - **Historical Symptoms:** Differentiate past/resolved complaints (*"kal raat ko thoda bukhar tha"*) from current presentation.
   - **Conflicting Readings & Spoken Corrections:** If a reading is corrected mid-conversation (e.g. *"BP 140... wait, 138 by 86"*), preserve the corrected final value while capturing the correction in field evidence.
   - **Decimal Values:** Accurately parse decimals (e.g. 2.5 mg Salbutamol, 98.4°F, 0.5 mL).
4. **Strict Evidence Excerpt Validation (Correction 4):**
   - Validate that every `field_evidence` excerpt is an exact substring match within the transcript.
   - Preserve actual speaker labels (`Speaker 1`, `Speaker 2`) and timestamps verbatim.
   - Do not invent clinical roles (e.g. keep `speaker: "Speaker 1"` without fabricating role unless explicitly stated in transcript).
5. **Care Tasks, Respiratory Rate & Medication Evidence (Correction 5):**
   - Extract pending care tasks (e.g. *"routine update bhej rahi hoon"*, *"inform doctor for emergency review"*, *"evening dressing dry rakhna"*).
   - Extract respiratory rate whenever mentioned in dialogue or dictation.
   - Include complete `field_evidence` for both administered medications and patient instructions.
6. **Configurable Gemini Model with Timeouts & Fallback (Correction 6):**
   - Use configurable model setting `GEMINI_MODEL` (default: `gemini-2.5-flash`, fallback: `gemini-1.5-flash`).
   - Bounded request timeout (15s) with automatic fallback to `fallback_extraction.py`.
   - Clearly label the extraction engine (`gemini` vs `regex_fallback_demo`).
7. **Revision Increment & Finalized Record Immutability (Correction 7):**
   - If a visit record is already `finalized`, extraction attempts return HTTP `409 Conflict` (cannot overwrite locked records).
   - If re-extracting an existing draft or in-review record, increment `record_revision`, reset `verification_status = "unverified"`, and set `confirmed_by_nurse = False`.
8. **Comprehensive Test Matrix (Correction 8):**
   - Test all 5 synthetic demo scenarios (`DEMO-TX-001` through `DEMO-TX-005`).
   - Test unseen transcript variations, explicit negation, medication classification, ambiguous units, and evidence integrity.
9. **Visual Design System Compliance (Correction 9):**
   - Maintain Geist/Phosphor clinical workspace tokens in the extraction preview UI.
   - Clearly distinguish extracted values, missing fields, flagged ambiguities, and unverified status.

---

## 2. Component Architecture

```
app/
├── config.py                 # Added GEMINI_MODEL setting (default: gemini-2.5-flash)
├── services/
│   ├── clinical_rules.py     # Thresholds, biological plausibility, ambiguity & missing field rules
│   ├── fallback_extraction.py# Deterministic regex engine with negation, decimals & evidence validator
│   ├── ai_extraction.py      # Configurable Gemini API extractor with bounded timeouts
│   └── extraction_manager.py # Unified orchestrator: dispatch, evidence validation, audit & care tasks
├── routes/
│   ├── extraction.py         # POST /api/visits/{id}/extract & GET /api/visits/{id}/clinical-record
│   └── pages.py              # GET /visit/{id}/extraction (UI preview screen)
└── templates/
    └── extraction_preview.html # Clinical preview screen adhering to docs/design/SKILL.md Part B
```

---

## 3. Detailed Implementation Steps

### Step 1: Config & Clinical Rules (`app/config.py` & `app/services/clinical_rules.py`)
- Add `GEMINI_MODEL: str = "gemini-2.5-flash"` to settings.
- Implement `ClinicalThresholds` class with configurable review boundaries:
  - Systolic BP: `[60, 240]` mmHg
  - Diastolic BP: `[40, 140]` mmHg
  - Pulse: `[40, 180]` bpm
  - SpO2: `[60.0, 100.0]` %
  - Temperature: `[93.0, 106.0]` °F
  - Blood Glucose: `[40.0, 600.0]` mg/dL
  - Respiratory Rate: `[8, 50]` breaths/min
- Implement evaluation functions:
  - `evaluate_vitals(vitals_dict) -> list[AmbiguityItem]`: flags extreme/implausible readings for review (without declaring in-bound readings "normal").
  - `check_missing_fields(vitals_dict, patient_conditions) -> list[str]`: checks required vitals.
  - `check_unit_ambiguities(vitals_dict, raw_units) -> list[AmbiguityItem]`: flags missing units.

### Step 2: Deterministic Fallback Engine (`app/services/fallback_extraction.py`)
- Implement comprehensive regex & rule parser:
  - Negation detection: handles *"no"*, *"nahi"*, *"nei"*, *"clean"*, *"nil"* and captures negated findings as observations.
  - Spoken correction detection: regex captures sequences like `"BP 140... 138 by 86"`, taking the latter.
  - Decimal parsing: captures floating-point temperatures (98.4), dosages (2.5mg), and SpO2.
  - Distinguishes `medications_administered` (on-site verbs) from `medication_instructions` (prescriptions, home guidance).
  - Substring evidence extraction: validates that every excerpt exists directly in the transcript.

### Step 3: Gemini Multilingual Extractor (`app/services/ai_extraction.py`)
- Call `google-genai` SDK using `gemini-2.5-flash` with bounded 15s timeout.
- Structured Pydantic JSON schema output enforcing fields, units, and evidence.
- Prompt specifically tuned for Indian home healthcare dialogue in Hindi, Bengali, and Hinglish.

### Step 4: Extraction Manager (`app/services/extraction_manager.py`)
- Enforces immutability: Rejects re-extraction of finalized visits.
- Manages revision increment: If visit has an existing `ClinicalRecord`, increment `record_revision`, reset `confirmed_by_nurse = False`, and `verification_status = "unverified"`.
- Validates all evidence excerpts against raw transcript text.
- Creates associated `CareTask` records for any pending follow-ups extracted from dialogue.

### Step 5: Extraction API Routes & UI Preview (`app/routes/extraction.py` & `app/templates/extraction_preview.html`)
- `POST /api/visits/{id}/extract`: triggers extraction and persists record.
- `GET /visit/{id}/extraction`: dedicated clinical review preview showing vitals, unit badges, evidence chips, flagged ambiguities in amber, and missing field warnings.

---

## 4. Verification & Testing Strategy
- Targeted Phase 3 test suite in `tests/test_phase3_extraction.py`:
  1. All 5 synthetic demo scenarios tested and verified.
  2. Unseen transcript variation tests (spoken corrections, decimals, negations).
  3. Evidence excerpt substring validation.
  4. Ambiguous unit flagging without silent assumptions.
  5. Immutability of finalized records & revision incrementing.
- Full regression suite (`pytest tests/`) executed once at phase completion.
- Zero-key Docker verification.
