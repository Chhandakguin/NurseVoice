# Phase 1: FastAPI Scaffolding, 6-Table Schema & Docker — Plan

**Phase:** Phase 1  
**Objective:** Establish the foundational production-grade FastAPI application, SQLAlchemy 2.0 SQLite database models for the 6 core tables, Pydantic v2 schemas, synthetic patient auto-seeding, and a single-command zero-key Docker environment.  
**Prerequisites Completed:** Phase 0 Wispr Remote MCP Feasibility Spike (Plan A locked via verified OAuth & explicit `search_meetings` / `get_meeting` tool invocation).  
**Execution Environment:** Python 3.11+ / Docker Desktop (v29.9.3) & Docker Compose (v5.7.1) active via WSL 2.

---

## Implementation Precautions & Guardrails

1. **Security (Token Isolation):**
   - `.wispr_token.json` and `.wispr_client.json` are plain JSON files containing OAuth credentials.
   - Both are strictly excluded from Git tracking via `.gitignore` and from Docker image build context via `.dockerignore`.
   - The application boots cleanly and operates in demo mode even if these files are absent.
2. **Privacy (Zero Personal Data):**
   - 100% synthetic patient records used throughout the application (`SYN-PAT-101` to `SYN-PAT-105`).
   - No personal names, real conversation transcripts, or real account meeting UUIDs in code, seeds, or documentation.
3. **Retrieval (Explicit Tool Calls):**
   - The Wispr MCP client service (`app/services/wispr_mcp.py`) calls `search_meetings` and `get_meeting(meeting_id, view_transcript={})` explicitly.
   - No fragile runtime tool guessing loops.
4. **Clinical Accuracy & Diarization Integrity:**
   - Raw speaker labels from Wispr (`Speaker 1`, `Speaker 2`, `User`, etc.) are preserved verbatim. Inferred clinical roles (`Nurse`, `Patient`, `Family`) are maintained as separate structured attributes.
   - If speaker-level sentence timestamps are not provided by Wispr Notetaker, the meeting-level start and end timestamps are preserved. **The application never invents artificial speaker-level timestamps.**
   - Schema explicitly distinguishes between **administered medications** (given directly by nurse during visit) and **medication instructions** (advice given to patient for self-administration).

---

## Task Breakdown

### Task 1.1: Project Directory Scaffolding & Dependencies
- **Goal:** Set up idiomatic modular folder structure, locked requirements, and environment templates.
- **Directory Structure:**
  ```
  app/
    __init__.py
    main.py
    config.py
    database.py
    models/
      __init__.py
      patient.py
      visit.py
      transcript.py
      clinical_record.py
      care_task.py
      audit_log.py
    schemas/
      __init__.py
      patient.py
      visit.py
      transcript.py
      clinical.py
    routes/
      __init__.py
      pages.py
      patients.py
      visits.py
      transcripts.py
    services/
      __init__.py
      wispr_mcp.py
      fallback_extraction.py
    templates/
      base.html
      dashboard.html
    static/
      css/style.css
      js/app.js
  data/
    seed_patients.json
    demo_transcripts.json
  scripts/
    seed_database.py
  tests/
    __init__.py
    test_database.py
    test_api.py
  Dockerfile
  docker-compose.yml
  requirements.txt
  .env.example
  .gitignore
  .dockerignore
  ```
- **Dependencies (`requirements.txt`):**
  - `fastapi>=0.115.0`
  - `uvicorn[standard]>=0.31.0`
  - `jinja2>=3.1.4`
  - `sqlalchemy>=2.0.35`
  - `pydantic>=2.9.2`
  - `pydantic-settings>=2.5.2`
  - `google-genai>=0.1.1`
  - `mcp>=1.2.0`
  - `httpx>=0.27.2`
  - `python-multipart>=0.0.12`
  - `reportlab>=4.2.5`
  - `pytest>=8.3.3`
  - `pytest-asyncio>=0.24.0`
