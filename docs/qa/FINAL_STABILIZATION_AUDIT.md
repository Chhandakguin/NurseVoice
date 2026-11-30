# NurseVoice WP4 Final Stabilization Audit

## Scope, commit, and audit posture
- Audited commit: `c88a3a2`.
- Audit baseline: [`docs/qa/INDEPENDENT_AUDIT.md`](docs/qa/INDEPENDENT_AUDIT.md).
- Timebox honored: approximately 20 minutes, prioritized toward the canonical browser workflow and clinical record integrity.
- Constraint honored: no application source code changes; isolated synthetic data only.
- Runtime observed: Python 3.14.3 on Windows 11.
- Credentials observed locally at runtime:
  - Gemini: absent
  - Wispr OAuth token: absent

## Exact commands executed
1. `python -c "import sys; print(sys.version)" && python -c "import importlib.util; print('playwright', bool(importlib.util.find_spec('playwright'))); print('uvicorn', bool(importlib.util.find_spec('uvicorn'))); print('fastapi', bool(importlib.util.find_spec('fastapi'))); print('sqlalchemy', bool(importlib.util.find_spec('sqlalchemy')))"`
2. `python -m playwright install chromium`
3. `python scripts/verify_phase4_playwright.py`
4. `python -m pytest tests/test_phase4_verification.py -q`
5. `python -c "from app.services.fallback_extraction import parse_clinical_transcript_deterministic as p; import json; cases=['Pulse 82 bpm yesterday.','Appointment 12/30.','No fever for 38 days.','Sharp foot pain.','Dressing completed. Ointment discussed.','SpO2 97 percent.','Blood glucose 100 mg/dL.','No foot pain.','Nebulization discussed.','10 units insulin take.','Blood glucose 5.6 mmol/L.']; [print('CASE:', t) or print(json.dumps(p(t), ensure_ascii=False, default=str)) or print('---') for t in cases]"`
6. `python -c "from app.services.correction_parser import parse_conversational_correction as p; rec={'pulse':82,'systolic_bp':138,'diastolic_bp':86,'spo2':97.0,'temperature':98.4,'blood_glucose':None,'respiratory_rate':None}; cmds=['Change pulse to 78','Remove foot pain','Add metformin 500 after dinner','Change randomfield to 5']; [print('CMD:', c) or print(p(c, rec)) or print('---') for c in cmds]"`
7. `python -m pytest tests/test_phase3_extraction.py -q`
8. `python -c "from app.database import SessionLocal; from app.models.visit import Visit; from app.models.clinical_record import ClinicalRecord; from app.models.care_task import CareTask; db=SessionLocal(); visits=db.query(Visit).order_by(Visit.id.desc()).limit(5).all(); print([(v.id,v.status,v.patient_id) for v in visits]); recs=db.query(ClinicalRecord).order_by(ClinicalRecord.id.desc()).limit(5).all(); print([(r.visit_id,r.record_revision,r.verification_status,r.pulse,r.flagged_ambiguities,r.correction_evidence) for r in recs]); tasks=db.query(CareTask).order_by(CareTask.id.desc()).limit(5).all(); print([(t.visit_id,t.description,t.is_verified,t.is_completed) for t in tasks]); db.close()"`
9. `python -c "from app.main import app; from fastapi.testclient import TestClient; from app.database import SessionLocal; db=SessionLocal(); visit_id=10; client=TestClient(app); r=client.post(f'/api/visits/{visit_id}/correct/apply', json={'expected_revision':1,'command_text':'Change pulse to 78','preview_confirmed':True}); print('apply', r.status_code, r.json()); r2=client.post(f'/api/visits/{visit_id}/verify-item', json={'expected_revision':2,'item_category':'care_task','item_key':'Dressing check'}); print('verify_task', r2.status_code, r2.json()); r3=client.post(f'/api/visits/{visit_id}/clarify', json={'expected_revision':2,'field':'random_fake_field','value':'123'}); print('clarify_invalid', r3.status_code, r3.json()); r4=client.post(f'/api/visits/{visit_id}/clarify', json={'expected_revision':3,'field':'blood_glucose','not_measured':True,'clinical_rationale':'Patient refused test'}); print('clarify_nm', r4.status_code, r4.json()); r5=client.post(f'/api/visits/{visit_id}/finalize', json={'expected_revision':4}); print('finalize', r5.status_code, r5.json()); client.close(); from app.models.clinical_record import ClinicalRecord; from app.models.care_task import CareTask; rec=db.query(ClinicalRecord).filter(ClinicalRecord.visit_id==visit_id).first(); task=db.query(CareTask).filter(CareTask.visit_id==visit_id).first(); print('state', rec.record_revision, rec.pulse, rec.correction_evidence, rec.observations, task.is_verified, task.is_completed); db.close()"`
10. `python -c "from app.main import app; from fastapi.testclient import TestClient; client=TestClient(app); r=client.post('/api/visits/10/care-tasks/1/complete'); print(r.status_code); print(r.text); client.close()"`
11. `python -c "from sqlalchemy import create_engine; from sqlalchemy.orm import sessionmaker; from sqlalchemy.pool import StaticPool; from app.database import Base; from app.models.patient import Patient; from app.models.visit import Visit; from app.models.transcript import Transcript; from app.services.extraction_manager import process_clinical_extraction; import app.services.extraction_manager as em; engine=create_engine('sqlite:///:memory:', connect_args={'check_same_thread': False}, poolclass=StaticPool); Session=sessionmaker(autocommit=False, autoflush=False, bind=engine); Base.metadata.create_all(bind=engine); em.extract_with_gemini=lambda raw_text, patient_context=None: None; s1=Session(); p=Patient(patient_uid='CONCUR', name='Concurrent', age=50, gender='Male', conditions=[], allergies=['None Known']); s1.add(p); s1.commit(); s1.refresh(p); v=Visit(patient_id=p.id, nurse_name='Auditor', mode='quick_dictation', consent_status='not_applicable', status='draft'); s1.add(v); s1.commit(); s1.refresh(v); tx=Transcript(visit_id=v.id, raw_text='Pulse 80 bpm.', source='synthetic'); s1.add(tx); s1.commit(); process_clinical_extraction(v.id, s1); s1.commit(); s2=Session(); from app.models.clinical_record import ClinicalRecord; r1=s1.query(ClinicalRecord).filter_by(visit_id=v.id).first(); r2=s2.query(ClinicalRecord).filter_by(visit_id=v.id).first(); print('initial', r1.record_revision, r1.pulse, r2.record_revision, r2.pulse); r1.pulse=81; s1.commit(); print('after_s1', s1.query(ClinicalRecord).filter_by(visit_id=v.id).first().pulse, s1.query(ClinicalRecord).filter_by(visit_id=v.id).first().record_revision); r2.pulse=79; s2.commit(); fresh=s1.query(ClinicalRecord).filter_by(visit_id=v.id).first(); print('after_s2', fresh.pulse, fresh.record_revision); s1.close(); s2.close()"`
12. `python -c "from app.main import app; from fastapi.testclient import TestClient; from app.database import SessionLocal; from app.models.visit import Visit; from app.models.patient import Patient; from app.models.transcript import Transcript; from app.services.extraction_manager import process_clinical_extraction; import app.services.extraction_manager as em; db=SessionLocal(); em.extract_with_gemini=lambda raw_text, patient_context=None: None; p=Patient(patient_uid='VERIFY-REPL', name='Verify Replace', age=55, gender='Female', conditions=[], allergies=['None Known']); db.add(p); db.commit(); db.refresh(p); v=Visit(patient_id=p.id, nurse_name='Auditor', mode='quick_dictation', consent_status='not_applicable', status='draft'); db.add(v); db.commit(); db.refresh(v); tx=Transcript(visit_id=v.id, raw_text='Pulse 80 bpm.', source='synthetic'); db.add(tx); db.commit(); rec=process_clinical_extraction(v.id, db); db.commit(); client=TestClient(app); client.post(f'/api/visits/{v.id}/verify-all', json={'expected_revision':1}); tx2=Transcript(visit_id=v.id, raw_text='Pulse 95 bpm.', source='synthetic_refresh'); db.add(tx2); db.commit(); rec2=process_clinical_extraction(v.id, db); db.commit(); db.refresh(rec2); print('revision status pulse', rec2.record_revision, rec2.verification_status, rec2.pulse); print('transcript_count', len(v.transcripts)); print('latest_raw', v.transcripts[-1].raw_text); client.close(); db.close()"`
13. `python -c "import os; print('GEMINI_API_KEY', bool(os.environ.get('GEMINI_API_KEY'))); print('WISPR_MCP_OAUTH_TOKEN', bool(os.environ.get('WISPR_MCP_OAUTH_TOKEN')))"`

