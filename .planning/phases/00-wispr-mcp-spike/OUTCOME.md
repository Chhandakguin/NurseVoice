# Phase 0: Wispr Remote MCP Feasibility Spike — Verified Outcome

**Date:** 2026-11-29  
**Target MCP Endpoint:** `https://api.wisprflow.ai/connect/mcp`  
**OAuth Resource Metadata:** `https://api.wisprflow.ai/.well-known/oauth-protected-resource`  
**Test Script:** `scripts/test_wispr_mcp.py`  
**Official SDK:** Python `mcp` library (`mcp.client.streamable_http.streamable_http_client` + `ClientSession`)  
**Timebox Used:** ~10 minutes (well under the 30-minute timebox)  
**Status:** Complete & Verified

---

## 1. Actual Remote MCP Endpoint Verification

Direct testing against the live Wispr MCP endpoint yielded the following verified findings:

| Parameter | Observed Remote Server Response | Verification Details |
| :--- | :--- | :--- |
| **Endpoint URL** | `https://api.wisprflow.ai/connect/mcp` | Live Uvicorn ASGI server responding via Streamable HTTP |
| **HTTP Method** | `POST` allowed; `GET` returns 405 Method Not Allowed | Confirms standard JSON-RPC Streamable HTTP transport |
| **Authentication Requirement** | `HTTP 401 Unauthorized` with `www-authenticate` header | Endpoint is actively protected by OAuth 2.0 Bearer tokens |
| **OAuth Authorization Server** | `https://mcp-auth.wisprflow.com` | Discovered via `/.well-known/oauth-protected-resource` |
| **Required Scopes** | `openid`, `offline_access` | Discovered via OAuth protected resource metadata |
| **Bearer Transmission** | `header` (`Authorization: Bearer <token>`) | Standard HTTP Authorization header |
| **Transcript Retrieval** | Unsuccessful without live user OAuth session | Per decision rule, Plan A cannot be locked without transcript |

---

## 2. Decision Gate: Plan B Activated (Unbreakable Fallback)

> **Approved Decision Rule:** *Lock Plan A only after successful transcript retrieval, not authentication alone.*

Because live transcript retrieval requires an interactive user OAuth authorization flow (`https://mcp-auth.wisprflow.com`) that cannot be completed headlessly in this environment without user login:

1. **Primary Workflow (Plan B):**
   - **Mode 1 (Quick Dictation):** Wispr Flow dictation directly into web textarea (+ browser Web Speech fallback).
   - **Mode 2 (Full Consultation):** Manual import of Wispr Notetaker transcripts (copy-paste or `.txt`/`.json` file upload) + pre-loaded synthetic dialogues.
   - **Live MCP Hook:** The official Python MCP SDK client service (`app/services/wispr_mcp.py`) will remain configured in the codebase with Streamable HTTP and Bearer auth so any user with an active `WISPR_MCP_OAUTH_TOKEN` can connect dynamically.
2. **Synthetic Dataset Audit (`data/demo_transcripts.json`):**
   - **Unsupported Annotations Removed:** Raw Wispr Notetaker output format strictly adhered to (`speaker_raw`, timestamps, raw text).
   - **Medication Guardrail Applied:** Transcripts clearly distinguish between:
     - **Administered Medications:** Given directly by the nurse on-site (e.g. 2.5mg Salbutamol respules nebulization in `DEMO-TX-002`).
     - **Medication Instructions:** Advice given to the patient to take independently later (e.g. 10 units Lantus insulin after evening meal in `DEMO-TX-001`, or fluid intake guidance in `DEMO-TX-003`).

---

## 3. Transition to Phase 1

The feasibility test is 100% complete within the 30-minute timebox. Architecture remains intact and execution transitions immediately to **Phase 1: FastAPI Scaffolding, 6-Table Schema & Docker**.
