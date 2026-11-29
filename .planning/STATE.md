# NurseVoice: Project State & Memory

**Project:** NurseVoice (Voice-First Nursing Documentation Assistant)  
**Workspace:** `India Runs On Voice`  
**Current Milestone:** Initial Project Scaffolding & Technical Blueprint Finalization  
**Current Phase:** Ready for Phase 1  
**Status:** Planning & Technical Blueprint Updated (FastAPI + Wispr-First Architecture)  
**Last Updated:** 2026-11-29T19:57:40+05:30  

---

## Progress Overview

| Phase | Description | Status |
|-------|-------------|--------|
| **Phase 1** | FastAPI Foundation, 6-Table Schema & Docker | ⏳ Pending (`/gsd-plan-phase 1`) |
| **Phase 2** | Bootstrap 5 Frontend & Dual Voice Ingestion Workflows | ⏳ Pending |
| **Phase 3** | Multilingual Extraction Engine (Gemini + Regex) | ⏳ Pending |
| **Phase 4** | Clinical Safety Verification, Missing Data & TTS | ⏳ Pending |
| **Phase 5** | Patient History, SBAR Handovers & ReportLab PDF Export | ⏳ Pending |
| **Phase 6** | Wispr MCP Integration, Feasibility Tests & Polish | ⏳ Pending |

---

## Key Architecture Decisions (Locked)

1. **Backend Framework (FastAPI):** Chosen over Flask for native Pydantic v2 support, high-performance async capabilities, automatic OpenAPI documentation at `/docs`, and seamless integration with external AI and MCP services.
2. **Database (SQLite + SQLAlchemy 2.0):** Zero-overhead relational storage with Write-Ahead Logging (WAL) and foreign keys enabled. Persistent volume mapping in Docker ensures data permanence. Fully capable of ~90,000+ visit records/year.
3. **Voice Strategy (Wispr-First with Two Modes):**
   - **Mode 1 (Quick Dictation):** Wispr Flow dictation into textarea for post-visit nursing observations.
   - **Mode 2 (Full Consultation):** Wispr Notetaker for bedside recording + Python MCP SDK transcript ingestion.
4. **Zero-Lockout Fallback (Plan B):**
   - In-browser Web Speech API (`hi-IN`, `bn-IN`, `en-IN`) for dictation.
   - Direct copy-paste or text file upload for consultation transcripts.
   - Deterministic Python regex/heuristic extraction engine enabling 100% functionality without Gemini API keys.
5. **Traceable Clinical Evidence:** All extracted clinical observations link back to source text excerpts, speaker labels (Nurse vs Patient), and timestamps.
6. **Clinical Safety Safeguard:** Mandatory human confirmation gate before saving out-of-range vitals; Web SpeechSynthesis provides spoken readbacks.
7. **One-Command Container:** Docker Compose configured for instant zero-key boot (`docker compose up --build`).

---

## Next Step

Run `/gsd-plan-phase 1` to begin Phase 1: FastAPI Foundation, 6-Table Schema & Docker Scaffolding.