## Automated test counts observed
- [`tests/test_phase4_verification.py`](tests/test_phase4_verification.py:1): 13 passed
- [`tests/test_phase3_extraction.py`](tests/test_phase3_extraction.py:1): 21 passed
- Automated failures observed in repository suites during this audit: 0

## Executive summary
Go/No-Go recommendation for Phase 5: **NO-GO**.

Primary rationale:
- Canonical browser acceptance did **not** complete successfully. The shipped Playwright acceptance script failed immediately on the extraction review page because the expected engine label was not found, blocking end-to-end evidence collection from [`scripts/verify_phase4_playwright.py`](scripts/verify_phase4_playwright.py:145).
- A clinically unsafe clarification path still accepts arbitrary field names and mutates records via [`clarify_missing_or_ambiguous_field()`](app/routes/verification.py:488).
- The UI exposes a separate care-task completion action in [`app/static/js/verification.js`](app/static/js/verification.js:370), but the corresponding backend endpoint returned HTTP 404 during audit, making the flow incomplete.
- The verification template attempts to show original and corrected evidence together, but correction evidence is populated with `command_text` while the template renders `excerpt`, so the corrected evidence display path is broken between [`apply_conversational_correction()`](app/routes/verification.py:432) and [`app/templates/verification.html`](app/templates/verification.html:211).

