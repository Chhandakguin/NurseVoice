# NurseVoice: Requirements & Technical Blueprint (Finalized)

## 1. Hackathon Submission Deliverables

| Deliverable | Specification |
| :--- | :--- |
| **GitHub Repository** | Public and accessible source code repository |
| **Docker Setup** | `docker-compose.yml` with single-command startup (`docker compose up --build`) |
| **Key-Free Screen** | Main application screen and basic exploration must open without secret API keys |
| **Environment Variables** | `.env.example` with clear placeholders; application boots cleanly even without a `.env` file |
| **Original Code** | Approximately 300+ lines of original Python (FastAPI) and JavaScript code written during the hackathon |
| **Demo Video** | Public or unlisted YouTube video, maximum 3 minutes duration |
| **Pitch Deck** | PDF presentation, maximum 10 MB file size |
| **Live Application** | Optional deployed instance on Render (bonus if functional) |

---

## 2. Scoped MVP Feature Matrix

### P0 — Essential (Must Build for MVP)
- [x] **Pre-Phase 1 Wispr MCP Feasibility Test:** 45–60 minute timeboxed spike to test Python MCP authentication and transcript retrieval before building Phase 1.
- [x] **Patient Dashboard & Selection:** Select from synthetic patient profiles; view past documentation.
- [x] **Recording Consent Gate (Privacy):** Explicit consent check before initiating conversation recording or importing bedside audio.
- [x] **Mode 1 — Quick Dictation:** Hands-free post-visit observations via Wispr Flow into textarea.
- [x] **Mode 2 — Full Consultation:** Ambient nurse–patient conversation capture via Wispr Notetaker with MCP transcript retrieval.
- [x] **Manual Transcript Import:** Unbreakable fallback allowing copy-pasting or file upload of transcripts.
- [x] **Multilingual AI Extraction:** Extract vitals, symptoms, procedures, and medications from Hindi, Bengali, English, and Hinglish.
- [x] **Speaker & Timestamp Preservation:** Maintain traceability by linking extracted clinical observations to speaker tags and timestamps.
- [x] **Missing-Field Detection:** Identify missing standard observations (e.g., temperature not taken, glucose timing unspecified).
- [x] **Conversational Voice Corrections:** Allow nurses to modify or correct extracted fields using voice input or manual editing.
- [x] **Universal Clinical Verification:** Nurse must explicitly confirm **all** extracted vitals and medication dosages (not just abnormal values). Any correction resets verification status. Backend strictly blocks finalization of unverified records.
- [x] **Implausible / Ambiguous Value Flagging:** Flag biologically implausible or ambiguous readings for immediate nurse review (replaces rigid universal normal/critical classifications).
- [x] **Relational Database Storage:** SQLite with WAL mode, foreign keys, and SQLAlchemy 2.0 storing 6 core tables with measurement units, revisions, and consent status.
- [x] **Patient Visit History:** Chronological visit timeline and historical records.
- [x] **Shift-Handover Generation:** Automated SBAR summary synthesizing **only confirmed observations and existing care tasks** (strictly no generated medical recommendations or diagnoses).
- [x] **PDF Record Export:** Generate printable, formatted clinical visit notes via ReportLab.
- [x] **Limited Key-Free Demo Mode:** Clearly labelled fallback using Python regex/heuristics for offline or key-free demonstration.
- [x] **Synthetic Patient Data Only:** All patient records used in the hackathon are 100% synthetic for privacy compliance.

### P1 — High Value / Additional Advantage
- [x] **Spoken AI Feedback:** In-browser Web SpeechSynthesis readbacks of clarification questions and confirmation summaries.
- [x] **In-Browser Web Speech Fallback:** Native microphone speech-to-text supporting `hi-IN`, `bn-IN`, and `en-IN`.
- [ ] **Documentation Performance Dashboard:** Metrics on documentation time saved and visit counts (if time permits).

### P2 — Future Development (Post-Hackathon)
- Agency multi-tenant authentication & access control
- Hospital EHR / FHIR integration
- Offline local audio synchronization
- Custom in-house speech recognition engine

---

## 3. Database Schema (6 Core Tables)

### 3.1 `patients` (Synthetic Data Only)
- `id`: Integer, Primary Key, Autoincrement
- `patient_uid`: String(32), Unique, Indexed (e.g., `"SYN-PAT-101"`)
- `name`: String(120), Not Null
- `age`: Integer, Not Null
- `gender`: String(20), Not Null
- `phone`: String(20), Nullable
- `address`: Text, Nullable
- `conditions`: JSON (e.g., `["Type 2 Diabetes", "Hypertension"]`)
- `allergies`: JSON (e.g., `["Penicillin"]`)
- `attending_physician`: String(120), Nullable
- `emergency_contact`: String(120), Nullable
- `created_at`: DateTime (UTC)

### 3.2 `visits`
- `id`: Integer, Primary Key, Autoincrement
- `patient_id`: Integer, ForeignKey(`patients.id`), Indexed
- `visit_date`: DateTime, Not Null (default UTC now)
- `nurse_name`: String(100), Not Null
- `mode`: String(30), Not Null (`"quick_dictation"` or `"full_consultation"`)
- `consent_status`: String(20), Not Null (`"given"`, `"refused"`, `"not_applicable"`)
- `external_meeting_id`: String(100), Nullable (Wispr Notetaker meeting identifier)
- `status`: String(30), Not Null (`"draft"`, `"in_review"`, `"verified"`, `"finalized"`)
- `created_at`: DateTime (UTC)
- `updated_at`: DateTime (UTC)

