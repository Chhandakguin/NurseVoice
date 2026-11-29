# NurseVoice: Phased Implementation Roadmap (Finalized)

```
[Phase 0: Pre-Phase 1 Wispr MCP Feasibility Spike (45-60 min)]
                         │
                         ▼
Phase 1: FastAPI Scaffolding, 6-Table Schema & Docker ──────────┐
Phase 2: Consent Gate, Frontend & Dual Voice Ingestion ────────┼──> Phase 4: Verification & Voice Corrections ──> Phase 5: Safe Handovers & PDF ──> Phase 6: E2E Tests & Polish
Phase 3: Multilingual Extraction & Ambiguity Flagging ─────────┘
```

---

## Phase Breakdown

### Phase 0: Pre-Phase 1 Wispr MCP Feasibility Spike (Timeboxed: 45–60 min)
- **Goal:** Immediately validate Wispr Notetaker MCP authentication and transcript retrieval before building the backend.
- **Tasks:**
  1. Create `scripts/test_wispr_mcp.py` to connect via Python MCP SDK to the local/remote Wispr Notetaker MCP endpoint.
  2. Verify authentication credentials, protocol handshake, and sample meeting transcript retrieval.
  3. Validate transcript payload schema: speaker segments, text, timestamps.
  4. **Decision Gate:** If authentication succeeds within 45–60 minutes, lock Plan A (Direct MCP retrieval). If blockers arise, activate Plan B (Manual Import / Webhook) as the primary integration path and proceed to Phase 1 without delay.
- **Exit Criteria:** Working MCP integration script or documented fallback decision and schema format.

---

### Phase 1: FastAPI Scaffolding, 6-Table Schema & Docker
- **Goal:** Set up FastAPI application scaffolding, SQLite 2.0 models with WAL mode, Pydantic schemas, synthetic data seeding, and zero-key Docker environment.
- **Tasks:**
  1. Build folder layout matching architectural blueprint (`app/`, `tests/`, `data/`, `scripts/`, `docs/`).
  2. Define `requirements.txt` (`fastapi`, `uvicorn`, `jinja2`, `sqlalchemy`, `pydantic`, `google-genai`, `mcp`, `python-multipart`, `reportlab`, `httpx`, `pytest`).
  3. Configure database connection (`app/database.py`) using SQLite with WAL mode, foreign keys, and persistent volume support.
  4. Implement the 6 core SQLAlchemy models with updated fields:
     - `Patient` (synthetic data identifiers)
     - `Visit` (`consent_status`, `external_meeting_id`, `status`)
     - `Transcript` (`raw_text`, `source`, `speaker_segments`)
     - `ClinicalRecord` (`record_revision`, `verification_status`, `confirmed_by_nurse`, `measurement_units`, `flagged_ambiguities`, `extraction_engine`)
     - `CareTask` (`description`, `due_date`, `priority`, `is_completed`)
     - `AuditLog` (`action`, `actor`, `revision`, `details`)
  5. Create `data/seed_patients.json` with 100% synthetic patient records and `data/demo_transcripts.json`.
  6. Implement `scripts/seed_database.py`.
  7. Create `Dockerfile`, `docker-compose.yml`, and `.env.example`.
- **Exit Criteria:** `docker compose up --build` or `uvicorn app.main:app` boots cleanly without API keys, populates synthetic patients, and serves `/docs`.

---

### Phase 2: Consent Gate, Frontend & Dual Voice Ingestion Workflows
- **Goal:** Build responsive clinical UI supporting patient selection, recording consent, and both voice modes.
- **Tasks:**
  1. Create Jinja2 templates (`base.html`, `dashboard.html`, `documentation.html`, `consultation.html`, `verification.html`, `patient_history.html`).
  2. **Recording Consent Gate:** Mandatory UI consent toggle before initiating consultation recording or importing bedside audio.
  3. **Mode 1 (Quick Dictation):** Wispr Flow dictation textarea + in-browser Web Speech API fallback (`hi-IN`, `bn-IN`, `en-IN`).
  4. **Mode 2 (Full Consultation):** Interface to trigger MCP transcript retrieval, upload audio/transcript files, or load synthetic demo conversations.
  5. Implement `/api/transcripts/import` supporting file upload, JSON payload, and manual paste.