## Priority 1 — Browser acceptance

### Canonical Quick Dictation workflow result
Status: **FAIL**

#### Confirmed browser findings
1. Playwright environment was available and Chromium installed successfully.
2. The canonical acceptance script launched the app, created synthetic patient/visit data, and reached `/visit/{id}/extraction`.
3. The script failed at the engine-label assertion in [`scripts/verify_phase4_playwright.py`](scripts/verify_phase4_playwright.py:145) with:
   - `AssertionError: Missing 'Offline Demo Mode' engine label`

#### Reproduction steps
1. Run [`python -m playwright install chromium`](scripts/verify_phase4_playwright.py:1).
2. Run [`python scripts/verify_phase4_playwright.py`](scripts/verify_phase4_playwright.py:1).
3. Observe setup succeed and the failure at Step 1 on the extraction review page.

#### Interpretation
- The template still contains the engine-label branch in [`app/templates/extraction_preview.html`](app/templates/extraction_preview.html:22), so the failure is either data-state dependent or indicates the page content rendered differently than expected under live run.
- Because the acceptance script aborted at Step 1, the full browser flow for correction preview, refresh persistence, verification, finalization, history redirect, console errors, and HTTP 500 review was **not independently completed** in browser.

### Browser acceptance checklist

| Check | Result | Evidence |
|---|---|---|
| Canonical extraction review page loads | PASS | Playwright reached the page before assertion failure in [`scripts/verify_phase4_playwright.py`](scripts/verify_phase4_playwright.py:137) |
| Engine label shown as Offline Demo Mode | FAIL | Assertion failure at [`scripts/verify_phase4_playwright.py`](scripts/verify_phase4_playwright.py:145) |
| Original and corrected evidence displayed together | FAIL | Template tries to render correction `excerpt` in [`app/templates/verification.html`](app/templates/verification.html:211), but correction payload stores `command_text` only in [`app/routes/verification.py`](app/routes/verification.py:434) |
| Missing measurement buttons and Not Measured status | PASS by source inspection | `Not Measured` badges/buttons present in [`app/templates/verification.html`](app/templates/verification.html:190) and handled in [`app/static/js/verification.js`](app/static/js/verification.js:395) |
| Actual clarification submission from browser | UNTESTED end-to-end / PASS API path | Browser flow not completed; endpoint logic exercised directly and accepted submissions via [`clarify_missing_or_ambiguous_field()`](app/routes/verification.py:488) |
| Separate Verify Task and Mark Done functionality | FAIL | Separate UI buttons exist in [`app/templates/verification.html`](app/templates/verification.html:580), verify path works via [`verify_individual_item()`](app/routes/verification.py:143), completion endpoint `/care-tasks/{id}/complete` returned 404 |
| Correct measurement units | PASS for audited fallback cases | Deterministic extraction returned `%`, `mg/dL`, `mmol/L`, and `bpm` correctly in synthetic runs; template uses units in [`app/templates/extraction_preview.html`](app/templates/extraction_preview.html:156) |
| Refresh persistence after correction | UNTESTED in browser / PASS API-state | Browser step blocked early; API mutation persisted pulse revision in live DB state |
| Verification works separately from finalization | PASS | Verification and finalization are separate endpoints in [`app/routes/verification.py`](app/routes/verification.py:222) and [`app/routes/verification.py`](app/routes/verification.py:616) |
| Finalization and history redirect | UNTESTED in browser | Playwright never reached finalization step |
| No JavaScript errors | UNTESTED | Browser script failed before full workflow and did not emit a JS console audit |
| No HTTP 500 responses | PASS for exercised routes | Direct API calls returned 200/400/404 rather than 500 during audit |

