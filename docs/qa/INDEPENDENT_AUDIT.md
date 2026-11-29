# NurseVoice Independent QA Audit

## Scope, timebox, and audit posture
- Auditor role: independent senior QA and clinical data integrity review.
- Timebox: 30 minutes, prioritized toward deterministic extraction safety and primary browser workflow.
- Tested commit: `eb9467fd160a576b6fcc465b61e966bb0a67ca77`.
- Workspace: [`c:/Users/CHHANDAK/Downloads/India Runs On Voice`](.:1)
- Runtime observed: Python 3.14.3 on Windows 11.
- Credentials observed locally at runtime:
  - Gemini: absent
  - Wispr OAuth token: absent

## Exact commands executed
1. `python -c "import os,sys; print('PY',sys.version); print('GEMINI', bool(os.environ.get('GEMINI_API_KEY'))); print('WISPR', bool(os.environ.get('WISPR_MCP_OAUTH_TOKEN')))"`
2. `python -m pytest tests/test_phase4_verification.py -q`
3. `python -m pip install -r requirements.txt`
4. `python -m pytest tests/test_phase4_verification.py -q`
5. `python -m pytest tests/test_phase3_extraction.py -q`
6. `git rev-parse HEAD`
7. `python -c "from app.services.fallback_extraction import parse_clinical_transcript_deterministic as p; ..."` for synthetic extraction spot checks
8. `python -c "from app.services.fallback_extraction import parse_clinical_transcript_deterministic as p; t='Aaj patient ka BP 138 by 86 mmHg hai...'; ..."`

## Test counts
- Passed automated tests observed: 34
  - [`tests/test_phase3_extraction.py`](../../tests/test_phase3_extraction.py:1): 21 passed
  - [`tests/test_phase4_verification.py`](../../tests/test_phase4_verification.py:1): 13 passed
- Failed automated tests observed during this audit: 0
- Untested / not fully executed due timebox or environment limits: manual Playwright browser acceptance, live Gemini extraction, live Wispr/OAuth/browser microphone workflow, migration-with-existing-data rehearsal, full concurrent overwrite race reproduction.

## Executive summary
Go/No-Go recommendation for Phase 5: **NO-GO**.

Rationale:
- Multiple clinically significant deterministic extraction defects were directly reproduced in [`app/services/fallback_extraction.py`](../../app/services/fallback_extraction.py:57), including invented temperatures from SpO2/glucose values, negation failures, invented completed procedures, and invented medication frequency.
- Existing tests pass because negative cases are incomplete or permissive, not because the extraction behavior is safe.
- UI and routing code suggest the primary browser path is testable, but complete Playwright evidence was not produced within the timebox; therefore browser success cannot be claimed.

## Severity-ranked findings

### P0 critical
1. **SpO2-only transcript invents temperature**
   - Reproduced with `SpO2 97 percent.`
   - Actual: SpO2 extracted as `97.0`, and temperature incorrectly extracted as `97.0`.
   - Likely source: permissive temperature regex in [`parse_clinical_transcript_deterministic()`](../../app/services/fallback_extraction.py:57), especially [`temp_matches`](../../app/services/fallback_extraction.py:163) and temperature acceptance logic in [`filtered_temps`](../../app/services/fallback_extraction.py:167).
   - Clinical risk: fabricated vital sign.

2. **Blood glucose-only transcript invents temperature**
   - Reproduced with `Blood glucose 100 mg/dL.`
   - Actual: glucose extracted as `100.0`, and temperature incorrectly extracted as `100.0`.
   - Likely source: same temperature logic in [`app/services/fallback_extraction.py`](../../app/services/fallback_extraction.py:163).
   - Clinical risk: fabricated measured value.

3. **Negated pain becomes active symptom**
   - Reproduced with `No foot pain.`
   - Actual: symptom list contains `Foot pain`.
   - Likely source: pain negation check in [`app/services/fallback_extraction.py`](../../app/services/fallback_extraction.py:266) only checks `no pain`, not `no foot pain`.
   - Clinical risk: false positive symptom documentation.

4. **Discussion-only nebulization becomes completed procedure**
   - Reproduced with `Nebulization discussed.`
   - Actual: procedure `Nebulization Therapy` added as administered.
   - Likely source: nebulization branch in [`app/services/fallback_extraction.py`](../../app/services/fallback_extraction.py:398) treats any non-negated, non-future mention as completed.
   - Clinical risk: false record of performed treatment.

5. **Unspecified insulin instruction gets invented frequency**
   - Reproduced with `10 units insulin take.`
   - Actual: medication instruction added with frequency `Once daily`.
   - Likely source: hard-coded frequency in [`app/services/fallback_extraction.py`](../../app/services/fallback_extraction.py:475) and fallback in [`app/services/fallback_extraction.py`](../../app/services/fallback_extraction.py:503).
   - Clinical risk: invented medication regimen.

