# Phase 5 outcome — patient history, SBAR and clinical PDF

**Status** — Ready for independent code review, 2026-11-30. Phase 6 remains pending.

## Clinical behavior

History, deterministic SBAR and ReportLab use the same six-measurement projection. It preserves recorded units and glucose context and distinguishes measured, unverified, explicitly unmeasured and absent values. Handovers require finalized, nurse-confirmed records and verified clinical items. Longitudinal output covers up to five recent eligible visits, groups comparable readings by unit and context, and dates historical symptoms.

The PDF endpoint generates SBAR in the request session. The navy and teal A4 design retains the 3 × 2 vital grid, explicit allergy status, clinical findings, medication administration and instructions, procedures and documented tasks. The report separates export time from the persisted finalization event. Missing historical event times display as unavailable. A task update changes the current checklist independently of its state in the finalized encounter.

Transcript replacement through either import path invalidates the extraction and pending preview. Verification requires a fresh extraction. Corrections retain unrelated flags and store nurse evidence separately. SQLite visit-write serialization precedes mutable-state checks. Two independent sessions applying the same correction revision produced one success and one stale-revision conflict.

## Interfaces

- Single-visit and patient handovers use the existing handover routes. PDF export remains at `GET /api/visits/{visit_id}/pdf`.
- `GET /api/patients/{patient_id}/history-data` returns dated encounters and eligible measurement rows.
- `PUT /api/patients/{patient_id}/visits/{visit_id}/care-tasks/{task_id}/completion` accepts an explicit `is_completed` boolean. Matching retries leave the audit log unchanged. The finalized-history workspace records the interface as actor because it has no authenticated user identity.

## Acceptance evidence

| Check | Observed result |
| --- | --- |
| First focused run | Eight pre-existing Phase 5 tests passed. The new regression failed because an unmeasured vital inflated the count from five to six. |
| Windows offline suite | 127 passed, one live test deselected |
| Python 3.11 | 54 application, script and test files grammar-checked. The rebuilt Python 3.11.18 image compiled the sources and passed all 127 offline tests with one deselected. |
| Docker Compose | Separate local review project, empty credentials and container-local synthetic SQLite. Healthy service. Health, patient history, SBAR and PDF requests returned HTTP 200. Downloaded PDF text contained the documented medication. |
| Chromium | Passed dashboard navigation, multiple finalized encounters, patient isolation, draft resume, expandable records, both handovers, clipboard text, speech input, task counter and persistence, PDF download and text extraction. Desktop 1280px and mobile 390px. No monitored browser or network errors. |
| PDF | One-page short synthetic encounter. A 90-observation regression covered multipage numbering, preserved special characters and exclusion of unverified text. |

Run `python -m pip install -r requirements.txt -r requirements-qa.txt` in a development environment. Use `python -m pytest tests/ -q` for offline regression. With Chromium installed for Playwright, run `python scripts/verify_phase5_playwright.py` to regenerate the sample and screenshots using a disposable database.

[Sample PDF](../../../docs/sample_clinical_visit_summary.pdf) · [Desktop history](../../../docs/screenshots/phase5_patient_history.png) · [Mobile history](../../../docs/screenshots/phase5_patient_history_mobile.png)

The acceptance fixtures are synthetic. Speech checks inspect the utterance text. Live Gemini, Wispr, audible playback, clinical validation and high-load concurrency were outside this review.