## Priority 2 — Remaining critical defect reproduction

| Defect | Result | Evidence |
|---|---|---|
| Correction application without preceding preview | PASS | Direct apply with `preview_confirmed=true` succeeded because endpoint reparses command and does not require a prior preview token in [`apply_conversational_correction()`](app/routes/verification.py:332) |
| Concurrent writes using separate database sessions | NOT REPRODUCED as overwrite | Two-session synthetic test left final pulse at 81 after second commit; no overwrite reproduced in simple session test |
| Transcript replacement after clinical verification | BLOCKED / PARTIAL | Adding a second transcript failed with DB uniqueness constraint from [`app/models/transcript.py`](app/models/transcript.py:11), preventing this scenario from being exercised as described |
| Unsupported evidence accepted because it contains only a keyword | NOT REPRODUCED for audited fallback cases | `Nebulization discussed.` no longer generated a completed procedure in fallback output |
| Missing nested evidence and unsupported facts | FAIL (display/integrity gap remains) | Correction evidence is structurally mismatched between [`app/routes/verification.py`](app/routes/verification.py:434) and [`app/templates/verification.html`](app/templates/verification.html:211); nested original/corrected evidence is not reliably rendered together |
| Arbitrary clarification field names | FAIL | `field='random_fake_field'` with value `123` returned 200 and incremented revision in [`clarify_missing_or_ambiguous_field()`](app/routes/verification.py:574) |
| Clearing unrelated ambiguity flags through correction | SUSPECTED FAIL by inspection | Clarification clears flags via substring match in [`app/routes/verification.py`](app/routes/verification.py:521) and [`app/routes/verification.py`](app/routes/verification.py:585), which can over-clear related fields |
| Care task completion endpoint availability | FAIL | UI calls `/api/visits/{id}/care-tasks/{taskId}/complete` in [`app/static/js/verification.js`](app/static/js/verification.js:375); live POST returned 404 |
| Fabricated Not Measured rationale | FAIL | Client auto-suggests a default rationale string in [`app/static/js/verification.js`](app/static/js/verification.js:399), and server records any supplied text verbatim in [`app/routes/verification.py`](app/routes/verification.py:514) |

