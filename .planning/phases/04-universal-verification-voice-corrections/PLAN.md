# Phase 4 Plan: Universal Clinical Verification & Conversational Voice Corrections (Revised)

**Phase:** Phase 4 — Universal Clinical Verification & Conversational Voice Corrections  
**Status:** In Progress / Revised  
**Key Guardrails:** Strict human verification gate, zero unverified or stale finalizations, mandatory `expected_revision` check (HTTP 409 for concurrency conflicts), conversational voice correction with interactive preview, clarification dialogue endpoint, exact evidence traceability, and text-to-speech feedback.

---

## 1. Targeted Scope & Mandatory Corrections

### A. Phase 3 Remediation Refinements
1. **Zero Hardcoded Clinical Facts:**
   - Remove any remaining hardcoded dosages (e.g. Salbutamol without dosage must remain `dosage=None`, not `"2.5 mg"`).
   - Unspecified insulin must remain `name="Insulin"`, never assumed to be `"Lantus"`.
   - Distinguish administered medication from patient self-care instructions strictly from explicit verbs; never infer the category.
2. **Pulse vs Temperature Disambiguation:**
   - Prevent pulse readings (e.g., *"Pulse is 98 bpm"*, *"Pulse 98"*) from erroneously matching temperature regexes. Require temperature keywords (*"temp"*, *"temperature"*, *"bukhar"*, *"jor"*) or explicit scales (°F/°C) when near numbers, and disallow trailing *"bpm"*.
3. **Advanced Clinical NLP Safeguards:**
   - Negation: *"No chest tightness"*, *"bukhar nahi"*, *"no fever"*, *"no nebulization performed"* must not produce active symptoms or completed procedures.
   - Planned tasks: *"Dressing planned tomorrow"* or *"catheter change scheduled"* must become follow-up care tasks, never completed procedures.
4. **Preserve Celsius & Extremes Through Schemas:**
   - Ensure Pydantic schemas allow Celsius values without out-of-range rejections, and preserve raw readings (e.g., BP 270/150, 38.5°C) across the entire API lifecycle.
5. **Exact Evidence Substring & Segment Verification:**
   - Validate speaker labels and timestamps against actual transcript segments. Unsupported facts must be flagged or stripped.
6. **Bounded Gemini Timeout & Anonymization:**
   - Hard bounded client timeout (15s); strip PII (names, phone, addresses) from prompts; transcripts treated as untrusted; no sensitive transcript text in application logs.

### B. Verification & Conversational Corrections
1. **Atomic Revision Checks (`expected_revision`):**
   - Every modification, verification, clarification, and finalization endpoint requires `expected_revision`.
   - If `payload.expected_revision != record.record_revision`, return HTTP `409 Conflict`.
2. **Verification Invalidation:**
   - Modifying any clinical fact immediately resets `verification_status = "unverified"`, sets `confirmed_by_nurse = False`, and resets all item-level `verified = False` flags.
3. **Finalized Record Immutability:**
   - All mutation endpoints (`/verify-item`, `/verify-all`, `/correct/apply`, `/clarify`, `/finalize`) return HTTP `409 Conflict` if `visit.status == "finalized"`.
4. **Step-by-Step Clarification Endpoint:**
   - `POST /api/visits/{id}/clarify`: Prompts for one missing field or flagged ambiguity at a time.
   - Accepts either a clinical value or an explicit `"Not Measured"` / `"Not Assessed"` response with clinical rationale.
5. **Interactive Preview for Voice Corrections:**
   - `POST /api/visits/{id}/correct/preview`: Parses conversational voice/text command, shows diff (current vs proposed), and validates against plausibility rules. Rejects ambiguous or unsupported commands with an explanatory error *without* mutating the record.
   - `POST /api/visits/{id}/correct/apply`: Confirms and applies the previewed change with `expected_revision`.
6. **Multilingual Parser Coverage:**
   - English, Hindi, Hinglish, Bengali, and Bengali-English (e.g., *"Pulse 76 korun"*, *"Blood pressure 130 by 84 likhun"*, *"Sugar change karke 140 fasting karo"*).
7. **Comprehensive Item Verification:**
   - Extends verification to care tasks, nursing observations, and medication administration records.
8. **Preservation of Dual Evidence:**
   - Preserves original transcript excerpts in `field_evidence` and records nurse correction statements in `AuditLog.details` and record history.
9. **Ambiguity Resolution vs Extreme Values:**
   - Bulk verification cannot bypass unresolved ambiguities. Clinicians must explicitly acknowledge genuinely extreme readings (e.g., *"Acknowledged extreme BP 270/150"*) to verify without mutating the measurement.
10. **Affirmative Revision Confirmation:**
    - Finalization requires affirmative confirmation of the current revision (`expected_revision == record.record_revision`).