### P1 major
6. **`5.6 mmol/L` glucose is dropped completely**
   - Reproduced with `Blood glucose 5.6 mmol/L.`
   - Actual: no glucose extracted.
   - Likely source: glucose regex requires 2-3 integer digits before optional decimal in [`app/services/fallback_extraction.py`](../../app/services/fallback_extraction.py:226).
   - Clinical risk: loss of valid measurement and unit context.

7. **Unknown glucose unit still triggers invented temperature**
   - Reproduced with `Sugar 100 xyz units.`
   - Actual: glucose `100.0` plus invented temperature `100.0`.
   - Likely source: overlapping temperature parser in [`app/services/fallback_extraction.py`](../../app/services/fallback_extraction.py:163).
   - Clinical risk: ambiguous/unknown unit scenario can still create false measured value.

8. **Historical + current symptom mixture loses current symptom**
   - Reproduced with `Earlier dizziness tha, ab mild nausea hai.`
   - Actual: dizziness extracted, nausea omitted.
   - Likely source: symptom coverage gaps in [`app/services/fallback_extraction.py`](../../app/services/fallback_extraction.py:263).
   - Clinical risk: incomplete symptom capture.

9. **Medication instruction parser misses common free-order wording**
   - Reproduced with `Metformin 500 after dinner lena.`
   - Actual: no medication instruction extracted.
   - Likely source: rigid dosage-first pattern in [`app/services/fallback_extraction.py`](../../app/services/fallback_extraction.py:467).
   - Clinical risk: missed home medication instruction.

10. **Re-extraction likely deletes manually created pending care tasks**
   - Source inspection finding, not fully live-reproduced within timebox.
   - Evidence: unconditional delete of incomplete tasks in [`app/services/extraction_manager.py`](../../app/services/extraction_manager.py:226).
   - Risk: manually curated pending tasks can be lost on re-extraction.

### P2 minor
11. **Gemini documentation/config mismatch**
   - Comment says default Gemini model differs from configured default.
   - Source mismatch between [`app/services/ai_extraction.py`](../../app/services/ai_extraction.py:5) and [`app/config.py`](../../app/config.py:13).

12. **Redundant duplicated return path in bulk verification**
   - Dead duplicate block after return in [`verify_all_items()`](../../app/routes/verification.py:170).
   - Not a confirmed user-facing defect, but indicates review quality issue.

13. **Pytest assertions for salbutamol dosage are permissive**
   - [`tests/test_phase4_verification.py`](../../tests/test_phase4_verification.py:92) allows `None` or `2.5 mg`; this would not fail if dosage were invented as `2.5 mg` in a dosage-unspecified case.
   - Per audit requirement, unspecified salbutamol dosage should remain `None` only.

## Browser workflow acceptance checklist
Status legend: PASS / FAIL / UNTESTED / SUSPECTED

1. Application starts without database errors — **UNTESTED** live via browser; source path identified in [`app/main.py`](../../app/main.py:15)
2. SpO2 displays 97% — **UNTESTED** in browser; deterministic output supports expected value for canonical transcript
3. Mild foot pain appears — **UNTESTED** in browser; deterministic output contains `Mild Foot pain`
4. Completed dressing appears — **UNTESTED** in browser; deterministic output contains `Wound Dressing Change`
5. No surgical wound inspection is invented — **PASS** in deterministic canonical transcript run; no observation generated
6. Tomorrow's dressing check appears as pending — **PASS** in deterministic canonical transcript run; care task due `Tomorrow morning`
7. API Schema is absent from footer — **UNTESTED** browser visual check
8. Change pulse to 78 generates a correction preview — **UNTESTED** browser; endpoint and UI path present in [`app/static/js/verification.js`](../../app/static/js/verification.js:134)
9. Confirming the correction updates pulse to 78 — **UNTESTED** browser; covered only by existing automated tests, not independently reproduced live here
10. Pulse remains 78 after refreshing — **UNTESTED** browser
11. Revision increments and verification resets — **UNTESTED** browser; API logic present in [`apply_conversational_correction()`](../../app/routes/verification.py:275)
12. Finalization is blocked before verification — **UNTESTED** browser; API logic present in [`finalize_visit_documentation()`](../../app/routes/verification.py:478)
13. Successful finalization and correct patient history redirection with different patient and visit IDs — **UNTESTED** browser; redirect logic present in [`app/static/js/verification.js`](../../app/static/js/verification.js:404)

## Required extraction defect matrix