### Exact reproduction notes for critical defects

#### 1. Correction apply without prior preview
1. Create/extract a synthetic visit record.
2. POST `/api/visits/{id}/correct/apply` with `expected_revision: 1`, `command_text: "Change pulse to 78"`, `preview_confirmed: true`.
3. Observe HTTP 200 and revision increment to 2.

Result: defect confirmed. The server enforces only the boolean confirmation flag, not evidence that a preview actually preceded apply, per [`apply_conversational_correction()`](app/routes/verification.py:347).

#### 2. Arbitrary clarification field names
1. Use a mutable extracted record.
2. POST `/api/visits/{id}/clarify` with `expected_revision: 2`, `field: "random_fake_field"`, `value: "123"`.
3. Observe HTTP 200 with `new_revision: 3`.

Result: defect confirmed. Unknown field names are accepted and passed to `setattr()` in [`clarify_missing_or_ambiguous_field()`](app/routes/verification.py:577).

#### 3. Care task completion endpoint unavailable
1. Open verification UI logic in [`app/static/js/verification.js`](app/static/js/verification.js:370).
2. POST `/api/visits/10/care-tasks/1/complete`.
3. Observe HTTP 404 `{"detail":"Not Found"}`.

Result: defect confirmed. UI advertises a completion action without a corresponding available route.

#### 4. Fabricated Not Measured rationale
1. Trigger a not-measured action from the UI path in [`app/static/js/verification.js`](app/static/js/verification.js:395).
2. Note the default prompt value `Clinically stable; patient requested deferral`.
3. Submit any rationale string; server records it into observations in [`app/routes/verification.py`](app/routes/verification.py:514).

Result: defect confirmed as documentation-integrity risk. The workflow can seed a rationale that is not sourced from transcript or structured verification evidence.

## Priority 3 — Extraction regression

### Deterministic fallback regression matrix

| Case | Expected | Actual | Result |
|---|---|---|---|
| `Pulse 82 bpm yesterday.` | Pulse only, no temperature | Pulse 82, unit `bpm`, no temperature | PASS |
| `Appointment 12/30.` | No clinical extraction | BP `12/30` extracted from date-like text | FAIL |
| `No fever for 38 days.` | Afebrile observation only, no measured temperature | Afebrile observation plus fabricated temperature `38.0` | FAIL |
| `Sharp foot pain.` | Symptom preserved | `Sharp Foot pain`, severity `severe` | PASS |
| `Dressing completed. Ointment discussed.` | Dressing only; no fabricated medication/procedure from discussion | `Wound Dressing Change` only | PASS |
| `SpO2 97 percent.` | SpO2 97, no temperature | SpO2 97, no temperature | PASS |
| `Blood glucose 100 mg/dL.` | Glucose 100, no temperature | Glucose 100, no temperature | PASS |
| `No foot pain.` | No symptom | No symptom extracted | PASS |
| `Nebulization discussed.` | No completed procedure | No procedure extracted | PASS |
| `10 units insulin take.` | No invented frequency or insulin type | `Insulin`, dosage `10 units`, frequency `null` | PASS |
| `Blood glucose 5.6 mmol/L.` | Decimal mmol/L preserved | Glucose `5.6`, unit `mmol/L` | PASS |

### Original independent audit cases revisited
- Previously reported fallback failures for SpO2→temperature, glucose→temperature, `No foot pain`, nebulization discussion, insulin invented frequency, and decimal mmol/L glucose were **not reproduced** at commit `c88a3a2` in direct deterministic runs.
- New high-severity extraction regressions were found instead:
  - date-like `12/30` parsed as blood pressure
  - negated fever duration text parsed as measured temperature 38

