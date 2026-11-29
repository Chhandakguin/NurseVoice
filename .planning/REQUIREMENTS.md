# NurseVoice: Requirements & Technical Blueprint

## 1. Hackathon & Deliverable Requirements

| Deliverable | Specification |
| :--- | :--- |
| **Repository** | Clean, well-structured GitHub repository with documentation |
| **Docker Compose** | Single-command startup (`docker compose up --build`) launching web app and persistent SQLite volume |
| **Zero-Key Execution** | Main dashboard and full clinical workflow must function without secret API keys |
| **Environment Config** | `.env.example` with clear placeholders; application must boot gracefully even if `.env` is absent |
| **Original Code** | High quality, idiomatic Python (FastAPI) and JavaScript codebase (>300 lines) |
| **Automated Testing** | Pytest test suite covering endpoints, schema validation, safety rules, and fallback engine |

---

## 2. Scoped MVP Feature Matrix

### P0 — Essential (Must Build for MVP)
- [x] **Patient Dashboard & Selection:** List active home care patients, view summaries, filter by status.
- [x] **Mode 1 — Quick Dictation:** Hands-free post-visit observations via Wispr Flow or direct textarea input.
- [x] **Mode 2 — Full Consultation:** Long-form nurse–patient conversation capture via Wispr Notetaker.
- [x] **MCP Transcript Retrieval:** Integration with Wispr MCP server to fetch consultation transcripts.
- [x] **Manual Transcript Import:** Reliable fallback allowing copy-pasting or file upload of transcripts.
- [x] **Multilingual AI Extraction:** Extract vitals, symptoms, procedures, medications, and tasks from Hindi, Bengali, English, and Hinglish.
- [x] **Speaker & Timestamp Preservation:** Maintain traceability by linking extracted facts to speaker tags (Nurse vs Patient) and time offsets.
- [x] **Missing-Field Detection:** Identify missing standard vitals or clinical details (e.g., missing temperature or unverified allergy).
- [x] **Voice-Based Corrections:** Support spoken or typed corrections to adjust parsed entities.
- [x] **Critical-Value Confirmation:** Highlight dangerous or out-of-range vitals with a mandatory nurse acknowledgement gate.
- [x] **6-Table Database Storage:** Relational persistence in SQLite (WAL mode) using SQLAlchemy 2.0.
- [x] **Patient Visit History:** Chronological timeline of visits, vitals charts, and past clinical records.
- [x] **Shift-Handover Generation:** Automated SBAR (Situation, Background, Assessment, Recommendation) report generation.
- [x] **PDF Record Export:** Generate printable, formatted clinical visit notes via ReportLab.
- [x] **Zero-API-Key Demo Engine:** Built-in Python regex/heuristic extraction engine activating automatically when no API key is provided.

### P1 — High Value / Additional Advantage
- [x] **Spoken AI Feedback:** In-browser Web SpeechSynthesis readbacks of critical values and follow-up queries.
- [x] **In-Browser Web Speech Fallback:** Native microphone speech-to-text supporting `hi-IN`, `bn-IN`, and `en-IN`.
- [ ] **Documentation Performance Dashboard:** Metrics on documentation time saved, extraction accuracy, and visit counts.

### P2 — Future Development (Post-Hackathon)
- Authentication & Agency multi-tenant management
- Hospital EHR/FHIR integration
- Offline local audio synchronization
- In-house custom speech-to-text recording engine

---

## 3. Database Schema (6 Core Tables)

### 3.1 `patients`
- `id`: Integer, Primary Key, Autoincrement
- `patient_uid`: String(32), Unique, Indexed (e.g., `"PAT-101"`)
- `name`: String(120), Not Null
- `age`: Integer, Not Null
- `gender`: String(20), Not Null (Male / Female / Other)
- `phone`: String(20), Nullable
- `address`: Text, Nullable
- `conditions`: JSON (list of strings, e.g., `["Type 2 Diabetes", "Hypertension"]`)
- `allergies`: JSON (list of strings, e.g., `["Penicillin", "Sulfa"]`)
- `attending_physician`: String(120), Nullable
- `emergency_contact`: String(120), Nullable
- `created_at`: DateTime (default UTC now)

### 3.2 `visits`
- `id`: Integer, Primary Key, Autoincrement
- `patient_id`: Integer, ForeignKey(`patients.id`), Indexed
- `visit_date`: DateTime, Not Null (default UTC now)
- `nurse_name`: String(100), Not Null
- `mode`: String(30), Not Null (e.g., `"quick_dictation"` or `"full_consultation"`)
- `status`: String(30), Not Null (e.g., `"draft"`, `"in_review"`, `"verified"`, `"finalized"`)
- `created_at`: DateTime (default UTC now)
- `updated_at`: DateTime (onupdate UTC now)

