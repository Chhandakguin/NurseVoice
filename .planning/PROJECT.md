# NurseVoice: Voice-First Nursing Documentation Assistant

> **Tagline:** Less paperwork. More patient care.  
> **Core Selling Feature:** Convert an entire nurse–patient conversation or a short spoken visit summary into a verified, structured nursing record with minimal manual intervention.

---

## 1. Executive Summary & Strategy

Home healthcare nurses across India face significant administrative burdens while documenting patient visits, vital signs, nursing procedures, and clinical observations. 

Rather than unnecessarily building custom speech-processing infrastructure, **NurseVoice** adopts a **Wispr-First strategy**:
- Leveraging **Wispr Flow** for rapid, hands-free multilingual dictation.
- Integrating **Wispr Notetaker** to capture complete nurse–patient bedside conversations.
- Using the **Python MCP SDK** to retrieve rich, speaker-labeled consultation transcripts directly into the clinical workflow.
- Backing this with an **unbreakable fallback architecture (Plan B)** ensuring that hackathon judges and users can run the entire system smoothly even without Wispr installed or without cloud AI API keys.

The core processing philosophy is strict **human-in-the-loop clinical safety**: the AI proposes structured clinical data, deterministic rules validate it against medical safety thresholds, and the nurse reviews and verifies all values before final commit.

---

## 2. Two Primary User Workflows

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                              NURSEVOICE WORKFLOWS                               │
└─────────────────────────────────────────────────────────────────────────────────┘
           │                                                   │
     [Mode 1: Quick Docs]                           [Mode 2: Full Consultation]
  Post-visit nursing summary                     Complete nurse-patient conversation
           │                                                   │
  Wispr Flow / Web Speech API                   Wispr Notetaker / MCP Transcript
           │                                                   │
           └─────────────────────────┬─────────────────────────┘
                                     │
                                     ▼
                ┌─────────────────────────────────────────┐
                │       Multilingual Clinical Engine      │
                │  (Gemini API + Python Regex Fallback)   │
                └─────────────────────────────────────────┘
                                     │
                                     ▼
                ┌─────────────────────────────────────────┐
                │      Safety & Verification Gateway      │
                │  - Critical value detection & alerts    │
                │  - Missing-field identification         │
                │  - Traceable source excerpts & speakers │
                │  - SpeechSynthesis voice readback       │
                └─────────────────────────────────────────┘
                                     │
                                     ▼
                ┌─────────────────────────────────────────┐
                │      Structured Record Persistence      │
                │  - SQLite (WAL mode) / SQLAlchemy 2.0   │
                │  - SBAR shift handover generation       │
                │  - ReportLab PDF export                 │
                └─────────────────────────────────────────┘
```

1. **Mode 1: Quick Documentation (Post-visit nursing observations):**
   - The nurse dictates a concise visit summary in Hindi, Bengali, English, or mixed speech.
   - Ideal for quick check-ins, routine dressing updates, or rapid vital checks.
2. **Mode 2: Full Consultation (Complete nurse–patient conversation):**
   - Wispr Notetaker captures the ambient conversation during the entire home visit.
   - The transcript is pulled via the Wispr Model Context Protocol (MCP) server or uploaded manually.
   - Extracts clinical observations while preserving **source excerpts, speaker labels, and timestamps** for full clinical auditability and traceability.

---

## 3. Plan A vs Plan B — Voice & Integration Architecture

| Function | Plan A (Wispr-First: Preferred) | Plan B (Independent Fallback: Zero-Lockout) |
| :--- | :--- | :--- |
| **Short Voice Input** | Wispr Flow Dictation into textarea | In-browser Web Speech API (`hi-IN`, `bn-IN`, `en-IN`) |
| **Full Conversation** | Wispr Notetaker bedside recording | Manual transcript import (copy-paste / text file upload) |
| **Transcript Retrieval** | Wispr MCP client integration | Direct web UI import / synthetic demo presets |
| **Clinical Extraction** | Google Gemini API (`google-genai`) | Pure Python Regex & heuristic deterministic engine |
| **Voice Corrections** | Wispr Flow dictation | In-browser speech recognition |
| **Spoken Feedback** | Browser SpeechSynthesis API | Browser SpeechSynthesis API |
| **Zero-API-Key Operation** | Automatic fallback to Regex engine | Automatic fallback to Regex engine |

---

## 4. Technology Stack & Rationale

| Layer | Technology | Rationale |
| :--- | :--- | :--- |
| **Backend Framework** | **Python 3.11+ and FastAPI** | High-performance ASGI, built-in Pydantic v2 integration, native OpenAPI/Swagger docs at `/docs`, async MCP and AI client compatibility. |
| **ASGI Server** | **Uvicorn** | Fast, production-grade ASGI server for asynchronous request handling. |
| **Frontend & UI** | **HTML5, CSS3, JavaScript (ES6+), Bootstrap 5** | Responsive mobile-first UI tailored for nurses using smartphones/tablets in the field. Jinja2 templates for rapid server-rendered views. |
| **Database** | **SQLite + SQLAlchemy 2.0** | Zero-config, single-file relational database with WAL (Write-Ahead Logging) and foreign key enforcement; fully capable of ~90,000+ records/year. |
| **Voice Dictation** | **Wispr Flow** | Best-in-class multilingual voice-to-text dictation. |
| **Ambient Conversation** | **Wispr Notetaker + Python MCP SDK** | Ambient meeting recording with speaker diarization and transcript retrieval. |
| **AI Extraction Engine** | **Gemini API (`google-genai`)** | Multilingual semantic reasoning, JSON schema output, and missing field detection. |
| **Data Validation** | **Pydantic v2** | Strict schema validation, type enforcement, and boundary checks. |
| **Fallback Engine** | **Python Regex & Heuristics** | Guarantees the application runs and demonstrates clinical extraction without any external API keys. |
| **Spoken TTS** | **Web SpeechSynthesis API** | Native in-browser audio questions and critical-value confirmations without audio streaming latency. |
| **PDF Generation** | **ReportLab** | Generates official, printable nursing visit sheets and shift handover cards. |
| **Containerization** | **Docker & Docker Compose** | One-command startup (`docker compose up --build`), persistent SQLite data volume. |
| **Automated Testing** | **Pytest + HTTPX** | Comprehensive test coverage for APIs, database models, Pydantic schemas, and regex fallback. |

---

## 5. Differentiating Clinical Features

1. **Traceable Clinical Documentation:** Rather than presenting an opaque summary, NurseVoice links extracted findings back to the original transcript excerpt, speaker tag (Nurse vs Patient), and timestamp.
2. **Clinical Safety Gateways:** Critical vitals (e.g. Systolic BP > 160 or < 90, SpO2 < 92%) trigger mandatory visual acknowledgement before records can be committed to the database.
3. **Missing-Field Inquiries:** The system flags unrecorded vital signs or missing wound assessments, prompting the nurse with spoken follow-up questions.
4. **SBAR Shift Handovers:** Generates standardized **Situation-Background-Assessment-Recommendation** clinical handovers for seamless care continuity.
5. **Zero-Setup Demo Guarantee:** The application boots cleanly without requiring a `.env` file or external API keys, populated with realistic synthetic Indian home healthcare patients.