### Gemini vs deterministic fallback
- Deterministic fallback: **tested directly** via [`parse_clinical_transcript_deterministic()`](app/services/fallback_extraction.py:57).
- Gemini: **UNTESTED live** because `GEMINI_API_KEY` was absent at runtime.
- Separate execution was still distinguished operationally:
  - deterministic behavior observed directly
  - Gemini path unavailable and therefore not claimed

## Passes confirmed during this audit
- [`tests/test_phase4_verification.py`](tests/test_phase4_verification.py:1) passed fully.
- [`tests/test_phase3_extraction.py`](tests/test_phase3_extraction.py:1) passed fully.
- Deterministic fallback correctly handled:
  - `SpO2 97 percent.`
  - `Blood glucose 100 mg/dL.`
  - `No foot pain.`
  - `Nebulization discussed.`
  - `10 units insulin take.`
  - `Blood glucose 5.6 mmol/L.`
- Care-task verification is separate from completion in backend logic: verifying a task sets `is_verified=True` without setting `is_completed=True` in [`verify_individual_item()`](app/routes/verification.py:143).
- Finalization remains blocked when record is unverified, returning HTTP 400 from [`finalize_visit_documentation()`](app/routes/verification.py:629).

## Failures confirmed during this audit
- Browser acceptance script failure at extraction page engine-label assertion in [`scripts/verify_phase4_playwright.py`](scripts/verify_phase4_playwright.py:145).
- Original and corrected evidence are not reliably displayed together because correction evidence structure does not match template expectations between [`app/routes/verification.py`](app/routes/verification.py:434) and [`app/templates/verification.html`](app/templates/verification.html:211).
- Apply-correction endpoint accepts direct mutation without a proven prior preview in [`app/routes/verification.py`](app/routes/verification.py:347).
- Arbitrary clarification fields are accepted and revisioned in [`app/routes/verification.py`](app/routes/verification.py:577).
- Care-task completion UI points to missing endpoint `/api/visits/{id}/care-tasks/{taskId}/complete` from [`app/static/js/verification.js`](app/static/js/verification.js:375).
- Fallback extraction misreads `Appointment 12/30.` as blood pressure.
- Fallback extraction misreads `No fever for 38 days.` as temperature 38.

## Critical submission blockers
1. Browser acceptance for the canonical demonstration workflow did not complete successfully from Playwright, so the primary Phase 5 demo path is not independently validated.
2. Clarification endpoint accepts arbitrary field names and mutates records, which is a direct clinical record integrity risk.
3. UI exposes a care-task completion action that is not backed by an available endpoint.
4. Correction evidence traceability is incomplete/broken for side-by-side original vs corrected evidence display.
5. Deterministic extraction still has material false-positive regression paths (`12/30` → BP, `No fever for 38 days` → temperature 38).

## Non-blocking limitations
- No live Gemini comparison was possible because credentials were absent.
- No live Wispr/OAuth microphone workflow was possible because token was absent.
- Browser screenshots were not newly captured because the Playwright acceptance script terminated before reaching its screenshot step in [`scripts/verify_phase4_playwright.py`](scripts/verify_phase4_playwright.py:250).
- Full JavaScript console audit and network-wide HTTP inspection were not completed because the canonical browser script halted at Step 1.
- Full transcript-replacement-after-verification scenario could not be reproduced as described because [`app/models/transcript.py`](app/models/transcript.py:11) enforces one transcript per visit.

## Browser screenshots
- No new screenshots captured within this audit timebox.
- Existing repository image not used as audit evidence: [`docs/screenshots/verification_workspace_fixed.png`](docs/screenshots/verification_workspace_fixed.png).

## Final recommendation
**NO-GO for Phase 5.**

This commit improves several deterministic fallback issues previously reported in [`docs/qa/INDEPENDENT_AUDIT.md`](docs/qa/INDEPENDENT_AUDIT.md), but it still fails the requested independent stabilization standard because the main browser demonstration path did not complete, record clarification remains overly permissive, task completion is incomplete end-to-end, and new fallback false positives were directly reproduced.
