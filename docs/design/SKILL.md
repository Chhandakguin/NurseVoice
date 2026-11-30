---
name: healthcare-institutional-design
description: "NurseVoice Design System: Institutional healthcare design language adhering strictly to the 60-30-10 color principle (60% Sage Green #9CAF88 dominant, 30% Concrete Grey #A7A7A7 structural, 10% Burnt Amber #CC5500 accent), typography hierarchy (Source Serif 4, Source Sans 3, Geist Mono), simplified top header, compact hero, and 4-column functional Sage Green footer."
---

# NurseVoice Institutional Healthcare Design System
*Clinical Authority, Calm Focus & Website Transparency*

NurseVoice transforms bedside and home-visit clinical dictation into verified, structured electronic medical records. This design system establishes institutional credibility, calm clinical focus, and rapid legibility for healthcare professionals.

---

## 1. Color Palette: Strict 60–30–10 Color Principle

To enforce visual identity and avoid excessive sterility or uncontrolled accents, NurseVoice strictly applies the **60–30–10 color rule**:

| Color Token | Hex Code | Visual Role (60–30–10 Rule) |
|---|---|---|
| **Sage Green** | `#9CAF88` | **60% Dominant Brand:** Substantial hero background, full-width footer background, verified/confirmed states, table headers, primary navigation accents, calm healthcare surfaces. |
| **Concrete Grey** | `#A7A7A7` | **30% Structural Neutral:** Card borders, subtle section dividers, tabular gridlines, secondary button outlines, inactive or background surfaces (`#F8F8F8`, `#EDEDED`, `#D6D6D6`). |
| **Burnt Amber** | `#CC5500` | **10% Controlled Accent:** Primary CTA buttons, recording pulse visualizers, physiological warning alerts, pending care task highlights, active focus states. |
| **Off-Black** | `#1A1A1A` | **Functional Contrast:** Primary headings, vital sign values, medical body copy, table labels. |
| **Pure White** | `#FFFFFF` | **Functional Surfaces:** Elevated clinical cards, input backgrounds, modal surfaces, high-contrast contrast layer. |

### Color Hierarchy Rules
- **Sage Dominance:** The previous design was excessively white with dominant orange buttons. Sage Green must be visually prominent across hero banners, card accents, table headers, and global footer surfaces.
- **Accents Restricted:** Burnt Amber is restricted to primary action buttons and urgent warnings; it must never dominate non-interactive background areas.
- **Strictly Prohibited:** Zero navy blue, teal, deep forest green, burgundy, cream, purple, or arbitrary neon hues.

---

## 2. Typography Hierarchy

Clinical documentation requires immediate legibility and institutional trust. NurseVoice utilizes three distinct typefaces:

### A. Editorial Headlines & Institutional Titles: `Source Serif 4`
- **Role:** Page hero titles, section headings, institutional card titles, modal headers.
- **Weights:** 400 (Regular), 600 (Semibold), 700 (Bold).
- **Aesthetic:** Evokes medical literature gravitas and institutional authority.

### B. Interface & Running Clinical Copy: `Source Sans 3`
- **Role:** Body text, form labels, nurse instructions, table contents, navigation links, button text.
- **Weights:** 400 (Regular), 500 (Medium), 600 (Semibold), 700 (Bold).
- **Aesthetic:** Highly legible, humanist sans-serif designed for continuous reading under intense clinical workflows.

### C. Clinical Telemetry, Vitals & Revisions: `Geist Mono`
- **Role:** Blood pressure, pulse, SpO2, blood glucose, temperature, revision timestamps, audit hashes.
- **Weights:** 400 (Regular), 500 (Medium), 600 (Semibold).
- **Aesthetic:** Monospaced tabular alignment ensuring numbers never shift during live updates or comparisons.

### Typography Rules
- **Zero Italic Fonts:** Never use italic styling anywhere in clinical interfaces to ensure maximum optical clarity.
- **No Hyphens Inside Copy:** Rewrite phrases rather than using hyphenated line wraps.
- **Balanced Line Wraps:** Apply `text-wrap: balance` for titles and `text-wrap: pretty` for clinical paragraphs.

---

## 3. Structural Layout & Component Architecture

### A. Global Header (Clean & Minimal)
- Fixed to viewport top (100% width) with `position: sticky; top: 0; z-index: 1020;`.
- Clean white background (`#FFFFFF`) with a 1px concrete bottom border (`#EDEDED`).
- **Contains strictly:**
  1. NurseVoice brand icon (Sage Green background with microphone icon) and wordmark (Source Serif 4).
  2. `Dashboard` navigation link (`/`).
  3. `Document Visit` navigation link (`/documentation`).
  4. `New Visit` primary action button (`/documentation`).
- **Completely removed:** Unnecessary utility bar, promotional badges (`Clinical Active`), and logo subtitles (`Clinical Documentation`).

### B. Dashboard Hero Section
- Clean, compact, elegant Sage Green container (`background: var(--nv-sage-light); border: 1px solid var(--nv-sage-border);`).
- Contains **only** the primary headline:
  `Less paperwork. More patient care.`
- **Removed:** Redundant promotional badges, system status cards, and duplicate workflow buttons inside the hero banner (the two interactive workflow cards immediately below provide those actions).

### C. Functional Sage Green Footer
- **Background:** Rich Sage Green (`#9CAF88`) with high-contrast text.
- **Columns & Verified Destinations:**
  1. **Explore NurseVoice**: Home (`/`), Clinical Dashboard (`/`), Quick Dictation (`/documentation?mode=quick_dictation`), Bedside Consultation (`/documentation?mode=full_consultation`), Patient Records (`/#patientDirectoryTable`).
  2. **Resources**: About NurseVoice (`/about`), How It Works (`/about#how-it-works`), User Guide (`/user-guide`), Frequently Asked Questions (`/faq`), Clinical Safety (`/clinical-safety`).
  3. **Legal & Privacy**: Privacy Policy (`/privacy`), Terms & Conditions (`/terms`), Cookie Policy (`/cookies`), Accessibility Statement (`/accessibility`).
  4. **Support**: Contact & Support (`/support`), Data & Privacy Requests (`/privacy#privacy-requests`), Cookie Preferences (triggers interactive modal dialog).
- **Copyright:** `© 2026 NurseVoice. All rights reserved.`
- **Verified Support:** `chhandak45@gmail.com` with email icon, blank message box, and send message icon. Zero fabricated corporate addresses or telephone numbers.

---

## 4. Accessibility & Website Transparency

- **WCAG AA Compliance:** Text contrast ratios meet or exceed 4.5:1 against card, sage, and page backgrounds.
- **Motion Restraint:** Animations decelerate with `cubic-bezier(0.22, 1, 0.36, 1)`.
- **`prefers-reduced-motion`:** All continuous pulses and waveform transitions seamlessly collapse to static indicators when reduced motion is preferred.
- **Static Cache Busting:** All CSS and JS asset references include versioned queries (`style.css?v=2.2.0`) preventing stale browser cache issues.
