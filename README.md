# NurseVoice — Voice-First Clinical Documentation Assistant

NurseVoice is a voice-first clinical documentation platform designed for home healthcare in India. It converts bedside dialogues and nurse dictations in English and Hindi into verified, structured electronic medical records with complete human verification and strict patient portal isolation.

---

## Screenshots

| Clinical Verification Workspace | Interactive Landing Page |
|---|---|
| ![Clinical Verification Workspace](docs/screenshots/mayo_verification_desktop.png) | ![Interactive Landing Page](docs/screenshots/landing_desktop.png) |

| Patient History & Encounters | Role-Isolated Patient Portal |
|---|---|
| ![Patient History](docs/screenshots/mayo_patient_history_desktop.png) | ![Patient Portal](docs/screenshots/patient_portal_desktop.png) |

---

## Problem & Solution

### The Challenge
Home healthcare nurses in India manage heavy visit schedules while caring for patients in bilingual environments (Hindi and English). Documenting vitals, symptom progressions, administered medications, and care tasks manually after every visit is time-consuming and error-prone. Standard generic AI transcription tools frequently hallucinate medical values, confuse clause contexts (such as recording a pulse of 80 as a temperature of 80), and bypass essential nurse verification.

### The NurseVoice Solution
NurseVoice provides a structured, multi-stage clinical documentation pipeline:
1. **Consent & Voice Ingestion:** Verifiable patient consent capture before bedside recording, supporting both quick post-visit dictation and live consultation dialogue ingestion.
2. **Conservative Clinical Extraction:** Clause-local extraction prevents vital cross-contamination. Explicit units are required, and ambiguous or unmentioned values remain unset.
3. **Universal Human Verification:** Every extracted vital, symptom, procedure, and medication must be individually accepted, edited, or rejected by the visiting nurse before finalization.
4. **Conversational Voice Corrections:** Nurses can issue spoken corrections (e.g. *"Change blood pressure to 130 over 85"*), preview diffs in real time, and commit atomic revisions.
5. **Role-Based Isolation & Patient Portal:** Visiting nurses access only their assigned patients; patients access only nurse-finalized, released encounter summaries and official PDF records. Internal drafts, rejected extractions, and clinician audit logs are strictly isolated.

---

## Key Features

- **Dual Documentation Modes:**
  - **Mode 1 (Quick Dictation):** Spoken post-visit notes captured via browser speech or Wispr Flow desktop dictation.
  - **Mode 2 (Bedside Consultation):** Multilingual doctor/nurse/patient dialogues ingested via live Wispr Notetaker MCP or validated synthetic scenarios with speaker diarization.
- **Conservative Extraction Engine:**
  - Cloud extraction powered by Google Gemini (default: `gemini-3.5-flash-lite`, configurable) with structured JSON output.
  - Automatic, key-free local regex fallback for fully offline operation without external API dependencies.
  - Clause-bound isolation ensures pulse, temperature, blood pressure, and glucose readings never bleed across context boundaries.
- **Two-Phase Human Verification:**
  - Interactive verification workspace with item-by-item status badges (*Accepted*, *Edited*, *Rejected*).
  - Voice-guided correction pipeline with side-by-side revision previews.
  - Finalized records become immutable with SHA-256 revision binding and append-only audit logs.
- **SBAR Handovers & PDF Generation:**
  - Automated Situation-Background-Assessment-Recommendation (SBAR) clinical handovers generated deterministically from finalized records.
  - Downloadable official clinical summary PDFs generated server-side using ReportLab.
- **Patient Portal Isolation:**
  - Dedicated `/patient/dashboard` endpoint providing patient demographics, allergy warnings, physiological trends, and PDF encounter reports.
  - Strict security boundary prevents patients from viewing internal clinician notes, unfinalized drafts, or unverified care tasks.
- **Institutional Design System:**
  - Clean healthcare UI inspired by Mayo Clinic design standards, built with a 60-30-10 palette (Sage Green `#9CAF88`, Concrete Grey `#A7A7A7`, Burnt Amber `#CC5500`).
  - Offline, locally vendored presentation assets (`p5.js`, `vanta.topology.js`, `gsap.js`, `lenis.js`) with zero third-party CDN dependencies.
  - Fully responsive on desktop and mobile, with automatic suppression of motion effects under `prefers-reduced-motion` and on touch devices.

---

## Wispr Flow & Notetaker MCP Integration

NurseVoice integrates with the **Wispr Flow** ecosystem across two primary patterns:

1. **Wispr Flow Desktop Dictation:**
   - Nurses use Wispr Flow's native desktop application to dictate visit summaries and voice corrections directly into NurseVoice's dictation and correction textareas in English, Hindi, or mixed code-switched phrasing.
2. **Wispr Notetaker Remote MCP Integration:**
   - Live bedside consultations connect to the Wispr Flow Model Context Protocol (MCP) server (`https://api.wisprflow.ai/connect/mcp`) via **Streamable HTTP transport**.
   - The backend discovers available remote tools (`list_meetings`, `get_meeting_transcript`), authenticates via OAuth 2.0 Bearer tokens, matches meeting IDs to approved patient records, and streams verbatim diarized transcripts into the clinical pipeline.
   - An interactive local CLI (`python scripts/wispr_oauth_login.py`) handles token acquisition, and Docker volume mounts (`docker-compose.override.yml`) persist refreshed OAuth credentials across container lifecycles.

---

## Architecture & Technology Stack

```
                              Bedside Audio / Dictation
                                         │
                                         ▼
                 ┌──────────────────────────────────────────────┐
                 │          Ingestion & Consent Layer           │
                 │  • Web Speech API (Browser Dictation)        │
                 │  • Wispr Flow Desktop (System Audio Input)   │
                 │  • Wispr Notetaker MCP (Streamable HTTP)     │
                 └──────────────────────┬───────────────────────┘
                                        │
                                        ▼
                 ┌──────────────────────────────────────────────┐
                 │          FastAPI Application Core            │
                 │  • Session Auth & Argon2id Password Hashing  │
                 │  • Role Scopes: Staff vs. Isolated Patient   │
                 │  • CSRF Protection & Login Brute-Force Guard │
                 └──────────────────────┬───────────────────────┘
                                        │
                         ┌──────────────┴──────────────┐
                         ▼                             ▼
             ┌───────────────────────┐     ┌───────────────────────┐
             │   Gemini Cloud LLM    │     │ Offline Regex Engine  │
             │ (gemini-3.5-flash-lite)│    │ (Local Fallback)      │
             └───────────┬───────────┘     └───────────┬───────────┘
                         └──────────────┬──────────────┘
                                        │
                                        ▼
                 ┌──────────────────────────────────────────────┐
                 │       Universal Verification Workspace       │
                 │  • Item-Level Accept / Edit / Reject         │
                 │  • Voice Corrections & Revision Binding      │
                 │  • Audit Trail & Immutable Record Guard      │
                 └──────────────────────┬───────────────────────┘
                                        │
                         ┌──────────────┴──────────────┐
                         ▼                             ▼
             ┌───────────────────────┐     ┌───────────────────────┐
             │   Clinical Handover   │     │ Patient Health Portal │
             │   • SBAR Handover     │     │ • Trend Tracking      │
             │   • Staff Dashboard   │     │ • Released Visit PDFs │
             └───────────────────────┘     └───────────────────────┘
```

- **Backend Framework:** FastAPI, Starlette, Uvicorn, Python 3.11+
- **Database & ORM:** SQLAlchemy with SQLite (WAL mode, foreign key enforcement)
- **Security & Cryptography:** Argon2id (`argon2-cffi`), HMAC SHA-256 digests, SameSite cookies
- **Extraction:** Google Gemini API (`google-genai` SDK, default: `gemini-3.5-flash-lite`) with regex-based deterministic fallback
- **Document Generation:** ReportLab (clinical PDF summaries and handover reports)
- **Frontend Architecture:** Jinja2 server templates, Bootstrap 5.3, vanilla JavaScript, Phosphor Icons
- **Vendored Motion Libraries:** GSAP 3.12, ScrollTrigger, Lenis 1.1, Vanta Topology 0.5, p5.js 1.9

---

## Docker Quickstart

NurseVoice runs out of the box with zero external dependencies, cloud accounts, or API keys required.

### 1. Build and Start Container
```bash
docker compose up --build
```