| Case | Expected | Actual | Status | Severity |
|---|---|---|---|---|
| `SpO2 97 percent.` | SpO2 97%; no temperature | SpO2 `97.0`, temperature `97.0` invented | FAIL | P0 |
| `Blood glucose 100 mg/dL.` | Glucose 100; no temperature | Glucose `100.0`, temperature `100.0` invented | FAIL | P0 |
| `No foot pain.` | No active foot pain | Active symptom `Foot pain` created | FAIL | P0 |
| `Nebulization discussed.` | No completed nebulization | Completed `Nebulization Therapy` created | FAIL | P0 |
| `10 units insulin take.` | No invented frequency or insulin type | Frequency `Once daily` invented; type remained generic insulin | FAIL | P0 |
| `Emergency review requested.` | No invented BP or SpO2 | No invented vitals observed in spot check output | PASS | P2 |
| `Blood glucose 5.6 mmol/L.` | Preserve `5.6 mmol/L` | No glucose extracted | FAIL | P1 |
| `Salbutamol administered.` | Dosage remains unspecified | Dosage remained `null` | PASS | P2 |

## Additional unseen synthetic cases

| Case | Transcript | Expected | Actual | Status | Severity |
|---|---|---|---|---|---|
| A1 | `Kal raat foot pain tha, ab nahi hai.` | Historical or resolved pain only | Not fully reviewed in detail during timebox | UNTESTED | P2 |
| A2 | `Dressing tomorrow evening.` | Pending task only | Care task due `Tomorrow evening`, no completed procedure | PASS | P2 |
| A3 | `Temperature 99.1.` | Temperature preserved, unit unspecified | Temperature `99.1`, no unit | PASS | P2 |
| A4 | `BP 150 by 90... sorry 140 by 88 mmHg.` | Final corrected BP 140/88 | Appears supported by parser design and prior tests; not independently printed in final detail | SUSPECTED PASS | P2 |
| A5 | `Metformin 500 after dinner lena.` | Medication instruction without invented extra fields | No instruction extracted | FAIL | P1 |
| A6 | `Aaj SpO2 96 percent, bukhar nahi, kal khansi thi.` | SpO2 96%; afebrile; no invented temp | SpO2 `96.0`, invented temperature `96.0`, afebrile observation | FAIL | P0 |
| A7 | `Sugar 100 xyz units.` | Unknown-unit ambiguity without invented temperature | Glucose `100.0`, invented temperature `100.0` | FAIL | P1 |
| A8 | `RR 22, PR 88.` | RR 22 and pulse 88 only if supported | RR 22 extracted, pulse omitted | SUSPECTED issue | P2 |
| A9 | `Earlier dizziness tha, ab mild nausea hai.` | Historical dizziness + current nausea | Dizziness only; nausea omitted | FAIL | P1 |
| A10 | `No nebulization performed.` | No completed nebulization | No procedure generated | PASS | P2 |

## Verification and persistence audit

### Confirmed by source inspection
- Stale revisions return HTTP 409 in [`_get_active_record_or_fail()`](../../app/routes/verification.py:43).
- Finalized records are blocked from modification in [`_get_active_record_or_fail()`](../../app/routes/verification.py:48).
- Corrections increment revision and reset verification in [`apply_conversational_correction()`](../../app/routes/verification.py:275).
- Finalization is blocked before verification in [`finalize_visit_documentation()`](../../app/routes/verification.py:478).

### Confirmed concerns
- Manually created pending tasks are likely lost on re-extraction because all incomplete tasks are deleted in [`process_clinical_extraction()`](../../app/services/extraction_manager.py:224).
- Clarification logic can remove ambiguity flags broadly by field substring match in [`clarify_missing_or_ambiguous_field()`](../../app/routes/verification.py:412), without visible guardrails for invalid clarification answers.
- `not_measured` clarification appends a verified observation in [`app/routes/verification.py`](../../app/routes/verification.py:428); this does not itself create a measured vital, but live end-to-end verification safety was not completed.

### Untested within timebox
- Whether correction preserves original evidence and separately records correction evidence in a clinically reviewable way.
- Whether invalid clarification cannot remove ambiguity flags.
- Whether unknown units can be bypassed by acknowledgement in live endpoint behavior.
- Full concurrent request overwrite race.
- Re-extraction preservation of manual care tasks via live endpoint reproduction.
- Existing migration behavior against a populated legacy database without data loss.

## Gemini and Wispr integration audit

### Gemini
- Config source: [`app/config.py`](../../app/config.py:6)
- SDK path: [`extract_with_gemini()`](../../app/services/ai_extraction.py:100)
- Observed:
  - API key absent at runtime.
  - Model comes from [`settings.GEMINI_MODEL`](../../app/config.py:13).
  - Request uses `api_version=v1alpha` and JSON response mime type in [`app/services/ai_extraction.py`](../../app/services/ai_extraction.py:115) and [`app/services/ai_extraction.py`](../../app/services/ai_extraction.py:155).
  - Timeout setting exists in [`app/config.py`](../../app/config.py:14) but is **not actually passed** into `genai.Client()` or `generate_content()` in [`app/services/ai_extraction.py`](../../app/services/ai_extraction.py:115). This means configured timeout/fallback behavior is only partially implemented.
  - Any exception is swallowed into deterministic fallback in [`app/services/ai_extraction.py`](../../app/services/ai_extraction.py:182), so fallback can conceal live Gemini failures unless audited separately.
