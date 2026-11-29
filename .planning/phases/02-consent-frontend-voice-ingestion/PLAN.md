# Phase 2 Plan: Consent Gate, Clinical UI System & Dual Voice Ingestion

**Milestone:** Phase 2  
**Target:** Polished, responsive clinical workspace with Part B design system, consent enforcement, Mode 1 dictation, Mode 2 consultation ingestion (Wispr MCP live + manual/file import + synthetic demo fallback), and zero-key runtime security.  
**Specification:** Adheres strictly to `docs/design/SKILL.md` (Part B visual tokens: Geist typography, Phosphor icons, navy/teal/neutral palette, exact spacing, nested radii, weighted motion, 390px mobile responsiveness, no banned filler words, meaningful states).  

---

## 1. Overview & Architectural Alignment

Phase 2 transforms the raw Phase 1 scaffolding into a production-grade clinical assistant while maintaining:
1. **Existing Backend Models & APIs:** Zero breaking schema changes. `Patient`, `Visit`, `Transcript`, `ClinicalRecord`, `CareTask`, `AuditLog` remain 100% compatible.
2. **Strict Consent Enforcement:** Mandatory affirmative patient consent check before initiating recording or importing bedside consultation audio.
3. **Dual Voice Workflows:**
   - **Mode 1: Quick Dictation:** Wispr Flow desktop dictation target textarea + in-browser Web Speech API speech-to-text fallback with Indian accent/language codes (`en-IN`, `hi-IN`, `bn-IN`) and functional mic controls.
   - **Mode 2: Full Consultation:** Dual-path ingestion:
     - **Path A (Live Wispr MCP):** Runtime OAuth token retrieval (`/api/wispr/meetings` and `/api/wispr/import`) using python `mcp` SDK without saving secrets in Git or Docker.
     - **Path B (Manual Import / Upload):** Paste text or upload `.txt` / `.json` transcript with automatic diarization parsing.
     - **Path C (Synthetic Fallback):** One-click import of verified synthetic bedside conversations from `data/demo_transcripts.json` for key-free offline demonstration.
4. **Clinical Interface Standards:**
   - Removal of internal developer jargon (no *"HACKATHON MVP"*, *"Plan A Locked"*, *"Phase 1 Complete"*, etc.).
   - Patient search & quick filtering.
   - Comprehensive state indicators: loading skeletons, functional recording wave/pulse, accessible empty states, inline error feedback, and success notifications.
   - 390px mobile responsiveness, keyboard accessibility, and `prefers-reduced-motion` compliance.

---

## 2. Design Tokens & Styling Architecture (`app/static/css/style.css`)

Following `docs/design/SKILL.md` Part B:
- **Typography:**
  - Font: `Geist` via `@fontsource/geist-sans` or Google Fonts (`family=Geist:wght@300;400;500;600;700`). Monospace: `Geist Mono` for clinical codes, units, and timestamps.
  - Scale: Strict Tailwind type scale (`text-xs`: 12/16, `text-sm`: 14/20, `text-base`: 16/24, `text-lg`: 18/28, `text-xl`: 20/28, `text-2xl`: 24/32, `text-3xl`: 30/36).
  - Styles: Reusable utility classes (`heading-1` through `heading-6`, `title-1` through `title-5`, `body-1` through `body-6`, `button-md`, `caption-1` through `caption-5`).
  - Text balance: `text-wrap: balance` on headings, `text-wrap: pretty` on running copy. No hyphens in copy, no orphaned words.
- **Color Palette (Navy, Teal, Neutral):**
  - Clinical Navy (Primary/Surface):
    - `--nv-navy-950`: `#0b1329` (Deep clinical base)
    - `--nv-navy-900`: `#0f172a` (Primary nav & dark cards)
    - `--nv-navy-800`: `#1e293b` (Elevated dark surfaces)
    - `--nv-navy-700`: `#334155` (Muted text / borders)
  - Medical Teal (Accent/Actions):
    - `--nv-teal-600`: `#0d9488` (Active hover)
    - `--nv-teal-500`: `#14b8a6` (Primary action button / accent)
    - `--nv-teal-400`: `#2dd4bf` (Highlights)
    - `--nv-teal-50`: `#f0fdfa` (Active card highlights / subtle badges)
  - Clinical Neutrals & Status:
    - Neutral light: `#f8fafc`, surface cards: `#ffffff`, borders: `#e2e8f0`
    - Amber Warning: `#f59e0b` (Unverified / Ambiguity)
    - Emerald Success: `#10b981` (Confirmed / Recorded)
    - Crimson Alert: `#ef4444` (Critical / Consent Required)