- **Output Files:** `requirements.txt`, `.env.example`, `.dockerignore`.

---

### Task 1.2: Database Connection & SQLAlchemy 2.0 Relational Models
- **Goal:** Configure SQLite database engine with WAL mode and foreign key enforcement; author the 6 core tables.
- **Engine Setup (`app/database.py`):**
  - Configurable `DATABASE_URL` (default: `sqlite:///./instance/nursevoice.db`).
  - Event listener on connect: `PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON;`.
  - Scoped sessionmaker and declarative `Base`.
- **6 Core Models (`app/models/`):**
  1. `Patient` (`patients`): `id`, `patient_uid` (indexed unique), `name`, `age`, `gender`, `phone`, `address`, `conditions` (JSON), `allergies` (JSON), `attending_physician`, `emergency_contact`, `created_at`.
  2. `Visit` (`visits`): `id`, `patient_id` (FK), `visit_date`, `nurse_name`, `mode` (`quick_dictation`/`full_consultation`), `consent_status` (`given`/`refused`/`not_applicable`), `external_meeting_id` (Wispr UUID), `status` (`draft`/`in_review`/`verified`/`finalized`), `created_at`, `updated_at`.
  3. `Transcript` (`transcripts`): `id`, `visit_id` (FK), `raw_text`, `source` (`wispr_mcp`/`wispr_flow`/`manual_import`/`web_speech`), `detected_language`, `speaker_segments` (JSON: raw speaker, inferred role, start/end timestamps or null), `created_at`.
  4. `ClinicalRecord` (`clinical_records`): `id`, `visit_id` (FK unique), `record_revision`, `verification_status` (`unverified`/`in_review`/`verified`/`finalized`), `confirmed_by_nurse`, `systolic_bp`, `diastolic_bp`, `pulse`, `respiratory_rate`, `spo2`, `temperature`, `blood_glucose`, `glucose_context`, `measurement_units` (JSON), `symptoms` (JSON), `observations` (JSON), `procedures` (JSON), `medications_administered` (JSON), `medication_instructions` (JSON), `missing_fields` (JSON), `flagged_ambiguities` (JSON), `extraction_engine`, `created_at`, `updated_at`.
  5. `CareTask` (`care_tasks`): `id`, `visit_id` (FK), `description`, `due_date`, `priority` (`routine`/`urgent`), `is_completed`, `created_at`.
  6. `AuditLog` (`audit_logs`): `id`, `visit_id` (FK), `action`, `actor`, `revision`, `details` (JSON), `timestamp`.

---

### Task 1.3: Pydantic v2 Schemas
- **Goal:** Type-safe input/output models with boundary validation for all entities.
- **Schemas (`app/schemas/`):**
  - `PatientCreate`, `PatientRead`, `PatientList`
  - `VisitCreate`, `VisitRead`, `VisitUpdate`
  - `TranscriptCreate`, `TranscriptRead`, `SpeakerSegmentSchema`
  - `ClinicalRecordCreate`, `ClinicalRecordRead`, `ClinicalRecordVerify`, `VitalsSchema`, `MedicationItem`
  - `CareTaskCreate`, `CareTaskRead`, `CareTaskToggle`
  - `AuditLogRead`

---

### Task 1.4: Synthetic Patient Dataset & Auto-Seeding Script
- **Goal:** Provide realistic Indian home healthcare synthetic test patients.
- **Patients in `data/seed_patients.json`:**
  1. `SYN-PAT-101`: Ramesh Sharma (72M, Type 2 Diabetes, Diabetic Foot Ulcer, Hypertension)
  2. `SYN-PAT-102`: Maya Banerjee (68F, Chronic Bronchitis, Hypertension, Mild Asthma)
  3. `SYN-PAT-103`: Kavita Krishnan (81F, Post-Hip Replacement, Indwelling Foley Catheter)
  4. `SYN-PAT-104`: Mohammad Rafiq (64M, Post-Stroke Hemiparesis, Dysphagia, Hypertension)
  5. `SYN-PAT-105`: Sunita Deshmukh (58F, Chronic Kidney Disease Stage 3, Hypertension)