### 3.3 `transcripts`
- `id`: Integer, Primary Key, Autoincrement
- `visit_id`: Integer, ForeignKey(`visits.id`), Indexed
- `raw_text`: Text, Not Null
- `source`: String(50), Not Null (e.g., `"wispr_flow"`, `"wispr_mcp"`, `"manual_import"`, `"web_speech"`)
- `detected_language`: String(20), Nullable (e.g., `"hi"`, `"bn"`, `"en"`, `"mixed"`)
- `speaker_segments`: JSON, Nullable (list of `{speaker: "Nurse"|"Patient", text: str, timestamp_start: str, timestamp_end: str}`)
- `created_at`: DateTime (default UTC now)

### 3.4 `clinical_records`
- `id`: Integer, Primary Key, Autoincrement
- `visit_id`: Integer, ForeignKey(`visits.id`), Unique, Indexed
- `systolic_bp`: Integer, Nullable
- `diastolic_bp`: Integer, Nullable
- `pulse`: Integer, Nullable
- `respiratory_rate`: Integer, Nullable
- `spo2`: Float, Nullable
- `temperature`: Float, Nullable
- `blood_glucose`: Float, Nullable
- `glucose_context`: String(30), Nullable (`"Fasting"` / `"Postprandial"` / `"Random"`)
- `symptoms`: JSON (list of `{description: str, severity: str, source: str, excerpt: str}`)
- `observations`: JSON (list of `{text: str, category: str, excerpt: str}`)
- `procedures`: JSON (list of `{name: str, notes: str, excerpt: str}`)
- `medications`: JSON (list of `{name: str, dosage: str, route: str, time: str, excerpt: str}`)
- `missing_fields`: JSON (list of strings, e.g. `["temperature", "glucose_context"]`)
- `has_critical_values`: Boolean, default False
- `critical_acknowledged`: Boolean, default False
- `extraction_engine`: String(30) (`"gemini"` or `"regex_fallback"`)
- `created_at`: DateTime (default UTC now)

### 3.5 `care_tasks`
- `id`: Integer, Primary Key, Autoincrement
- `visit_id`: Integer, ForeignKey(`visits.id`), Indexed
- `description`: Text, Not Null
- `due_date`: String(50), Nullable
- `priority`: String(20), default `"routine"` (`"urgent"` / `"routine"`)
- `is_completed`: Boolean, default False
- `created_at`: DateTime (default UTC now)

### 3.6 `audit_logs`
- `id`: Integer, Primary Key, Autoincrement
- `visit_id`: Integer, ForeignKey(`visits.id`), Indexed
- `action`: String(50), Not Null (e.g., `"extracted"`, `"edited_vital"`, `"critical_confirmed"`, `"finalized"`)
- `actor`: String(100), default `"Nurse"`
- `details`: JSON, Nullable (before/after delta or verification note)
- `timestamp`: DateTime (default UTC now)

---

## 4. API Endpoints (FastAPI)

All endpoints automatically provide interactive documentation at `/docs` (Swagger) and `/redoc`.

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/` | Web dashboard (Jinja2) |
| `GET` | `/documentation` | Quick dictation & consultation capture page |
| `GET` | `/patient/{id}/history` | Patient timeline and historical visits |
| `GET` | `/api/patients` | List all active patients (JSON) |
| `GET` | `/api/patients/{id}` | Get specific patient details |
| `POST` | `/api/transcripts/import` | Ingest transcript from Wispr MCP, file upload, or manual paste |
| `POST` | `/api/visits/extract` | Run clinical extraction (Gemini or Fallback Regex) on transcript |
| `POST` | `/api/visits/clarify` | Generate targeted follow-up inquiries for missing/ambiguous fields |
| `POST` | `/api/visits/verify` | Acknowledge critical values and commit field edits |
| `POST` | `/api/visits/finalize` | Finalize visit, lock record, create care tasks and audit trail |
| `GET` | `/api/visits/{id}/handover` | Generate SBAR shift handover summary |
| `GET` | `/api/visits/{id}/pdf` | Download formatted ReportLab clinical visit report |

---

## 5. Clinical Safety & Threshold Rules

```
Systolic BP:     Normal [90 - 140]    | Alert [141 - 160]   | Critical (>160 or <90)
Diastolic BP:    Normal [60 - 90]     | Alert [91 - 100]    | Critical (>100 or <60)
SpO2:            Normal [95 - 100%]   | Alert [92 - 94%]    | Critical (<92%)
Pulse:           Normal [60 - 100 bpm]| Alert [101 - 110]   | Critical (>110 or <50)
Temperature:     Normal [97.0 - 99.5°F]| Alert [99.6 - 101.4]| Critical (>101.5°F)
Blood Glucose:   Normal [70 - 180]    | Alert [181 - 250]   | Critical (<70 or >250)
```
- When any value enters **Critical** or **Alert**, `has_critical_values` is set to `True`.
- The user interface blocks finalizing until the nurse reviews the critical alert card and confirms verification.