- **Spacing:** Exact B2 scale (`--spacing-25`: 2px, `--spacing-50`: 4px, `--spacing-75`: 8px, `--spacing-100`: 12px, `--spacing-200`: 16px, `--spacing-300`: 24px, `--spacing-400`: 32px, `--spacing-500`: 40px, `--spacing-600`: 48px). Main buttons: 8px vertical, 12px horizontal.
- **Corner Radii & Borders:** B3 nested radius formula (`inner = outer - gap`). Flat backgrounds (no gradient fills). Clean full perimeter borders (`1px solid var(--nv-border)`).
- **Icons:** Phosphor Icons (`@phosphor-icons/web` CDN) replacing generic icons.
- **Motion:** B7 base curve `cubic-bezier(0.22, 1, 0.36, 1)` with `300ms` / `500ms`. `prefers-reduced-motion` overrides.

---

## 3. Detailed Implementation Tasks

### Task 1: Design System & Asset Integration
- Update `app/templates/base.html`:
  - Link **Geist** font (`https://cdn.jsdelivr.net/npm/geist@1.3.0/dist/fonts/geist-sans/style.css` and `geist-mono/style.css`).
  - Link **Phosphor Icons** (`https://unpkg.com/@phosphor-icons/web@2.1.1/src/regular/style.css` and `fill/style.css`).
  - Add Skip-to-content accessibility link (`<a href="#main-content" class="skip-link">Skip to clinical content</a>`).
  - Clean navbar: Clinical Navy floating bar, brand title "NurseVoice", live status indicator ("Secure Clinical Session"), quick navigation links, and mobile drawer menu with B7 entrance motion.
  - Remove developer/hackathon terminology (`HACKATHON MVP`, `Zero-Key Demo Ready`, `Plan A Locked`).
- Overhaul `app/static/css/style.css`:
  - Complete custom properties token definition (colors, fonts, type scale, spacing, radii, shadows, easing curve).
  - Component styles: `.nv-card`, `.nv-btn-primary`, `.nv-btn-teal`, `.nv-badge`, `.consent-gate-card`, `.waveform-indicator`, `.skeleton-box`.
  - Responsive breakpoints down to 390px (iPhone/Android mobile viewport).

### Task 2: Runtime Wispr MCP Integration Service (`app/services/wispr_service.py`)
- Build a safe, isolated runtime service to communicate with the Wispr remote MCP server:
  - Supports loading OAuth tokens from local `.wispr_token.json` (if present) OR runtime environment variable `WISPR_MCP_OAUTH_TOKEN` OR request header.
  - Zero hardcoding of credentials; graceful degradation if not configured.
  - Exposes helper functions:
    - `get_wispr_connection_status() -> dict`: checks if live token is available and valid.
    - `list_wispr_meetings(limit=10) -> list[dict]`: invokes `search_meetings` tool on remote Wispr MCP server.
    - `fetch_wispr_meeting_transcript(meeting_id: str) -> dict`: invokes `get_meeting` tool and extracts formatted speaker segments and clean text.
- Build API endpoints in `app/routes/transcripts.py` or new `app/routes/wispr.py`:
  - `GET /api/wispr/status`: returns `{ "connected": bool, "mode": "oauth_live" | "demo_fallback" }`.
  - `GET /api/wispr/meetings`: lists recent consultations from Wispr Notetaker.
  - `POST /api/wispr/import`: imports a specific meeting into a visit record.
  - `GET /api/transcripts/demo`: returns cleaned synthetic consultation transcripts from `data/demo_transcripts.json`.

### Task 3: Redesign Clinical Dashboard (`app/templates/dashboard.html`)
- **Clinical Header:**
  - Patient care summary with search filter and quick action buttons.
  - Two prominent entry cards:
    - **Quick Dictation:** Post-visit nursing observations, rapid entry.
    - **Full Consultation:** Bedside nurse-patient dialogue, diarized recording.
- **Patient Directory Table & Mobile Cards:**
  - Real-time client-side search box (filter by patient name, UID, condition, or allergy).
  - Clear patient context cards showing age, gender, active conditions (badges), known allergies (highlighted alert badge), and last visit date.
  - Direct "Document Visit" action with dropdown/modal to choose Mode 1 or Mode 2.
- **Recent Visits Feed:**
  - Chronological visit cards showing patient, visit date, documentation mode, verification status, and link to view record.
  - Skeleton loading states and rich empty state if no visits are recorded yet.

### Task 4: Interactive Documentation Workspace (`app/templates/documentation.html`)
- **Step 1: Patient Selection & Context Banner:**
  - Searchable patient picker with autocomplete or instant dropdown.
  - When patient is selected: displays a sticky **Clinical Context Banner** (Patient Name, Age/Gender, Blood Group, Conditions, Allergies alert).
- **Step 2: Mandatory Patient Consent Gate (Mode 2):**
  - Mode 1: Dictation notice (observations recorded by nurse).
  - Mode 2 (Full Consultation): **Enforced Consent Gate**.
    - Visual clinical consent agreement card: *"Patient has been informed and affirmatively consented to voice recording of this clinical consultation for medical documentation purposes."*
    - Recording / Import controls are strictly locked (disabled) until the consent checkbox is explicitly checked.
    - Backend stores `consent_status: "consented"` on the visit record.
