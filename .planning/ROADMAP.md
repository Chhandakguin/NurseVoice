# NurseVoice: Phased Implementation Roadmap

```
Phase 1: Project Scaffolding & Data Modeling ──┐
Phase 2: Voice Input & Clinical Frontend ────┼──> Phase 4: Safety & Verification ──> Phase 5: Handovers & PDF ──> Phase 6: E2E Tests & Deploy
Phase 3: Multilingual Extraction Engine ─────┘
```

---

## Phase Breakdown

### Phase 1: Project Scaffolding, Models & Database
- **Goal:** Establish Flask application architecture, SQLite/SQLAlchemy models, Pydantic schemas, and seed patients.
- **Tasks:**
  1. Create virtualenv configuration / `requirements.txt` with Flask, SQLAlchemy, Pydantic, ReportLab, pytest, google-genai.
  2. Implement SQLAlchemy models: `Patient`, `VisitRecord`, `ClinicalAuditLog`.
  3. Implement Pydantic clinical extraction models (`VitalsSchema`, `ProcedureSchema`, `ExtractionResult`).
  4. Seed database with realistic Indian home healthcare test patients (e.g., elderly diabetic/hypertensive patient, post-op patient).
  5. Set up `Dockerfile` and `docker-compose.yml` for single-command run.
- **Exit Criteria:** `docker compose up` or `python app.py` starts server, initializes SQLite DB, and loads seed patients.

---

### Phase 2: Voice Capture & Clinical UI Frontend
- **Goal:** Build the responsive Bootstrap 5 interface with multi-modal voice dictation options.
- **Tasks:**
  1. Develop base template, navigation bar, and clean medical dashboard (Bootstrap 5 + Feather/Bootstrap Icons).
  2. Implement active visit recording interface with prominent mic controls and live pulse/recording indicator.
  3. Wire in-browser Web Speech API supporting `en-IN`, `hi-IN`, `bn-IN` language selection.
  4. Implement audio recording (MediaRecorder) and audio file upload capability.
  5. Provide Wispr Flow integration guidance and compatible input hooks.
  6. Real-time editable transcript viewer allowing nurses to type or edit spoken text.
- **Exit Criteria:** Nurse can speak in Hindi, Bengali, or English, see real-time text transcription, switch languages, or upload an audio clip.

---

### Phase 3: Multilingual AI Extraction Engine & Offline Fallback
- **Goal:** Convert spoken transcripts (English/Hindi/Bengali/Hinglish) into structured clinical records.
- **Tasks:**
  1. Build Gemini API client service using `google-genai` with structured system instructions specialized in Indian clinical vernacular and code-switching.
  2. Implement Pydantic output validation and normalization (e.g., unit conversions, BP systolic/diastolic splitting).
  3. Build deterministic Python regex & heuristic fallback extraction engine that activates when no API key is set or when offline.
  4. Create REST API endpoint `/api/extract` that accepts text or audio and returns structured clinical entities.
- **Exit Criteria:** Spoken sample *"BP 140/90, pulse 82, gave 10 units Lantus insulin after breakfast, patient complains of mild knee pain"* parses cleanly into vitals, meds, and symptoms in both Gemini and Fallback modes.

---

### Phase 4: Clinical Safety Verification, Missing Data & TTS Alerts
- **Goal:** Enforce clinical guardrails, alert on abnormal values, detect missing essentials, and speak follow-up prompts.
- **Tasks:**
  1. Implement clinical safety evaluator checking vitals against alert and critical ranges (hypertensive crisis, hypoxia, fever, hypoglycemia).
  2. Implement "Critical Value Confirmation" UI gate: requires explicit nurse acknowledgement before allowing record save.
  3. Implement missing data detector (e.g., alert if vital parameters like BP or SpO2 were missed for high-risk patients).
  4. Implement Web SpeechSynthesis TTS service to speak out targeted follow-up questions and confirmation checks in Indian English or Hindi.
- **Exit Criteria:** Critical vitals trigger red warning banners, speak an audio verification prompt, and block accidental submission until acknowledged.

---

### Phase 5: Visit History, SBAR Handover Summaries & PDF Export
- **Goal:** Provide patient history timelines, automated shift handovers, and downloadable PDF visit sheets.
- **Tasks:**
  1. Build Patient Profile & Visit History timeline page showing trends in blood pressure, glucose, and oxygen saturation.
  2. Implement SBAR (Situation, Background, Assessment, Recommendation) handover summary generator.
  3. Implement PDF generation service using ReportLab (`/visit/<id>/pdf`) producing clean, printable nursing visit documentation with signatures.
  4. Build visit edit and finalization flow.
- **Exit Criteria:** Visiting nurse or supervisor can view previous visit records, generate an SBAR handover, and download a branded PDF visit sheet.

---

### Phase 6: Automated Testing, Polish & Containerized Deployment
- **Goal:** Comprehensive test coverage, validation scripts, documentation, and production readiness.
- **Tasks:**
  1. Write Pytest test suite covering:
     - Model CRUD operations
     - Pydantic validation rules
     - Regex fallback extraction engine accuracy
     - Clinical threshold alerting logic
     - PDF generation
  2. Verify Docker Compose startup and health check.
  3. Add realistic multi-language audio/text demo presets (Hindi, Bengali, English) for one-click testing.
  4. Write comprehensive `README.md` with architecture diagram, local setup, Docker commands, and deployment guide for Render.
- **Exit Criteria:** `pytest` passes with 100% green tests; `docker compose up` starts with zero setup.