### 3.3 `transcripts`
- `id`: Integer, Primary Key, Autoincrement
- `visit_id`: Integer, ForeignKey(`visits.id`), Indexed
- `raw_text`: Text, Not Null
- `source`: String(50), Not Null (`"wispr_mcp"`, `"wispr_flow"`, `"manual_import"`, `"web_speech"`)
- `detected_language`: String(20), Nullable (`"hi"`, `"bn"`, `"en"`, `"mixed"`)
- `speaker_segments`: JSON, Nullable (list of `{speaker: "Nurse"|"Patient", text: str, timestamp_start: str, timestamp_end: str}`)
- `created_at`: DateTime (UTC)

### 3.4 `clinical_records`
- `id`: Integer, Primary Key, Autoincrement
- `visit_id`: Integer, ForeignKey(`visits.id`), Unique, Indexed
- `record_revision`: Integer, default 1 (increments upon each correction/update)
- `verification_status`: String(30), default `"unverified"` (`"unverified"`, `"in_review"`, `"verified"`, `"finalized"`)
- `systolic_bp`: Integer, Nullable
- `diastolic_bp`: Integer, Nullable
- `pulse`: Integer, Nullable
- `respiratory_rate`: Integer, Nullable
- `spo2`: Float, Nullable
- `temperature`: Float, Nullable
- `blood_glucose`: Float, Nullable
- `glucose_context`: String(30), Nullable (`"Fasting"`, `"Postprandial"`, `"Random"`)
- `measurement_units`: JSON (e.g., `{"bp": "mmHg", "pulse": "bpm", "spo2": "%", "temperature": "°F", "glucose": "mg/dL"}`)
- `symptoms`: JSON (list of `{description: str, severity: str, source: str, excerpt: str, verified: bool}`)
- `observations`: JSON (list of `{text: str, category: str, excerpt: str, verified: bool}`)
- `procedures`: JSON (list of `{name: str, notes: str, excerpt: str, verified: bool}`)
- `medications`: JSON (list of `{name: str, dosage: str, route: str, time: str, excerpt: str, verified: bool}`)
- `missing_fields`: JSON (list of strings e.g., `["temperature"]`)
- `flagged_ambiguities`: JSON (list of `{field: str, reason: str, value: Any}`)
- `confirmed_by_nurse`: Boolean, default False
- `extraction_engine`: String(30) (`"gemini"` or `"regex_fallback_demo"`)
- `created_at`: DateTime (UTC)
- `updated_at`: DateTime (UTC)

### 3.5 `care_tasks`
- `id`: Integer, Primary Key, Autoincrement
- `visit_id`: Integer, ForeignKey(`visits.id`), Indexed
- `description`: Text, Not Null
- `due_date`: String(50), Nullable
- `priority`: String(20), default `"routine"` (`"urgent"` / `"routine"`)
- `is_completed`: Boolean, default False
- `created_at`: DateTime (UTC)

### 3.6 `audit_logs`
- `id`: Integer, Primary Key, Autoincrement
- `visit_id`: Integer, ForeignKey(`visits.id`), Indexed
- `action`: String(50), Not Null (`"consent_recorded"`, `"extracted"`, `"voice_correction"`, `"manual_edit"`, `"verification_reset"`, `"all_verified"`, `"finalized"`)
- `actor`: String(100), default `"Nurse"`
- `revision`: Integer, Not Null
- `details`: JSON, Nullable (tracks deltas and verification state changes)
- `timestamp`: DateTime (UTC)

---

## 4. Clinical Verification & Safety Gateways

1. **Mandatory Verification of All Extracted Vitals & Medications:**
   - Every extracted vital sign and medication dosage must be reviewed and confirmed by the nurse before a record can be finalized.
   - The UI displays an unverified badge until the nurse confirms each item or clicks "Confirm All Extracted Values".
2. **Verification Invalidation on Correction:**
   - If a nurse modifies any value (via voice correction or typing), `confirmed_by_nurse` is reset to `False`, `record_revision` is incremented, and an audit log entry (`"verification_reset"`) is logged.
3. **Backend Enforcement:**
   - The `/api/visits/finalize` endpoint checks that `verification_status == "verified"` and `confirmed_by_nurse == True`. If not, it rejects finalization with HTTP 400 Bad Request.
4. **Implausible / Ambiguous Value Flagging (No Universal Normal/Critical Classifications):**
   - Universal "normal" ranges can mislead clinicians across heterogeneous patient populations.
   - Instead, NurseVoice detects **biologically implausible** values (e.g., Systolic BP > 300 or < 40 mmHg, SpO2 > 100% or < 30%, Pulse > 250 bpm, Temp > 115°F) or **ambiguous context** (e.g., blood glucose recorded without fasting/post-meal context) and highlights them with amber review flags.
5. **Strict Handover Guardrail:**
   - The SBAR handover generator synthesizes **only confirmed observations and documented care tasks**. It strictly refuses to invent or extrapolate clinical diagnoses or medical recommendations.

## 5. Phase 7 identity and access requirements

Use Argon2id credentials, digest-only expiring and revocable sessions, login throttling and session-bound CSRF. Staff require a persisted assignment to access a patient. Patient accounts require an independently verified link to one patient and receive a separate finalized, nurse-confirmed view. Preserve legacy clinical identities while recording authenticated staff IDs for new visits and audit events. Live meeting access requires an operator-supplied consultation-to-patient mapping and affirmative consent. The [authorization inventory](../docs/AUTHORIZATION.md) specifies the schema, route coverage, deployment and demo provisioning.