### C. Visual Design & UI System
1. **Design System Adherence:**
   - Follow `docs/design/SKILL.md` Part B: Geist typography, Phosphor icons, subtle 1px borders, smooth light background (`#F8FAFC`), Navy/Teal palette.
   - Remove internal jargon, "Clinical API" navigation, and misleading "Secure Session" claims from nurse-facing screens.
2. **Vitals Grid Composition:**
   - Balanced 3-column, 2-row desktop grid for the 6 core vitals (BP, Pulse, SpO2, Temperature, Glucose, Respiratory Rate).
3. **Patient Context Header:**
   - Prominently display patient name, UID, age, gender, and red alert badges for known allergies.
4. **Voice Correction UI:**
   - Prominent microphone interface with clear states: `Idle`, `Listening`, `Processing`, `Correction Preview Diff`, and `Confirmed`.
   - Expandable transcript evidence drawer and subtle progress indicators (e.g., "4 of 6 vitals verified").
5. **Accessibility & Responsive Layout:**
   - Ensure 390px mobile responsiveness without horizontal scrolling.
   - Transparent disclaimer: browser speech recognition requires network connectivity and is not 100% offline. Support Wispr Flow desktop dictation and keyboard text fallback.

---

## 2. API Specifications

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/visit/{id}/verify` | Render verification interface (`verification.html`) |
| `POST` | `/api/visits/{id}/verify-item` | Verify individual vital/item with `expected_revision` |
| `POST` | `/api/visits/{id}/verify-all` | Verify all items (requires all ambiguities resolved or acknowledged) |
| `POST` | `/api/visits/{id}/correct/preview` | Preview parsed voice/text correction diff without mutating record |
| `POST` | `/api/visits/{id}/correct/apply` | Apply previewed correction with `expected_revision`, resets verification, rev++ |
| `POST` | `/api/visits/{id}/clarify` | Submit answer for single ambiguity/missing field or "Not Measured" |
| `POST` | `/api/visits/{id}/finalize` | Enforce verification gate and affirmative revision confirmation |

---

## 3. Implementation Sequence

### Step 1: Update Planning & Documentation
- Update `STATE.md` to note Phase 3 is conditionally accepted pending remediation tests.

### Step 2: Remediate Phase 3 Extraction & Clinical Rules
- Fix `app/services/fallback_extraction.py`:
  - Disambiguate pulse vs temperature: ensure numbers following *"pulse"* or preceding *"bpm"* are never matched as temperature.
  - Remove dosage fallback for Salbutamol (leave as `None` if unspecified).
  - Unspecified insulin remains `"Insulin"`, not `"Lantus"`.
  - Fix negation for chest tightness and nebulization.
- Update `app/services/clinical_rules.py` and `app/schemas/clinical.py` to allow extreme readings and Celsius values through Pydantic without truncation.

### Step 3: Implement Conversational Correction & Clarification Services
- Create `app/services/correction_parser.py`:
  - Multi-intent parsing in English, Hindi, Hinglish, Bengali, and Bengali-English.
  - Return preview diffs and confidence scores. Reject ambiguous commands with actionable explanations.
- Create `app/schemas/verification.py` with `expected_revision` fields.

### Step 4: Build Verification API Routes (`app/routes/verification.py`)
- Implement `verify-item`, `verify-all`, `correct/preview`, `correct/apply`, `clarify`, and `finalize`.
- Enforce atomic `expected_revision` validation (HTTP 409) and finalized record immutability (HTTP 409).
- Register router in `app/main.py`.

### Step 5: Build Verification Frontend & Audio Feedback
- Build `app/templates/verification.html` adhering to `SKILL.md` Part B:
  - 3-column, 2-row vitals grid.
  - Prominent voice correction interface with diff preview.
  - Clarification drawer for missing fields / ambiguities.
  - SpeechSynthesis integration for speaking alerts.
- Create `app/static/js/verification.js`.
- Clean up navigation: remove "Clinical API" and misleading "Secure Session" text.

### Step 6: Author Comprehensive Regression & Safety Tests
- Create `tests/test_phase4_verification.py` verifying all 12 regression cases:
  1. Pulse 98 bpm does not produce temperature 98.
  2. Salbutamol without dosage does not produce invented dosage.
  3. Dressing planned tomorrow does not become completed procedure.
  4. No chest tightness does not become active symptom.
  5. Unspecified insulin does not become Lantus.
  6. No nebulization performed does not become completed procedure.
  7. Celsius and extreme readings survive API lifecycle.
  8. Stale revision requests return HTTP 409.
  9. Unresolved ambiguities prevent finalization.
  10. Finalized records reject modifications (HTTP 409).
  11. Ambiguous voice commands do not mutate record.
  12. Bulk verification reflects current revision and clears only resolved items.

### Step 7: Full Test Suite & Docker Verification
- Run complete test suite (`pytest tests/`).
- Verify zero-key Docker build and startup.
