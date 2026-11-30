# Phase 6 Plan: Premium UI/UX Transformation Inspired by Mayo Clinic

**Work Package:** Premium Institutional Healthcare UI/UX Redesign  
**Status:** In Progress / Active  
**Design Reference:** Mayo Clinic (`https://www.mayoclinic.org/`) institutional design language  
**Strict 3-Color Palette:** Sage Green (`#9CAF88`), Concrete Grey (`#A7A7A7`), Burnt Amber (`#CC5500`), plus functional `#FFFFFF` and `#1A1A1A`  
**Typography:** `Source Serif 4` (Headlines & Institutional Titles), `Source Sans 3` (Body & UI), `Geist Mono` (Vitals & Clinical Data)

---

## 1. Targeted Scope & Objectives

Transform NurseVoice into a visually distinctive, world-class healthcare platform reflecting the institutional gravitas, calm clarity, and editorial elegance of Mayo Clinic.

### A. Non-Negotiable Color Rules
- **Sage Green (`#9CAF88`):** Primary brand identity, primary backgrounds, verified/confirmed states, footer background, hero accents, and clinical success indicators.
- **Concrete Grey (`#A7A7A7`):** Neutral backgrounds, secondary card containers, borders/dividers, supporting surfaces, and inactive states.
- **Burnt Amber (`#CC5500`):** Primary accent, high-priority CTA buttons, active recording pulse indicators, alerts, pending tasks, and urgent attention markers.
- **Functional Neutrals:** Pure White (`#FFFFFF`) for readable card surfaces and text contrast; Off-Black (`#1A1A1A`) for high-contrast typography.
- **Strictly Prohibited:** Navy blue, teal, deep forest green, burgundy, cream, purple, or any additional color hues.

### B. Typography Hierarchy
- **Editorial Headlines & Institutional Titles:** `Source Serif 4` (weights 400, 600, 700). Evokes trusted clinical authority and institutional credibility.
- **Interface & Clinical Body Copy:** `Source Sans 3` (weights 400, 500, 600, 700). Clean, legible, human-centered sans-serif for clinical readability.
- **Vitals, Revision Numbers & Telemetry:** `Geist Mono` / `Courier Prime` (weights 400, 500, 600). Precise, tabular numerical representation.

### C. Structural Layout Redesign
1. **Global Top-Anchored Institutional Header:**
   - Eliminate the floating glassmorphic pill navbar that overlapped page content.
   - 100% width, anchored to the top of the viewport with a solid white background, 1px concrete border, Mayo-style institutional logo mark, and clear clinical navigation.
   - Dedicated mobile navigation drawer with responsive toggle.
2. **Mayo-Inspired Institutional Footer:**
   - 4-column structured grid:
     1. *NurseVoice*: Voice-first clinical documentation for Indian home healthcare.
     2. *Clinical Services*: Quick Dictation, Bedside Consultation, Patient Records, SBAR Handovers.
     3. *Resources*: About NurseVoice, Clinical Workflow Documentation, Help & Support.
     4. *Contact*: Verified project contact: GitHub open-source repository link, India Home Healthcare project contact.
   - Absolutely zero hackathon, prototype, or experimental terminology.
3. **Core Workspaces:**
   - **Dashboard:** Hero headline *"Less paperwork. More patient care."*, subtext *"Voice-first clinical documentation for Indian home healthcare."*, quick action cards, structured patient directory.
   - **Documentation & Recording:** Real-time audio waveform visualizer, Burnt Amber recording pulse, duration counter, clear recording vs stopped states.
   - **Verification Workspace:** 6-vital physiological matrix, high-contrast alert borders, two-phase correction preview, revision audit trail.
   - **Patient History:** Renamed *"Nursing Follow-up Tasks"*, longitudinal vitals summary, interactive SBAR handover modal.

---

## 2. Implementation Steps

1. **GSD & Design System Documentation:**
   - Update `STATE.md`, `.planning/STATE.md`, and `.planning/ROADMAP.md`.
   - Update `docs/design/SKILL.md` to establish the Mayo Clinic design system and strict 3-color palette as the active standard.
2. **CSS Design Tokens & Core Styling (`app/static/css/style.css`):**
   - Replace color variables with Sage, Concrete, Amber, and functional neutrals.
   - Implement typography rules for Source Serif 4 and Source Sans 3.
   - Build institutional header, footer, card grids, vital matrix, waveforms, and button hierarchy.
   - Include `prefers-reduced-motion` overrides.
3. **Template Overhauls:**
   - `app/templates/base.html`: Top header and 4-column institutional footer.
   - `app/templates/dashboard.html`: Hero banner, action cards, patient directory.
   - `app/templates/documentation.html`: Recording waveforms, consent gate, audio controls.
   - `app/templates/verification.html`: Clinical vitals matrix, corrections, immutability banners.
   - `app/templates/patient_history.html`: Follow-up task naming, SBAR modal styling.
   - `app/templates/extraction_preview.html`: Review styling.
4. **Automated Verification:**
   - Run backend test suite (`pytest tests/ -q`) to guarantee zero regression on clinical logic.
   - Run Playwright browser verification script across 1440px desktop and 390px mobile viewports.
   - Capture comprehensive high-resolution screenshots into `docs/screenshots/`.
5. **Local Git Commit:**
   - Commit changes to `main` with a clear semantic message.