- **Exit Criteria:** Nurse can select a synthetic patient, verify recording consent, dictate observations in Mode 1 or import consultation transcript in Mode 2.

---

### Phase 3: Multilingual Clinical Extraction & Ambiguity Flagging
- **Goal:** Extract structured clinical entities from multilingual text with evidence traceability and ambiguity detection.
- **Tasks:**
  1. Implement `app/services/ai_extraction.py` with Google Gemini (`google-genai`) tailored for Indian clinical vernacular (Hindi/Bengali/English/Hinglish).
  2. Implement `app/services/fallback_extraction.py`: limited, clearly labelled Python regex demo fallback engine for zero-API-key mode.
  3. Implement evidence traceability: link each extracted vital, symptom, and procedure to its transcript excerpt, speaker tag, and timestamp.
  4. Implement ambiguity & implausibility detection (e.g., biological limit violations like BP > 300, unclarified glucose timing).
  5. Build `/api/visits/extract` with seamless automatic fallback to the demo engine if no API key is present.
- **Exit Criteria:** Multilingual transcript extracts into structured vitals with units, complaints, and procedures; implausible values are flagged with amber review badges.

---

### Phase 4: Universal Clinical Verification & Conversational Voice Corrections
- **Goal:** Enforce human-in-the-loop verification of all values, allow conversational voice corrections, and speak feedback.
- **Tasks:**
  1. Implement `verification.html` and `/api/visits/verify`:
     - Mandatory review of **all** extracted vitals and medication dosages.
     - Unverified badge displayed until nurse explicitly confirms all items.
  2. **Conversational Voice Corrections:** Allow nurses to say (or type) corrections (e.g., *"Change pulse to 78 and add 10 units Lantus"*), parse correction intents, and update records.
  3. **Verification Invalidation:** Modifying any value resets `confirmed_by_nurse = False`, sets `verification_status = "unverified"`, increments `record_revision`, and logs an audit trail entry.
  4. **Backend Enforcement:** `/api/visits/finalize` rejects requests with HTTP 400 if records are unverified.
  5. Wire browser Web SpeechSynthesis to speak out confirmation queries and flagged ambiguities.
- **Exit Criteria:** Nurse confirms all vitals and medications; corrections reset verification status; unverified records cannot be finalized on the backend.

---

### Phase 5: Safe SBAR Handovers & ReportLab PDF Export
- **Goal:** Generate objective shift handovers and downloadable PDF visit records.
- **Tasks:**
  1. Build Patient History timeline (`patient_history.html` and `/patient/{id}/history`).
  2. Implement `app/services/handover.py` to generate SBAR handovers:
     - Synthesizes **strictly confirmed observations and documented care tasks**.
     - Hard guardrail: refuses to generate medical recommendations or diagnoses.
  3. Implement `app/services/pdf_generator.py` using ReportLab to generate printable, signed nursing visit reports (`/api/visits/{id}/pdf`).
  4. Finalize visit workflow, locking record revision and generating care tasks.
- **Exit Criteria:** Visiting nurse can generate an objective SBAR handover card and download a professional PDF visit summary.

---

### Phase 6: E2E Automated Tests, Polish & Hackathon Deliverables
- **Goal:** Full test coverage, container verification, and submission packaging.
- **Tasks:**
  1. Write Pytest test suite in `tests/`:
     - Database CRUD, revisions, and consent status
     - Universal verification and backend enforcement
     - Implausible value flagging
     - SBAR handover guardrails (no recommendations)
     - Limited demo fallback engine accuracy
     - FastAPI endpoints with HTTPX
  2. Verify zero-key boot via `docker compose up --build`.
  3. Prepare hackathon deliverables:
     - Public GitHub repository configuration
     - 3-minute YouTube demo script and walkthrough guide (`docs/demo_guide.md`)
     - Pitch deck outline (`docs/pitch_deck.md`)
     - Deployment configuration for Render (optional live demo)
- **Exit Criteria:** 100% green tests; Docker container starts with zero keys; all deliverables ready.
