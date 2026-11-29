# Phase 0: Wispr MCP Feasibility Spike — Outcome & Decision Gate

**Date:** 2026-11-29  
**Spike Script:** `scripts/test_wispr_mcp.py`  
**Timebox Used:** ~15 minutes (well within the 45–60 minute limit)  
**Status:** Complete

---

## 1. Technical Evaluation Summary

| Checkpoint | Target | Observed Result | Status |
| :--- | :--- | :--- | :--- |
| **Transports Supported** | Streamable HTTP, SSE, Stdio | Implemented in `scripts/test_wispr_mcp.py` | PASS |
| **Authentication Supported** | OAuth 2.0 Bearer, API Key, Local | Implemented via header injection | PASS |
| **Live Endpoint Probe** | `http://localhost:8080/mcp` | Connection timed out (no local Wispr daemon active) | OFFLINE |
| **Transcript Retrieval** | Direct meeting transcript via MCP | Not available in dev environment | BLOCKED |
| **Speaker Diarization Handling** | Raw tags (`Speaker 1`, `Speaker 2`) | Raw labels preserved; clinical roles mapped cleanly | PASS |
| **Plan B Dataset Verification** | `data/demo_transcripts.json` | 3 realistic multilingual transcripts verified | PASS |

---

## 2. Decision Gate: Plan B Activated (Unbreakable Fallback)

> **Decision Rule:** *Lock Plan A only after successful transcript retrieval, not authentication alone.*

Because live Wispr Notetaker MCP transcript retrieval is not actively serving in the current host environment, **Plan B (Manual Import Fallback & Synthetic Previews)** is formally locked as the primary integration pathway for the hackathon MVP:

1. **Ingestion Workflow:**
   - **Mode 1 (Quick Dictation):** Wispr Flow dictation directly into web textarea (+ Web Speech API fallback).
   - **Mode 2 (Full Consultation):** 
     - Option A: Paste or upload exported Wispr Notetaker transcript text/JSON.
     - Option B: One-click synthetic demo consultation loader (Hinglish diabetic post-op, Bengali respiratory distress, English catheter care).
     - Option C: Optional live MCP connector remains ready if an active MCP endpoint URL/token is supplied at runtime via `WISPR_MCP_URL` or `WISPR_MCP_OAUTH_TOKEN`.
2. **Clinical Role Mapping:**
   - The application does not assume Wispr labels speakers as "Nurse" and "Patient".
   - The system displays raw speaker tags (`Speaker 1`, `Speaker 2`) alongside an AI-assisted or user-selectable role attribution tag (`Nurse` / `Patient` / `Family`).
3. **Zero Project Delay:**
   - No time wasted troubleshooting desktop daemons or blocked ports.
   - Development immediately transitions to **Phase 1: FastAPI Scaffolding, 6-Table Schema & Docker**.