### 2. Access the Application
The web service starts on `http://127.0.0.1:8000`:
- **Readiness check:** [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)
- **Public landing page:** [http://127.0.0.1:8000/](http://127.0.0.1:8000/)
- **Sign-in portal:** [http://127.0.0.1:8000/login](http://127.0.0.1:8000/login)

---

## Demo Credentials

When running in demonstration mode (`DEMO_MODE=true`, the default in Docker Compose), pre-seeded synthetic patient records and test credentials are automatically initialized:

- **Common Demo Password:** `NurseVoice-demo-only!`
- **Visiting Nurse Staff Accounts:**
  - `nurse.one` (Assigned to patient Ramesh Sharma, `SYN-PAT-101`)
  - `nurse.two` (Assigned to patient Maya Banerjee, `SYN-PAT-102`)
- **Patient Portal Accounts:**
  - `patient.one` (Access to Ramesh Sharma's released health record)
  - `patient.two` (Access to Maya Banerjee's released health record)

The sign-in interface features one-click demo prefill buttons when `DEMO_MODE` is enabled. In production (`DEMO_MODE=false`), demo accounts and prefill controls are completely omitted.

---

## Configuration & Environment Variables

Copy `.env.example` to create your local `.env`:

```bash
cp .env.example .env
```

| Variable | Default | Purpose |
|---|---|---|
| `ENV` | `development` | Environment mode (`development`, `demo`, `production`). |
| `PORT` | `8000` | Application HTTP port. |
| `DEMO_MODE` | `false` | Enables synthetic demo account provisioning and test scenarios. |
| `SECRET_KEY` | *(auto-generated)* | Key used for cryptographic signing and session binding. |
| `COOKIE_SECURE` | `true` | Enforces HTTPS-only cookies (set `false` for local HTTP testing). |
| `SESSION_HOURS` | `8` | User session lifetime in hours (1–168). |
| `DATABASE_URL` | `sqlite:///./instance/nursevoice.db` | SQLAlchemy database connection string. |
| `GEMINI_API_KEY` | *(empty)* | Optional. Google Gemini API key for structured cloud extraction. When omitted, the local regex engine handles extraction. |
| `WISPR_MCP_URL` | `https://api.wisprflow.ai/connect/mcp` | Wispr Flow remote MCP endpoint. |
| `WISPR_MCP_OAUTH_TOKEN` | *(empty)* | Optional. Bearer token for Wispr Flow MCP requests. |
| `WISPR_MEETING_PATIENTS` | `{}` | JSON map of approved Wispr meeting IDs to patient UIDs. |
| `TRUSTED_ORIGINS` | `[]` | JSON list of exact allowed reverse-proxy origins for CSRF checks. |

---

## Local Development (Without Docker)

Run commands from the repository root with a Python 3.11+ virtual environment active:

```bash
# 1. Create and activate virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# 2. Install dependencies
python -m pip install -r requirements.txt

# 3. Seed synthetic demo database
python scripts/seed_database.py

# 4. Start local development server
python -m uvicorn app.main:app --reload --port 8000
```

---

## Test Verification

The codebase includes an extensive offline test suite covering authentication, database migrations, conservative extraction rules, verification workflows, and patient portal isolation:

```bash
# Run default offline test suite
python -m pytest tests/ -q

# Run with optional live Gemini API integration tests (requires GEMINI_API_KEY)
python -m pytest -m live
```

---

## Security & Privacy Considerations

- **Human-in-the-Loop Safeguard:** NurseVoice is strictly a clinical documentation assistant. It never prescribes medications, renders medical diagnoses, or finalizes health records without explicit nurse verification.
- **Data Isolation:** Patient portal sessions cannot access internal nurse documentation workspaces, unverified drafts, or clinician-only care tasks.
- **Credential Storage:** User credentials are hashed using salted Argon2id. Sessions are digest-indexed and protected with `SameSite=Lax` and `HttpOnly` cookie attributes.
- **Consent Governance:** Audio ingestion workflows require explicit confirmation of patient consent prior to initiating transcript ingestion.
- **Synthetic Data Notice:** All seed records, transcripts, and patient names provided in `data/` and `instance/` are synthetic, de-identified clinical representations created strictly for demonstration purposes.

---

## Future Roadmap

- **EHR System Interoperability:** Native export to FHIR (Fast Healthcare Interoperability Resources) JSON format for seamless integration with hospital EHR systems.
- **Expanded Regional Languages:** Direct support for Tamil, Telugu, Marathi, and Bengali medical dialogue models alongside Hindi and English.
- **Offline Edge Inference:** On-device quantized model deployment for rural home healthcare visits with zero network connectivity.
- **Digital Signatures:** Cryptographic signing of finalized visit summaries using national healthcare practitioner identity certificates.

---

## License

This project is licensed under the [MIT License](LICENSE).  
Vendored client libraries are licensed under their respective open-source licenses as documented in [app/static/vendor/LICENSES.md](app/static/vendor/LICENSES.md).
