# Phase 6 Plan: Premium UI/UX Transformation & Final Interface Cleanup

**Work Package:** Institutional Healthcare UI/UX Redesign & Website Transparency Remediation  
**Status:** In Progress / Active  
**Design Reference:** Mayo Clinic (`https://www.mayoclinic.org/`) institutional design language  
**Strict 60–30–10 Colour System:** 
- **60% Sage Green (`#9CAF88`):** Dominant brand surface, rich hero container, full-width footer background, verified states, table headers.
- **30% Concrete Grey (`#A7A7A7`):** Structural neutrality, 1px card borders, table dividers, inactive states, secondary buttons.
- **10% Burnt Amber (`#CC5500`):** Controlled accent, primary CTA action buttons, recording pulse, physiological warning alerts.
- **Functional Neutrals:** Pure White (`#FFFFFF`) card surfaces and text contrast; Off-Black (`#1A1A1A`) high-contrast text.
**Typography:** `Source Serif 4` (Headlines & Institutional Titles), `Source Sans 3` (Body & UI), `Geist Mono` (Vitals & Clinical Data)

---

## 1. Targeted Scope & Objectives

Execute a bounded remediation within Phase 6 to refine the visual hierarchy, clean up promotional clutter, ensure absolute transparency, and make every navigational link fully functional.

### A. Strict Brand Colour Theory (60–30–10 Rule)
- Ensure Sage Green (`#9CAF88`) is visually dominant across hero and footer surfaces rather than an overly white canvas with dominant orange.
- Purge unintended Bootstrap primary/secondary/success/danger default neon accents in favor of calibrated Sage, Concrete, and Amber tokens.
- Maintain accessible contrast (>4.5:1) and explicit clinical status labels.

### B. Global Header Cleanup
- **Remove:** Utility bar (`NurseVoice Clinical Documentation System`, `Indian Home Healthcare Operations`, `Verified Clinical Safeguards`, `IST UTC+05:30`), `Clinical Documentation` logo subtitle, and `Clinical Active` badge.
- **Retain Only:** 
  1. NurseVoice brand icon and wordmark
  2. `Dashboard` link
  3. `Document Visit` link
  4. `New Visit` action button

### C. Dashboard Hero Cleanup
- **Remove:** `Clinical Home Care` badge, `Bedside Documentation Assistant` label, redundant `Quick Dictation` and `Bedside Consultation` buttons inside the hero banner (preserving the dedicated interactive cards below), `Patient Consent Protected` label, and the entire `System Status` card (`Operational` badge, `Conservative Rules Active`, `6-Vital Safeguards Enabled`, `SBAR Handover Generator Ready`).
- **Retain Only:** Clean, compact, elegant Sage Green hero featuring the headline:
  `Less paperwork. More patient care.`

### D. Functional Sage Green Footer
- **Background:** Rich Sage Green (`#9CAF88`) with high-contrast off-black / white institutional text.
- **Columns & Verified Destinations:**
  1. *Explore NurseVoice*: Home (`/`), Clinical Dashboard (`/`), Quick Dictation (`/documentation?mode=quick_dictation`), Bedside Consultation (`/documentation?mode=full_consultation`), Patient Records (`/#patientDirectoryTable`).
  2. *Resources*: About NurseVoice (`/about`), How It Works (`/about#how-it-works`), User Guide (`/user-guide`), Frequently Asked Questions (`/faq`), Clinical Safety (`/clinical-safety`).
  3. *Legal & Privacy*: Privacy Policy (`/privacy`), Terms & Conditions (`/terms`), Cookie Policy (`/cookies`), Accessibility Statement (`/accessibility`).
  4. *Support*: Contact & Support (`/support`), Data & Privacy Requests (`/privacy#privacy-requests`), Cookie Preferences (triggers interactive modal dialog).
- **Copyright:** `© 2026 NurseVoice. All rights reserved.`
- **Verified Contact:** Genuine developer channel `chhandak45@gmail.com` with Gmail icon, blank input box, and send message icon. Zero fabricated corporate addresses, phone numbers, or false guarantees.

### E. Genuine Informational & Policy Pages
- Implement dedicated routes and templates in `app/routes/pages.py` and `app/templates/info/`:
  - `/about`: Project background, dual voice modes, offline synthetic demonstration, architecture.
  - `/user-guide`: Step-by-step documentation workflow for visiting nurses.
  - `/faq`: Common clinical and technical questions.
  - `/clinical-safety`: Honest explanation of AI-assisted extraction, evidence-linked review, mandatory nurse verification, revision tracking, immutable finalization, and SBAR limitations.
  - `/privacy`: DPDP Act 2023 / DPDP Rules 2025 aligned disclosure: exact categories received, local SQLite persistence, external API usage when enabled, no false encryption-at-rest claims.
  - `/terms`: Clinical documentation limitations, nurse professional responsibility, non-medical device disclaimer.
  - `/cookies`: Audited disclosure of cookies/localStorage mechanisms (strictly functional).
  - `/accessibility`: Keyboard navigation, screen-reader support, high-contrast, reduced motion.
  - `/support`: Troubleshooting guidance and direct email contact form to `chhandak45@gmail.com`.

### F. Cache-Busted Static Assets
- Introduce versioned asset queries (e.g., `/static/css/style.css?v=2.2.0`, `/static/js/app.js?v=2.2.0`) in `base.html` so ordinary browser refreshes immediately load fresh CSS and JS.

### G. Bounded Acceptance Testing
- Run Playwright test script validating the simplified header, streamlined hero, every footer link destination, and responsive viewports.
- Record local commit on `main`.