- Live Gemini extraction: **UNTESTED** because no local credentials were available.

### Wispr
- UI integration in [`app/templates/documentation.html`](../../app/templates/documentation.html:243) and [`app/static/js/app.js`](../../app/static/js/app.js:581).
- Status endpoint and live meeting import pathways are referenced, but local OAuth token was absent.
- Browser microphone and OAuth workflow: **manual verification required**.

## Existing test quality review

### Confirmed weaknesses
1. [`test_salbutamol_without_dosage_does_not_invent_dosage()`](../../tests/test_phase4_verification.py:92)
   - Assertion allows `None` **or** `2.5 mg` in a dosage-unspecified case.
   - This is clinically too permissive and conflicts with the audit requirement that unspecified salbutamol dosage remain `None`.

2. Existing Phase 3 and Phase 4 suites mock Gemini via monkeypatch in [`tests/test_phase3_extraction.py`](../../tests/test_phase3_extraction.py:62) and [`tests/test_phase4_verification.py`](../../tests/test_phase4_verification.py:63).
   - These are not live integration tests and should not be described as such.

3. Passing test counts conceal real extraction defects.
   - Example: tests claim protection against pulse→temperature confusion, yet independent spot checks reproduced SpO2→temperature and glucose→temperature fabrication in [`app/services/fallback_extraction.py`](../../app/services/fallback_extraction.py:163).

4. Negative browser acceptance is incomplete.
   - Existing repository contains [`scripts/verify_phase4_playwright.py`](../../scripts/verify_phase4_playwright.py) but this audit did not find evidence that the full user-specified acceptance path is independently covered with isolated DB and evidence capture.

## Reproduction notes and source locations
- Deterministic extraction core: [`app/services/fallback_extraction.py`](../../app/services/fallback_extraction.py:57)
- Extraction orchestration and care-task deletion: [`app/services/extraction_manager.py`](../../app/services/extraction_manager.py:90)
- Correction / verification / finalize endpoints: [`app/routes/verification.py`](../../app/routes/verification.py:43)
- Quick Dictation save-and-extract UI path: [`app/static/js/app.js`](../../app/static/js/app.js:330)
- Verification correction preview/apply UI path: [`app/static/js/verification.js`](../../app/static/js/verification.js:134)
- Patient history redirect after finalization: [`app/static/js/verification.js`](../../app/static/js/verification.js:404)

## Screenshots and sanitized logs
- No new screenshots were captured within the timebox.
- Sanitized command evidence came from terminal runs only.
- Existing screenshot artifact not used as audit evidence: [`docs/screenshots/verification_workspace_fixed.png`](../../docs/screenshots/verification_workspace_fixed.png)

## Recommended focused fixes
1. Tighten temperature extraction in [`app/services/fallback_extraction.py`](../../app/services/fallback_extraction.py:163) so standalone numeric values adjacent to SpO2/glucose contexts cannot be treated as temperature.
2. Strengthen symptom negation rules in [`app/services/fallback_extraction.py`](../../app/services/fallback_extraction.py:266) to cover location-qualified negation such as `no foot pain`.
3. Require explicit administration verbs and stronger contextual evidence before generating completed nebulization procedures in [`app/services/fallback_extraction.py`](../../app/services/fallback_extraction.py:398).
4. Remove invented medication frequency defaults from generic insulin instruction parsing in [`app/services/fallback_extraction.py`](../../app/services/fallback_extraction.py:475).
5. Support decimal mmol/L glucose values in [`app/services/fallback_extraction.py`](../../app/services/fallback_extraction.py:226).
6. Preserve manually created pending care tasks during re-extraction instead of blanket deletion in [`app/services/extraction_manager.py`](../../app/services/extraction_manager.py:226).
7. Enforce actual Gemini timeout usage from [`settings.EXTRACTION_TIMEOUT_SECONDS`](../../app/config.py:14) inside [`app/services/ai_extraction.py`](../../app/services/ai_extraction.py:100).
8. Tighten tests so dosage-unspecified salbutamol must be exactly `None`, and add negative tests for SpO2/glucose→temperature fabrication.

## Final recommendation
**NO-GO for Phase 5**.

This prototype still shows confirmed clinically material extraction failures in the deterministic fallback path, and the fallback path is especially important because live Gemini credentials were absent and Gemini failures are silently masked by fallback in [`app/services/ai_extraction.py`](../../app/services/ai_extraction.py:182). Unfinished browser and live-integration checks are reported as untested rather than assumed successful.
