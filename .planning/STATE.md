# NurseVoice: Project State & Memory

**Project:** NurseVoice (Voice-First Nursing Documentation Assistant)  
**Workspace:** `India Runs On Voice`  
**Current Milestone:** Phase 1 — FastAPI Scaffolding, 6-Table Schema & Docker  
**Current Phase:** Phase 1 (Ready)  
**Status:** Phase 0 (Remote Wispr MCP Feasibility Spike) Verified; Plan B Activated; Ready for Phase 1  
**Last Updated:** 2026-11-29T20:42:58+05:30  

---

## Progress Overview

| Phase | Description | Status |
|-------|-------------|--------|
| **Phase 0** | Pre-Phase 1 Wispr MCP Feasibility Spike (30 min) | ✅ Verified ([OUTCOME.md](file:///c:/Users/CHHANDAK/Downloads/India%20Runs%20On%20Voice/.planning/phases/00-wispr-mcp-spike/OUTCOME.md)) |
| **Phase 1** | FastAPI Scaffolding, 6-Table Schema & Docker | ⏳ Pending (`/gsd-plan-phase 1`) |
| **Phase 2** | Consent Gate, Frontend & Dual Voice Ingestion | ⏳ Pending |
| **Phase 3** | Multilingual Extraction & Ambiguity Flagging | ⏳ Pending |
| **Phase 4** | Universal Verification & Conversational Voice Corrections | ⏳ Pending |
| **Phase 5** | Safe SBAR Handovers & ReportLab PDF Export | ⏳ Pending |
| **Phase 6** | E2E Automated Tests, Polish & Hackathon Deliverables | ⏳ Pending |

---

## Phase 0 Remote Probe Findings & Decisions

- **Remote MCP Endpoint:** `https://api.wisprflow.ai/connect/mcp` (Streamable HTTP, Uvicorn server).
- **OAuth Server:** `https://mcp-auth.wisprflow.com` (Scopes: `openid`, `offline_access`; Bearer in Header).
- **Decision:** Plan B locked as primary ingestion path (live transcript retrieval requires user interactive OAuth session).
- **Consultation Ingestion Strategy:**
  - Mode 1: Wispr Flow dictation into textarea (+ browser Web Speech fallback).
  - Mode 2: Manual import of Wispr Notetaker transcripts (copy-paste / text file upload) + verified synthetic dialogues.
  - Live MCP client service in `app/services/wispr_mcp.py` remains available for dynamic bearer tokens via `WISPR_MCP_OAUTH_TOKEN`.
- **Synthetic Dataset Cleaned:**
  - Unsupported annotations stripped from `data/demo_transcripts.json`.
  - Raw speaker labels (`Speaker 1`, `Speaker 2`) preserved.
  - Dialogues strictly distinguish between **administered medications** (given by nurse during visit) and **medication instructions** (advice given to patient to take independently later).

---

## Next Step

Run `/gsd-plan-phase 1` to plan and execute Phase 1: FastAPI Scaffolding, 6-Table Schema & Docker.