- **Seeding Script (`scripts/seed_database.py`):**
  - Inspects `patients` table. If count == 0, loads and inserts `data/seed_patients.json`. Idempotent and safe to run on every boot.

---

### Task 1.5: FastAPI Main Application & Web Scaffolding
- **Goal:** Boot FastAPI app, lifespan database initializer, Jinja2 template mounting, and static assets.
- **Implementation:**
  - `app/config.py`: Pydantic `Settings` loading environment variables with safe defaults.
  - `app/main.py`:
    - Lifespan context: `init_db()` creates tables and runs `seed_patients()`.
    - Mounts `static/` directory for CSS/JS.
    - Jinja2 `templates/` directory.
    - Global exception handlers returning JSON for API errors.
    - Endpoints:
      - `GET /` -> renders `dashboard.html` with patient list and quick action buttons.
      - `GET /health` -> JSON status `{"status": "healthy", "database": "connected"}`.
      - `GET /api/patients` -> JSON list of synthetic patients.
      - `GET /api/patients/{id}` -> JSON patient detail.
      - Interactive docs automatically available at `/docs` (Swagger) and `/redoc`.

---

### Task 1.6: Dockerfile & docker-compose.yml (One-Command Startup)
- **Goal:** Full containerization running under Docker Compose with persistent data volume and zero secret keys required.
- **Dockerfile:**
  - Base: `python:3.11-slim`
  - Working dir: `/app`
  - Installs requirements with `--no-cache-dir`
  - Copies application files (`.dockerignore` prevents tokens or venv from being copied)
  - Exposes port `8000`
  - Command: `uvicorn app.main:app --host 0.0.0.0 --port 8000`
- **docker-compose.yml:**
  - Service: `web`
  - Build: `.`
  - Ports: `"8000:8000"`
  - Volumes: `./instance:/app/instance` (persists SQLite database across container restarts)
  - Environment: `DATABASE_URL=sqlite:///./instance/nursevoice.db`, `ENV=development`
  - Healthcheck: polls `http://localhost:8000/health`
- **Verification:** Run `docker compose up -d --build` (using the verified Docker Desktop CLI path) and test curl `http://localhost:8000/health`.

---

### Task 1.7: Automated Tests (Pytest + HTTPX)
- **Goal:** Ensure 100% test pass rate for database operations, model integrity, and API endpoints.
- **Test Suite (`tests/`):**
  - `test_database.py`:
    - Creates tables in in-memory SQLite database.
    - Verifies patient CRUD, foreign key cascade, unique constraints.
    - Verifies clinical record revision increment and verification status default.
  - `test_api.py`:
    - Tests `GET /health` returns HTTP 200 and healthy status.
    - Tests `GET /` renders HTML dashboard.
    - Tests `GET /api/patients` returns synthetic patient list.
    - Tests that app starts without `.env` or external secret keys.

---

## Verification & Feasibility Checklist

- [ ] Folder structure matches architectural blueprint.
- [ ] SQLAlchemy models define all 6 tables with WAL mode, measurement units, revision counter, and consent status.
- [ ] `.wispr_token.json` and `.wispr_client.json` are excluded from `.gitignore` and `.dockerignore`.
- [ ] Seed data created with 100% synthetic patients and zero personal names or meeting IDs.
- [ ] Pytest passes: `pytest tests/` green.
- [ ] Docker builds and launches via `docker compose up --build`.
- [ ] Web dashboard opens on `http://localhost:8000` and Swagger docs on `http://localhost:8000/docs` without any API keys.
- [ ] No git push performed.

---

## Execution Command

```bash
/gsd-execute-phase 1
```
