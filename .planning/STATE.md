# NurseVoice: Project State & Memory

**Project:** NurseVoice (Voice-First Nursing Documentation Assistant)  
**Workspace:** `India Runs On Voice`  
**Current Milestone:** Initial Project Scaffolding & Planning  
**Current Phase:** Ready for Phase 1  
**Status:** Planning Complete (PROJECT.md, REQUIREMENTS.md, ROADMAP.md, config.json created)  
**Last Updated:** 2026-11-29T19:17:30+05:30  

---

## Progress Overview

| Phase | Description | Status |
|-------|-------------|--------|
| **Phase 1** | Project Scaffolding, Models & Database | ⏳ Pending (`/gsd-plan-phase 1`) |
| **Phase 2** | Voice Capture & Clinical UI Frontend | ⏳ Pending |
| **Phase 3** | Multilingual AI Extraction Engine & Offline Fallback | ⏳ Pending |
| **Phase 4** | Clinical Safety Verification, Missing Data & TTS Alerts | ⏳ Pending |
| **Phase 5** | Visit History, SBAR Handover Summaries & PDF Export | ⏳ Pending |
| **Phase 6** | Automated Testing, Polish & Containerized Deployment | ⏳ Pending |

---

## Key Decisions Made

1. **Dual Speech Layer:** Wispr Flow for primary rich dictation + Web Speech API for zero-dependency native browser voice dictation in English (`en-IN`), Hindi (`hi-IN`), and Bengali (`bn-IN`).
2. **Zero-API-Key Guarantee:** Built-in Python regex fallback ensures the application runs and extracts vitals, medications, and observations even if no Gemini API key is configured.
3. **Clinical Safety Safeguard:** Hard requirement that critical or out-of-range vitals cannot be silently saved—they must be confirmed via a confirmation gate and can be read back with Web SpeechSynthesis.
4. **Data Persistence & Portability:** SQLite with Flask-SQLAlchemy for effortless local and container deployment without needing external database provisioning.
5. **One-Command Container:** Docker Compose configured to run with `docker compose up --build`.

---

## Next Steps

Execute `/gsd-plan-phase 1` to begin Phase 1: Core Foundation & Domain Modeling.
