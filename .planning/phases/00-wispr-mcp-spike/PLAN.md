# Phase 0: Wispr MCP Feasibility Spike — Plan

**Phase:** Phase 0 (Pre-Phase 1 Spike)  
**Objective:** Timebox a 45–60 minute feasibility test of the Wispr Notetaker Model Context Protocol (MCP) authentication and transcript retrieval using the Python `mcp` SDK before starting Phase 1.  
**Decision Gate:** Determine whether Plan A (Direct MCP Client) or Plan B (Manual Import Fallback) becomes the primary ingestion pathway.  
**Timebox Limit:** 45–60 minutes. Do not let MCP authentication block the overall project timeline.

---

## Task Breakdown

### Task 0.1: MCP Environment & Dependency Assessment
- **Goal:** Verify Python environment, install `mcp` package (or inspect availability), and examine Wispr Notetaker local/remote MCP configuration.
- **Details:**
  - Check for Python 3.11+ runtime.
  - Test installation of official Python `mcp` library (`pip install mcp`).
  - Document expected Wispr MCP transport: stdio command (e.g. `npx ...` or `wispr-mcp`) vs SSE (Server-Sent Events HTTP endpoint e.g., `http://localhost:port/sse`).

### Task 0.2: Author Wispr MCP Probe Script (`scripts/test_wispr_mcp.py`)
- **Goal:** Build a robust, non-blocking asynchronous script to probe and test MCP communication with Wispr Notetaker.
- **Key Capabilities:**
  1. Support both stdio and SSE MCP transports via command-line flags or environment variables (`WISPR_MCP_TRANSPORT`, `WISPR_MCP_COMMAND`, `WISPR_MCP_URL`).
  2. Implement handshake (`session.initialize()`) with 10-second timeout.
  3. Query available tools and resources via MCP (`session.list_tools()`, `session.list_resources()`).
  4. Search or fetch recent consultation/meeting transcripts.
  5. Validate returned transcript schema:
     - `external_meeting_id`
     - `speaker_segments` (speaker tag e.g., "Nurse", "Patient", text, start/end timestamps)
     - `raw_text`
  6. Graceful error handling: print descriptive diagnostics on connection error, authorization failure, or timeout.

### Task 0.3: Execute Feasibility Test & Evaluate Transcripts
- **Goal:** Run `python scripts/test_wispr_mcp.py` against active Wispr client or test endpoint.
- **Test Matrix:**
  | Test Case | Expected Outcome | Decision Impact |
  | :--- | :--- | :--- |
  | Handshake & Tools Discovery | Successfully returns available Wispr tools/resources | Transport verified |
  | Authentication | API key / token accepted without 401/403 | Auth verified |
  | Fetch Transcript by ID / List | Returns structured meeting transcript with speaker tags | Plan A validated |
  | Connection Timeout / No Server | Script handles failure cleanly and outputs structured diagnostic | Triggers Plan B |

### Task 0.4: Decision Gate & Protocol Specification
- **Decision Criteria:**
  - **Outcome A (Plan A — MCP Direct):** Wispr MCP server responds with meeting transcript within 45–60 min.
    - *Action:* Document configuration in `.env.example`, lock `app/services/wispr_mcp.py` specification for Phase 2.
  - **Outcome B (Plan B — Manual Import / Synthetic Demo):** Auth blocks, Wispr desktop client is unavailable in test environment, or latency > threshold.
    - *Action:* Formally activate Plan B as primary hackathon workflow. Document standardized JSON/Text import schema in `data/demo_transcripts.json`. Transition immediately to Phase 1.

### Task 0.5: Author Synthetic Bedside Dialogue Dataset (`data/demo_transcripts.json`)
- **Goal:** Ensure the application has rich, realistic multilingual bedside consultation transcripts regardless of MCP live status.
- **Scenarios to Model:**
  1. **Hindi/English Diabetic Post-Op Check:** Nurse Anita visiting elderly patient Ramesh Sharma in Delhi (BP, pulse, blood sugar, dressing change, foot ulcer check).
  2. **Bengali/English Hypertensive & Respiratory Check:** Nurse Joy visiting patient Maya Banerjee in Kolkata (SpO2, BP, nebulization check, breathing difficulty symptoms).
  3. **Short English Quick Dictation:** Rapid vitals and medication administration summary.

---

## Verification & Feasibility Checklist

- [ ] `scripts/test_wispr_mcp.py` created and runnable with `--help` and test parameters.
- [ ] Handshake and transport test executed with detailed terminal diagnostics.
- [ ] Decision Gate logged in `.planning/phases/00-wispr-mcp-spike/OUTCOME.md`.
- [ ] `data/demo_transcripts.json` created with speaker-labeled, timestamped multilingual dialogues matching the Wispr Notetaker schema.
- [ ] No blockers remaining for Phase 1 (FastAPI Scaffolding).

---

## Execution Command

```bash
/gsd-execute-phase 0
```
