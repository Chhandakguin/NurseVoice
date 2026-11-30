# NurseVoice (India Runs On Voice)

[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg?style=flat&logo=fastapi)](https://fastapi.tiangolo.com)
[![Python 3.11](https://img.shields.io/badge/Python-3.11+-3776AB.svg?style=flat&logo=python&logoColor=white)](https://python.org)
[![Docker](https://img.shields.io/badge/Docker-Ready-2496ED.svg?style=flat&logo=docker&logoColor=white)](https://docker.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

> **Voice-first clinical documentation assistant for Indian home healthcare.**  
> NurseVoice captures bedside Hindi and English dialogues, enforces strict patient consent, conservatively extracts clinical vitals and medication instructions, mandates universal human verification, and isolates patient records through cryptographically secured portals.

---

## Key Capabilities

- **Institutional Design & Accessibility:** Designed with Mayo Clinic institutional design principles, WCAG 2.1 AA accessibility, keyboard navigation, and auditable cookie/data governance.
- **Dual Voice Documentation Modes:**
  - *Mode 1 (Quick Dictation):* Post-visit spoken observations using Web Speech API or Wispr Flow dictation.
  - *Mode 2 (Bedside Consultation):* Consented dialogue ingestion via live Wispr Notetaker MCP or validated synthetic scenarios with verbatim speaker diarization.
- **Conservative Clinical Extraction:**
  - Clause-local context analysis preventing vital bleeding (e.g., pulse never becomes temperature).
  - Explicit units required; ambiguous readings are flagged rather than silently inferred.
  - Zero hallucination of medication route, dosage, frequency, or speculative diagnoses.
  - Structured cloud extraction via Google Gemini 2.5 Flash with automatic key-free deterministic regex fallback.
- **Universal Human Verification & Auditability:**
  - Item-level nurse verification required before finalization.
  - Conversational voice corrections with two-phase preview and cryptographic revision binding.
  - Immutable finalized records with append-only clinical audit logs.
- **Role-Based Isolation & Patient Portal:**
  - Clinical staff access restricted to assigned patient rosters.
  - Patient portal restricted to nurse-verified, finalized clinical records. Internal transcripts, drafts, unverified care tasks, and audit logs are strictly withheld.
  - Salted Argon2id credential hashing, digest-indexed server sessions, and SameSite/CSRF protection.

---

## Quickstart (One-Command Docker Setup)

NurseVoice boots cleanly out of the box with zero external configuration or API keys required.

```bash
docker compose up --build
```

The application is served at `http://127.0.0.1:8000`.

- Check health readiness: `http://127.0.0.1:8000/health`
- Access landing page: `http://127.0.0.1:8000`
- Access login: `http://127.0.0.1:8000/login`

---

## Demonstration Credentials (`DEMO_MODE=true`)

When `DEMO_MODE=true` (enabled by default in Docker Compose), pre-provisioned demo accounts with synthetic clinical data are ready to use:

- **Common Demo Password:** `NurseVoice-demo-only!`
- **Staff Accounts (Visiting Nurses):**
  - `nurse.one` (Assigned Patient: Ramesh Sharma `SYN-PAT-101`)
  - `nurse.two` (Assigned Patient: Maya Banerjee `SYN-PAT-102`)
- **Patient Accounts (Patient Portal):**
  - `patient.one` (Linked to `SYN-PAT-101`)
  - `patient.two` (Linked to `SYN-PAT-102`)

*Note: In production deployments (`DEMO_MODE=false`), demo accounts and quick demo-fill buttons are completely absent.*

---

## Configuration & Environment Variables

Create a `.env` file from `.env.example`:

```bash
cp .env.example .env
```

| Variable | Default | Purpose |
|---|---|---|
| `ENV` | `development` | Deployment environment (`development` / `demo` / `production`). |
| `PORT` | `8000` | Application HTTP port. |
| `DEMO_MODE` | `false` | Enable demo account provisioning and synthetic scenario access. |
| `COOKIE_SECURE` | `true` | Secure cookie flag (set `false` for local HTTP development). |
| `SESSION_HOURS` | `8` | Session lifetime in hours (1–168). |
| `DATABASE_URL` | `sqlite:///./instance/nursevoice.db` | SQLite database URI. |
| `GEMINI_API_KEY` | *(empty)* | Optional. Google Gemini API key for cloud extraction. If omitted, the system seamlessly falls back to the local regex engine. |
| `WISPR_MCP_URL` | `https://api.wisprflow.ai/connect/mcp` | Wispr Flow Remote MCP endpoint. |
| `WISPR_MCP_OAUTH_TOKEN` | *(empty)* | Optional. Wispr Flow OAuth Bearer token or loaded from `.wispr_token.json`. |
| `WISPR_MEETING_PATIENTS` | `{}` | JSON map of approved meeting ID to patient UID for live Notetaker MCP. |
| `TRUSTED_ORIGINS` | `[]` | JSON list of exact reverse-proxy origins (e.g. `["https://nursevoice.example.com"]`). |

---

## Wispr Flow Notetaker MCP Setup (Optional)

NurseVoice supports live bedside consultation ingestion from Wispr Flow via Model Context Protocol (MCP).

### Option A: Key-Free Environment Variable
Pass an existing valid OAuth token directly:
```bash
WISPR_MCP_OAUTH_TOKEN=your_token docker compose up
```

### Option B: Interactive Local OAuth & Writable Volume Override
1. Run interactive OAuth authorization on your host:
   ```bash
   python scripts/wispr_oauth_login.py
   ```
2. Authorize NurseVoice in your browser. Tokens are saved securely to `.wispr_token.json` and `.wispr_client.json`.
3. To enable automatic refresh persistence inside Docker, place your credential files into a `credentials/` folder and enable the override:
   ```bash
   mkdir -p credentials
   cp .wispr_token.json .wispr_client.json credentials/
   cp docker-compose.override.yml.example docker-compose.override.yml
   docker compose up -d
   ```
   *Note: On a fresh clone without credentials, running `docker compose up --build` works out of the box in key-free demo mode.*

---

## Synthetic Data & Clinical Safety Notice

> **Important:** All demo scenarios, transcripts, and patient profiles contained in `data/` and pre-seeded databases are 100% synthetic, de-identified clinical representations designed exclusively for workflow testing and demonstration. NurseVoice is an assistive documentation tool and does not provide automated diagnoses, clinical prescriptions, or triage recommendations. Universal nurse review is mandatory for all clinical records.

---

## License

This project is licensed under the [MIT License](LICENSE).
Vendored third-party frontend libraries (`p5.js`, `vanta.js`, `gsap`, `lenis`) are documented in [LICENSES.md](app/static/vendor/LICENSES.md).
