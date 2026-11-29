# NurseVoice: Phased Implementation Roadmap

```
Phase 1: FastAPI Foundation, 6-Table Schema & Docker ──────────┐
Phase 2: Bootstrap 5 Frontend & Dual Voice Ingestion Workflows ──┼──> Phase 4: Safety & Verification ──> Phase 5: Handovers & PDF ──> Phase 6: E2E Tests & MCP
Phase 3: Multilingual Extraction Engine (Gemini + Regex) ──────┘
```

---

## Phase Breakdown

### Phase 1: FastAPI Foundation, 6-Table Schema & Docker
- **Goal:** Set up FastAPI application scaffolding, SQLAlchemy 2.0 SQLite models, Pydantic schemas, database seeding, and zero-key Docker environment.
- **Tasks:**
  1. Build folder structure matching the architectural blueprint (`app/`, `tests/`, `data/`, `scripts/`, `docs/`).
  2. Define `requirements.txt` (`fastapi`, `uvicorn`, `jinja2`, `sqlalchemy`, `pydantic`, `google-genai`, `mcp`, `python-multipart`, `reportlab`, `httpx`, `pytest`).
  3. Configure database connection (`app/database.py`) using SQLite with WAL mode, foreign key enforcement, and configurable `DATABASE_URL`.
  4. Implement the 6 core SQLAlchemy models in `app/models/`:
     - `Patient`, `Visit`, `Transcript`, `ClinicalRecord`, `CareTask`, `AuditLog`.
  5. Implement Pydantic v2 schemas in `app/schemas/` (`patient.py`, `visit.py`, `clinical.py`, `transcript.py`).
  6. Create `data/seed_patients.json` and `data/demo_transcripts.json` with realistic Indian home healthcare scenarios.
  7. Implement `scripts/seed_database.py`.
  8. Create `Dockerfile`, `docker-compose.yml`, `.env.example`, and `.gitignore`.
- **Exit Criteria:** `docker compose up --build` or `uvicorn app.main:app` boots cleanly without errors and seeds the SQLite database.

---

### Phase 2: Bootstrap 5 Frontend & Dual Voice Ingestion Workflows
- **Goal:** Construct responsive clinical web UI supporting both Quick Dictation (Mode 1) and Full Consultation (Mode 2).
- **Tasks:**
  1. Set up Jinja2 templates: `base.html`, `dashboard.html`, `documentation.html`, `consultation.html`, `verification.html`, `patient_history.html`.
  2. Implement responsive styling (`static/css/style.css`) and modular JavaScript (`app.js`, `voice.js`, `consultation.js`).
  3. **Mode 1 (Quick Dictation):** Textarea input optimized for Wispr Flow dictation + in-browser Web Speech API fallback with language selector (`hi-IN`, `bn-IN`, `en-IN`).
  4. **Mode 2 (Full Consultation):** Interface for loading/uploading long-form bedside transcripts, one-click demo conversation loader, and speaker segment parsing.
  5. Build `/api/transcripts/import` route supporting file upload and raw text paste.
- **Exit Criteria:** Nurse can select a patient, dictate observations in Mode 1 or import a full bedside dialogue in Mode 2, and review raw transcripts.

---

### Phase 3: Multilingual Clinical Extraction Engine (Gemini + Offline Fallback)
- **Goal:** Transform spoken transcripts in Hindi, Bengali, English, or mixed speech into validated clinical records with evidence traceability.
- **Tasks:**
  1. Build `app/services/ai_extraction.py` using Google Gemini (`google-genai`) with structured clinical prompts specialized in Indic dialects and medical terminology.
  2. Build `app/services/fallback_extraction.py`: pure Python regex and rule-based parser that extracts vitals, medications, symptoms, and procedures without any API key.
  3. Implement evidence traceability: preserve source text excerpts, speaker labels (Nurse vs Patient), and timestamps for every extracted finding.
  4. Build `/api/visits/extract` endpoint that orchestrates Gemini extraction with automatic, seamless fallback to the regex engine if API keys are missing or quota is exhausted.
- **Exit Criteria:** Spoken or pasted transcript in Hindi/English parses accurately into vitals, complaints, and procedures in both Gemini and Key-Free Fallback modes.

---

### Phase 4: Clinical Safety Verification, Missing Data & TTS
- **Goal:** Enforce human-in-the-loop clinical safety, detect critical values, flag missing fields, and provide spoken audio feedback.
- **Tasks:**
  1. Implement `app/services/validation.py` to evaluate vitals against medical safety thresholds (critical vs alert vs normal).
  2. Implement `app/services/clarification.py` to identify missing routine vitals (e.g. temperature, SpO2) and generate targeted inquiries.
  3. Build `verification.html` and `/api/visits/verify` flow:
     - Prominent critical-value alert cards requiring explicit nurse acknowledgement.
     - Inline editable fields allowing nurses to correct or supplement values.
  4. Implement browser Web SpeechSynthesis in `static/js/verification.js` to speak out verification questions and critical alerts.
- **Exit Criteria:** Critical vitals trigger red warning banners, require explicit nurse confirmation before saving, and speak out audio prompts.

---

### Phase 5: Patient History, SBAR Handovers & ReportLab PDF Export
- **Goal:** Deliver chronological patient timelines, automated shift handovers, and downloadable PDF visit records.
- **Tasks:**
  1. Build Patient History view (`patient_history.html` and `/patient/{id}/history`) with vitals trends and historical visit cards.
  2. Implement `app/services/handover.py` to generate SBAR (Situation, Background, Assessment, Recommendation) handover summaries.
  3. Implement `app/services/pdf_generator.py` using ReportLab to generate clean, printable nursing visit reports (`/api/visits/{id}/pdf`).
  4. Implement `/api/visits/finalize` to lock verified records, generate pending care tasks, and record audit log entries.
- **Exit Criteria:** Visiting nurse can review past visits, finalize records, generate SBAR handover cards, and download a branded PDF report.

---

### Phase 6: Wispr MCP Integration, Feasibility Tests & Polish
- **Goal:** Integrate Wispr MCP SDK, run end-to-end automated tests, and complete submission documentation.
- **Tasks:**
  1. Implement `app/services/wispr_mcp.py` using the Python MCP SDK and test script `scripts/test_wispr_mcp.py` (with timeboxed 45-min authentication test).
  2. Write Pytest test suite in `tests/`:
     - `test_database.py` (CRUD, models, foreign keys)
     - `test_validation.py` (Pydantic schemas & safety thresholds)
     - `test_extraction.py` (Gemini & Fallback Regex engine accuracy)
     - `test_api.py` (FastAPI routes with HTTPX)
     - `test_handover.py` (SBAR generation & PDF export)
  3. Verify clean zero-key startup with `docker compose up --build`.
  4. Write `docs/architecture.md`, `docs/demo_guide.md`, and top-level `README.md`.
- **Exit Criteria:** All Pytest tests pass; Docker boots in one command; full demo runs smoothly with zero setup.