- **Step 3: Dual Voice Ingestion Workflows:**
  - **Mode 1 (Quick Dictation):**
    - High-visibility dictation textarea designed for Wispr Flow direct typing.
    - Built-in Web Speech API microphone toggle (`Start Dictation` / `Stop Dictation`).
    - Language selector: Indian English (`en-IN`), Hindi (`hi-IN`), Bengali (`bn-IN`).
    - Live audio visualizer / pulsing recording state (`waveform-indicator`).
    - Direct word count, duration timer, and "Save & Proceed to Extraction" action.
  - **Mode 2 (Full Consultation):**
    - Sub-tabs for ingestion:
      1. **Wispr Live Connect:** If connected, fetches recent Wispr Notetaker meetings with a "Import This Consultation" button.
      2. **Manual Transcript Import:** Paste raw transcript or upload `.txt` / `.json` file with live parsing preview.
      3. **Synthetic Clinical Scenarios:** Quick-load buttons for 3 verified synthetic dialogues (`SYN-PAT-101` Diabetic Foot Care, `SYN-PAT-102` Respiratory Distress, `SYN-PAT-103` Post-Op Hip Care).
    - Preserves speaker diarization (`Speaker 1: Nurse`, `Speaker 2: Patient`) and meeting timestamps.
- **Meaningful Interactive States:**
  - Recording state: glowing pulse indicator and live duration timer.
  - Loading state: skeleton preview during transcript parsing or meeting retrieval.
  - Error state: inline validation alert if transcript is empty or consent is unchecked.
  - Success state: smooth toast notification and automatic redirection to clinical review.

### Task 5: Patient Visit History Page Polish (`app/templates/patient_history.html`)
- Align typography, colors, and layout with Geist and Navy/Teal system.
- Patient header card with quick vitals trend overview.
- Timeline of recorded visits showing consent status, external meeting ID, and visit type.
- Empty state: *"No visits recorded yet. Start documentation with Quick Dictation or Full Consultation."*

### Task 6: Frontend Controller & Functional Voice Scripts (`app/static/js/app.js`)
- Modular vanilla JavaScript (no React/Vue dependency):
  - `NurseVoice.PatientSearch`: handles patient table and dropdown live filtering.
  - `NurseVoice.ConsentGate`: monitors consent checkbox and toggles action availability.
  - `NurseVoice.SpeechEngine`: Web Speech API wrapper with event handling (`onstart`, `onaudiostart`, `onresult`, `onerror`, `onend`), audio state updates, and error handling for microphone permission denial.
  - `NurseVoice.WisprSync`: async fetcher for `/api/wispr/meetings` and `/api/wispr/import`.
  - `NurseVoice.DemoLoader`: loads pre-configured synthetic conversations from `/api/transcripts/demo`.
  - Keyboard shortcuts: `Alt+D` (Quick Dictation), `Alt+C` (Consultation), `Esc` (Dismiss modals/alerts).

---

## 4. Verification & Testing Strategy

1. **Automated API & Route Tests (`tests/test_phase2_ui_routes.py`):**
   - Test dashboard HTML response (`GET /`).
   - Test documentation page (`GET /documentation`, `GET /documentation?patient_id=1&mode=quick`).
   - Test patient history page (`GET /patient/1/history`).
   - Test demo transcripts API (`GET /api/transcripts/demo`).
   - Test transcript import with consent validation.
2. **Mobile & Viewport Verification:**
   - Verify layout responsiveness at 390px, 768px, and 1280px widths without horizontal overflow.
   - Test mobile drawer navigation and touch targets ($\ge 44px$).
3. **Voice & Consent Flow Verification:**
   - Verify that Mode 2 disables transcript submission until consent is confirmed.
   - Verify Web Speech API fallback captures audio input and appends to textarea.
   - Verify synthetic demo scenarios load correctly into the transcript editor.
4. **Zero-Key & Docker Verification:**
   - Verify container startup with `docker compose up -d` with zero API keys.
   - Verify all screens render with Geist fonts, Phosphor icons, and zero console errors.

---

## 5. Deliverables for Phase 2
- `docs/design/SKILL.md` compliant design tokens in `app/static/css/style.css`.
- Updated responsive Jinja2 templates: `base.html`, `dashboard.html`, `documentation.html`, `patient_history.html`.
- Functional vanilla JS clinical controller in `app/static/js/app.js`.
- Runtime Wispr service in `app/services/wispr_service.py` and routes in `app/routes/wispr.py`.
- Consent-enforced visit creation and transcript import.
- Automated pytest test suite covering all Phase 2 endpoints and template rendering.
