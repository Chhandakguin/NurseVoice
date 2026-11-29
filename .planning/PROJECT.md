# NurseVoice: Voice-First Nursing Documentation Assistant

> **Tagline:** Less paperwork. More patient care.  
> **Core Selling Feature:** Convert an entire nurse–patient conversation or a short spoken visit summary into a verified, structured nursing record with minimal manual intervention.

---

## 1. Executive Summary & Strategy

Home healthcare nurses across India face significant administrative burdens while documenting patient visits, vital signs, nursing procedures, and clinical observations. 

Rather than building speech-processing infrastructure from scratch, **NurseVoice** maximizes the power of **Wispr Flow**:
- **Wispr Flow** for rapid, hands-free multilingual dictation.
- **Wispr Notetaker** to capture ambient nurse–patient bedside conversations.
- **Python MCP SDK** to retrieve rich, speaker-labeled consultation transcripts directly into the clinical workflow (with an initial 45-minute feasibility spike in Phase 0).
- An **unbreakable fallback architecture (Plan B)** ensuring that hackathon judges and users can run the entire system smoothly via manual transcript import, browser speech recognition, and a **clearly labelled key-free demo extraction engine**.

---

## 2. Hackathon Deliverables

1. **Public GitHub Repository:** Clean source code, comprehensive commit history, documentation.
2. **Docker Compose Setup:** One-command startup (`docker compose up --build`), persistent SQLite data.
3. **Key-Free Application:** Main screen and demo exploration functional without secret API keys.
4. **Environment Variables:** `.env.example` with clear placeholders; graceful startup without `.env`.
5. **Original Code:** 300+ lines of original Python (FastAPI) and JavaScript code written during the hackathon.
6. **Demo Video:** Public or unlisted YouTube video, maximum 3 minutes.
7. **Pitch Deck:** PDF presentation, maximum 10 MB.
8. **Live Deployment:** Optional live deployment on Render.

---

## 3. Two Primary User Workflows

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                              NURSEVOICE WORKFLOWS                               │
└─────────────────────────────────────────────────────────────────────────────────┘
           │                                                   │
     [Mode 1: Quick Docs]                           [Mode 2: Full Consultation]
  Post-visit nursing summary                     Complete nurse-patient conversation
           │                                                   │
  Wispr Flow / Web Speech API                     Consent Check -> Wispr Notetaker / MCP
           │                                                   │
           └─────────────────────────┬─────────────────────────┘
                                     │
                                     ▼
                ┌─────────────────────────────────────────┐
                │       Multilingual Clinical Engine      │
                │     - Gemini API (google-genai)         │
                │     - Limited Regex Demo Fallback       │
                │     - Traceable excerpts & timestamps   │
                │     - Flag implausible/ambiguous values │
                └─────────────────────────────────────────┘
                                     │
                                     ▼
                ┌─────────────────────────────────────────┐
                │      Verification & Correction Loop     │
                │  - Universal confirmation of all vitals │
                │    and medication dosages               │
                │  - Conversational voice corrections     │
                │  - Reset verification on edit           │
                │  - Backend enforcement before finalize  │
                └─────────────────────────────────────────┘
                                     │
                                     ▼
                ┌─────────────────────────────────────────┐
                │      Structured Record Persistence      │
                │  - SQLite (WAL mode) / SQLAlchemy 2.0   │
                │  - Objective SBAR handovers (no recs)   │
                │  - ReportLab PDF export                 │
                └─────────────────────────────────────────┘
```

1. **Mode 1: Quick Documentation (Post-visit nursing observations):**
   - The nurse dictates a concise visit summary in Hindi, Bengali, English, or mixed speech.
   - Ideal for quick check-ins, routine dressing updates, or rapid vital checks.
2. **Mode 2: Full Consultation (Complete nurse–patient conversation):**
   - Checks recording consent before audio capture.
   - Wispr Notetaker captures the ambient conversation during the home visit.
   - The transcript is pulled via the Wispr MCP server or uploaded manually.
   - Extracts clinical observations while preserving **source excerpts, speaker labels, and timestamps** for full clinical auditability.

---

## 4. Clinical Safety, Verification & Privacy Guardrails

> [!IMPORTANT]
> **Universal Clinical Verification:** The nurse must explicitly review and confirm **all** extracted vital signs and medication dosages—not merely abnormal ones. The backend strictly blocks finalizing records until verified.
> 
> **Verification Reset on Correction:** If any value is adjusted (via conversational voice correction or typing), the verification status is automatically reset to `unverified`, the record revision increments, and the nurse must re-confirm.
> 
> **No Universal Normal/Critical Classifications:** Rather than assuming rigid universal "normal" thresholds across diverse patients, NurseVoice flags **biologically implausible or ambiguous readings** (e.g. BP > 300 mmHg, SpO2 > 100%, glucose without meal context) for explicit clinical review.
> 
> **Objective Handovers (No Medical Recommendations):** Shift-handover reports synthesize **only confirmed observations and documented care tasks**. NurseVoice strictly refuses to generate unprompted medical diagnoses or clinical recommendations.
> 
> **Privacy & Synthetic Data:** Bedside conversation recording requires explicit patient consent. All patient records used in the hackathon are **100% synthetic**.

---

## 5. Technology Stack & Rationale

| Layer | Technology | Rationale |
| :--- | :--- | :--- |
| **Backend Framework** | **Python 3.11+ and FastAPI** | High performance, native Pydantic v2 support, automatic Swagger docs at `/docs`, async MCP support. |
| **ASGI Server** | **Uvicorn** | Production-ready ASGI server for concurrent requests. |
| **Frontend & UI** | **HTML5, CSS3, JavaScript, Bootstrap 5** | Clean, responsive clinical interface designed for mobile and tablet use. Jinja2 templating. |
| **Database** | **SQLite + SQLAlchemy 2.0** | Relational persistence with WAL mode, foreign keys, and persistent volume support. Tracks revisions and consent. |
| **Voice Dictation** | **Wispr Flow** | Multilingual voice-to-text dictation into text areas. |
| **Ambient Conversation** | **Wispr Notetaker + Python MCP SDK** | Ambient bedside recording, diarization, and transcript retrieval (feasibility tested in Phase 0). |
| **AI Extraction Engine** | **Google Gemini API (`google-genai`)** | Multilingual extraction, JSON schema adherence, and ambiguity detection. |
| **Data Validation** | **Pydantic v2** | Schema validation, type enforcement, and boundary checks. |
| **Fallback Demo Engine** | **Python Regex & Rules** | Clearly labelled limited demo mode for running without API keys. |
| **Voice Corrections & TTS**| **Web SpeechSynthesis API** | Spoken confirmation summaries and clarification queries; conversational correction inputs. |
| **PDF Generation** | **ReportLab** | Generates printable, signed clinical nursing visit sheets. |
| **Containerization** | **Docker & Docker Compose** | One-command setup (`docker compose up --build`). |
| **Automated Testing** | **Pytest + HTTPX** | Comprehensive test coverage for APIs, database models, verification gates, and fallback parser. |
