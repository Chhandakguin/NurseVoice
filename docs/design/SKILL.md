---
name: healthcare-institutional-design
description: "NurseVoice Design System: Mayo Clinic inspired institutional design language with strict 3-color palette (Sage Green #9CAF88, Concrete Grey #A7A7A7, Burnt Amber #CC5500), typography hierarchy (Source Serif 4, Source Sans 3, Geist Mono), top-anchored institutional header, multi-column institutional footer, and WCAG AA accessibility standards."
---

# NurseVoice Institutional Healthcare Design System
*Inspired by the institutional design authority of Mayo Clinic (`mayoclinic.org`)*

NurseVoice transforms bedside and home-visit clinical dictation into verified, structured electronic medical records. This design system establishes institutional credibility, calm clinical focus, and rapid legibility for healthcare professionals.

---

## 1. Color Palette: Strict 3-Color Hierarchy

To avoid visual noise and enforce institutional authority, NurseVoice strictly adheres to a **three-color system** complemented only by functional neutrals (pure white `#FFFFFF` and charcoal/black `#1A1A1A` for text and contrast).

| Color Token | Hex Code | Role & Usage |
|---|---|---|
| **Sage Green** | `#9CAF88` | **Primary Brand & Health Authority:** Main navigation accents, confirmed/verified clinical states, institutional card headers, footer background, calm healthcare surfaces. |
| **Concrete Grey** | `#A7A7A7` | **Neutral Structure & Division:** Card borders, subtle section dividers, tabular grid lines, secondary button outlines, inactive or background surfaces. |
| **Burnt Amber** | `#CC5500` | **Primary Action & Attention:** Primary CTA buttons, recording pulse visualizers, physiological warning alerts, pending care task highlights, active focus states. |
| **Off-Black** | `#1A1A1A` | **High-Contrast Text:** Primary headings, vital sign values, medical body copy, table labels. |
| **Pure White** | `#FFFFFF` | **Card & Surface Backgrounds:** Elevated clinical cards, input backgrounds, modal surfaces, high contrast contrast layer. |

### Color Tints & Functional Tokens
- **Sage Subtle / Light:** `#F4F6F2` (10% tint for page background or verified vitals box), `#E8ECE2` (20% tint for subtle badges)
- **Concrete Light / Surface:** `#F2F2F2` (page canvas background), `#E5E5E5` (subtle border lines)
- **Burnt Amber Subtle:** `#FDF3EB` (10% tint for pending warning cards), `#B34A00` (hover state for CTA buttons)

### Strictly Prohibited
- **Zero Navy Blue or Teal** (superseded previous prototype palette).
- **Zero Deep Forest Green, Burgundy, Cream, Purple, or arbitrary neon hues.**

---

## 2. Typography Hierarchy

Clinical documentation requires immediate legibility and institutional trust. NurseVoice utilizes three distinct typefaces:

### A. Editorial Headlines & Institutional Titles: `Source Serif 4`
- **Role:** Page hero titles, section headings, institutional card titles, modal headers.
- **Weights:** 400 (Regular), 600 (Semibold), 700 (Bold).
- **Aesthetic:** Evokes decades of medical literature, patient care gravitas, and institutional authority modeled after Mayo Clinic.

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

### A. Top-Anchored Institutional Header (Replaces Floating Pill)
- Anchored flush to the top of the viewport (100% width) with `position: sticky; top: 0; z-index: 1000;`.
- Clean white background (`#FFFFFF`) with a crisp 1px concrete border (`#E5E5E5`).
- Institutional brand mark featuring the NurseVoice emblem with Sage Green badge and Mayo-style editorial serif wordmark.
- Clear clinical navigation tabs (Dashboard, Patients, Clinical Workflow).
- Quick Action CTA styled in Burnt Amber (`#CC5500`) for immediate visit documentation.
- Responsive mobile drawer menu for touch screens below 768px.

### B. Institutional 4-Column Footer (Mayo Clinic Model)
- Background in dignified Sage Green / Concrete contrast with clean white typography.
- Structured into 4 distinct institutional columns:
  1. **NurseVoice:** Voice-first clinical documentation platform purpose-built for Indian home healthcare and bedside visits.
  2. **Clinical Services:** Quick Dictation, Bedside Consultation, Patient Records, SBAR Handover Generation.
  3. **Resources:** Clinical Workflow Documentation, Operational Guidelines, Healthcare Security, Help & Support.
  4. **Contact:** Official open-source repository, Clinical operations inquiries, India Home Healthcare support.
- **Prohibited:** Any references to hackathons, prototypes, phases, or temporary slogans.

### C. Hero Section (Dashboard)
- Headline: *"Less paperwork. More patient care."* (in `Source Serif 4`, 36px/44px).
- Subtext: *"Voice-first clinical documentation for Indian home healthcare."* (in `Source Sans 3`, 18px/28px).
- Quick action cards with crisp 1px borders, Sage Green accent icons, and Burnt Amber action triggers.

### D. Recording & Voice Workspace
- Real-time audio waveform visualizer responding to mic input.
- Burnt Amber recording pulse indicator (`pulse-amber` animation).
- Duration counter in `Geist Mono` displaying elapsed time.
- Distinct states: Idle, Listening/Recording, Processing, and Review Ready.

### E. Clinical Verification Matrix
- 6-vital physiological grid (BP, Pulse, SpO2, Temp, Resp, Glucose) rendered in high-contrast cards.
- Verified items carry Sage Green borders and checkmarks.
- Extreme or unacknowledged items carry Burnt Amber warning borders and explicit review buttons.
- Two-phase conversational correction preview card with cryptographic revision binding and visual diff.

### F. Patient History Workspace
- Renamed *"Nursing Follow-up Tasks"* (formerly "Pending Nursing Follow-up Tasks").
- Explicit guidance: *"Review pending care activities. Mark tasks completed once clinical intervention is performed."*
- Longitudinal vitals trajectory cards and interactive SBAR Handover modal.

---

## 4. Accessibility & Motion

- **WCAG AA Compliance:** Text contrast ratios meet or exceed 4.5:1 against card and page backgrounds.
- **Motion Restraint:** Animations decelerate with `cubic-bezier(0.22, 1, 0.36, 1)`.
- **`prefers-reduced-motion`:** All continuous pulses and waveform transitions seamlessly collapse to static indicators when reduced motion is preferred.
- **Full Viewport Responsiveness:** Tested and verified across 360px, 390px, 768px, 1024px, 1440px, and 1920px.
