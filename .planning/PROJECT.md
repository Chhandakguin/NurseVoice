# NurseVoice: Voice-First Nursing Documentation Assistant

> **Tagline:** Empowering home healthcare nurses across India to capture accurate, structured clinical documentation through voice in Hindi, Bengali, English, and code-mixed speech.

---

## 1. Executive Summary

Home healthcare nurses across India face severe administrative overhead during and after patient visits. Documenting vital signs, administered medications, symptoms, and nursing procedures currently demands navigating cumbersome digital forms or scribbling rough notes that must be re-entered later.

**NurseVoice** is an AI-powered, multilingual, voice-first web application engineered specifically for the home healthcare environment. Nurses speak naturally—using English, Hindi, Bengali, or colloquial mixed speech (e.g., Hinglish)—and the system extracts clinical observations into structured medical records, validates critical thresholds, prompts for missing essential data, and generates visit records and shift handover reports.

---

## 2. Problem Statement

1. **High Administrative Burden & Cognitive Load:** Nurses spend 30–40% of their visit time typing or writing, taking focus away from hands-on patient care.
2. **Delayed & Error-Prone Documentation:** Recalling details hours after a visit leads to omissions, inaccurate vital signs, and inconsistent records.
3. **Linguistic Diversity:** Healthcare professionals in India routinely speak and think in regional languages (Hindi, Bengali, Marathi, etc.) or mix languages dynamically when describing symptoms and patient state. Traditional EHR/EMR forms require rigid, English-only text entry.
4. **Lack of In-the-Field Validation:** Overlooking a missing oxygen saturation reading or abnormal blood pressure before leaving a patient's home risks patient safety.
5. **Connectivity & Resource Constraints:** Home healthcare visits often occur in areas with intermittent connectivity, making complex enterprise systems impractical.

---

## 3. The NurseVoice Solution

- **Natural Voice Capture:** Multilingual dictation with hands-free operation via Wispr Flow and in-browser Web Speech API fallback.
- **Intelligent Information Extraction:** Powered by Google's Gemini API with Pydantic validation to extract vitals, symptoms, nursing interventions, medication administration, and pending tasks.
- **Safety & Verification Loop:** Identifies abnormal or critical clinical values (e.g., Systolic BP > 180 or < 90, SpO2 < 92%) and prompts for explicit confirmation before saving.
- **Targeted Follow-Up Inquiries:** Automatically identifies missing vital parameters or ambiguous descriptions and speaks out short follow-up prompts using browser speech synthesis.
- **Robust Offline/No-API Fallback:** Built-in Python regular expression and rule-based extraction engine to ensure full demo functionality even without an active Gemini API key or internet outage.
- **Comprehensive Patient History & Handovers:** Searchable patient visit timelines, handover summary cards, and downloadable PDF visit sheets via ReportLab.
- **One-Command Setup:** Fully containerized with Docker Compose (`docker compose up`) for instant local or cloud deployment.

---

## 4. User Personas

| Persona | Role | Primary Need |
|---------|------|--------------|
| **Nurse Priya (Home Care)** | Independent or agency nurse visiting 6–8 elderly patients daily | Fast, hands-free visit documentation in spoken Hindi/English without typing |
| **Nurse Ananya (Post-Op Care)** | Specialized post-surgical home recovery nurse | Strict verification of vitals, surgical wound condition, drainage, and medication checks |
| **Agency Supervisor / Care Coordinator** | Reviews patient continuity across nursing shifts | Instant structured handover summaries and downloadable PDF reports |

---

## 5. Technology Stack

| Layer | Technology | Purpose |
|-------|------------|---------|
| **Frontend** | HTML5, CSS3, JavaScript (ES6+), Bootstrap 5 | Clean, mobile-first responsive clinical interface |
| **Backend** | Python 3.11+, Flask | RESTful APIs, session management, business workflows |
| **Database** | SQLite + Flask-SQLAlchemy | Relational storage for patients, visits, vitals, and handovers |
| **Voice Dictation (Primary)** | Wispr Flow | High-accuracy multilingual voice dictation |
| **Voice Dictation (Secondary)** | Web Speech API + Audio Recorder | Zero-install in-browser speech recognition and audio upload |
| **AI Extraction Engine** | Google Gemini API (gemini-2.5-flash / gemini-1.5-flash) | Entity extraction, multilingual understanding, missing field detection |
| **Validation Layer** | Pydantic v2 | Strict JSON schema enforcement and medical range sanity checks |
| **Rule-Based Fallback** | Python Regex Engine | Deterministic parser for vitals and basic clinical tags without external API |
| **Voice Output / TTS** | Web SpeechSynthesis API | Spoken follow-up queries and critical value read-backs |
| **Document Generation** | ReportLab | Formatted PDF nursing documentation for export and printing |
| **Testing** | Pytest | Automated unit, route, and extraction validation tests |
| **DevOps / Deployment** | Docker, Docker Compose, Render | One-command deployment and environment reproducibility |

---

## 6. Scope Boundaries & Clinical Guardrails

> [!IMPORTANT]
> **No Clinical Diagnosis or Prescription:** NurseVoice is strictly a clinical **documentation assistant**. It does not diagnose illnesses, prescribe medications, or alter medical treatment plans.
> 
> **Explicit Critical Value Confirmation:** When critical vitals are detected (e.g., dangerously high/low blood pressure, hypoxia, extreme fever, severe hypoglycemia), the UI visually flags them in red/amber and requires the user to tap "Confirm & Acknowledge" before commit.
