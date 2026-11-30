# Phase 5 Plan: Safe SBAR Handovers & ReportLab PDF Export

**Phase:** Phase 5 — Safe SBAR Handovers & ReportLab PDF Export  
**Status:** In Progress / Planning  
**Core Deliverables:** Patient History Timeline, Objective SBAR Handover Generator, Pinned ReportLab Clinical PDF Generator, Care Task Management Toggle, and Automated Pytest Verification Suite.

---

## 1. Targeted Scope & Clinical Guardrails

### A. Objective SBAR Handover Generator (`app/services/handover.py`)
1. **Strict Handover Guardrail (No Invented Diagnoses):**
   - The SBAR handover generator synthesizes **strictly verified observations and documented care tasks**.
   - It strictly refuses to extrapolate medical diagnoses (e.g. diagnosing "Hypertensive Crisis", "Sepsis", or "Diabetic Ketoacidosis") or invent pharmacological alterations.
   - Any clinical recommendation is strictly confined to documented follow-up care tasks (e.g. dressing change, vitals check, physician notification).
   - Prominently displays the clinical disclaimer: *"Objective nursing synthesis only. Generated from verified clinical observations and documented care tasks. Refuses speculative medical diagnoses or unverified pharmacological modifications."*
2. **Dual Handover Modalities:**
   - **Single Visit Handover:** Focuses on the immediate shift/visit transition, presenting acute observations, vitals recorded, procedures performed, and immediate pending tasks.
   - **Longitudinal Multi-Visit Handover:** Summarizes the patient's care trajectory over the last 3 to 5 visits, highlighting vital sign trajectories (e.g. BP trending upward or downward) and ongoing care plans.
3. **Structured SBAR Framework:**
   - **S (Situation):** Patient identity (full name, UID, age, gender), visit timestamp, documenting nurse, and encounter mode (Quick Dictation vs Bedside Dialogue).
   - **B (Background):** Active chronic conditions, documented allergies (prominently flagged), and baseline vital parameters.
   - **A (Assessment / Verified Observations):** Verified vitals with explicit measurement units, documented symptoms with severity, executed nursing procedures, and on-site medications administered versus take-home instructions.
   - **R (Recommendation / Follow-up Tasks):** Specific documented care tasks with due dates and priority levels ("urgent" or "routine").

### B. ReportLab Clinical PDF Generator (`app/services/pdf_generator.py`)
1. **Pinned ReportLab 5.1.2 Engine:**
   - Uses `reportlab==5.1.2` Platypus architecture (`SimpleDocTemplate`, `Paragraph`, `Table`, `Spacer`, `colors`, `getSampleStyleSheet`).
   - Generates professional, publication quality, signed clinical summaries formatted for standard A4 printing.
2. **Document Structure & Layout:**
   - **Clinic Header & Identifier:** Institutional branding ("NurseVoice Clinical Documentation System"), visit identifier, visit date and time, and documenting nurse name.
   - **Patient Demographics Banner:** Patient UID, name, age, gender, active medical conditions, and high-visibility allergy alert box.
   - **Vital Signs Matrix:** Clean tabular layout with Parameter, Value, Measurement Unit, Biological Review Status (Standard vs Acknowledged Extreme), and transcript evidence timestamp.
   - **Clinical Observations & Procedures:** Bulleted summary of verified patient complaints, physical observations, and completed bedside interventions.
   - **Medication Administration Record:** Explicit partition between medications administered on-site during the visit and instructions given to the patient or caregiver.
   - **Care Tasks & Action Plan:** Ordered checklist of pending nursing follow-up tasks with priority and due date.
   - **Audit Trail & Digital Signature Stamp:** Record revision number, verification timestamp, extraction engine utilized, and nurse confirmation statement ("Electronically verified and locked by Staff Nurse").
   - **Standard Running Header & Footer:** Dynamic page numbering ("Page X of Y"), confidentiality warning, and synthetic demonstration notice.
3. **In-Memory Streaming:**
   - Generated entirely in memory via `io.BytesIO` without writing temporary files to disk, streaming directly via FastAPI `StreamingResponse`.

### C. Patient History Timeline & Workspace (`patient_history.html`)
1. **Design System Adherence (`docs/design/SKILL.md` Part B):**
   - Clean, modern clinical workspace utilizing Geist typography, Phosphor icons, subtle 1px borders, smooth light background (`#F8FAFC`), and Navy/Teal color hierarchy.
   - Zero italic fonts anywhere in the interface.
   - Zero hyphens inside copy and headings.
   - Strict spacing tokens (`spacing-100`, `spacing-200`, `spacing-300`, etc.) and type scale classes (`heading-4`, `title-2`, `body-3`, `caption-4`).
2. **Longitudinal Vitals Summary Cards:**
   - Mini metric cards at the top of the history view displaying the most recent readings for Blood Pressure, Pulse, SpO2, Temperature, and Blood Glucose, with comparison to prior visits.
3. **Chronological Visits Timeline:**
   - Rich visit cards displaying encounter mode, verification badge, finalization status, extracted vitals, symptoms, procedures, and direct action links.
   - Quick action buttons on each card:
     - "Download PDF Summary" (triggers direct PDF download)
     - "Generate SBAR Handover" (opens interactive modal/drawer)
     - "Open Verification Workspace" (for in-review or verified records)
4. **Interactive Care Tasks Checklist:**
   - Dedicated card displaying pending care tasks across all visits.
   - Real-time completion toggle via `/api/care-tasks/{id}/toggle` with instant UI update without requiring full page reload.
5. **Interactive SBAR Handover Modal & Audio Readout:**
   - Modal drawer presenting formatted SBAR card with single-click "Copy to Clipboard".
   - Integrated Web SpeechSynthesis audio player ("Listen to SBAR Handover") for auditory shift change handovers.

---

## 2. API Specifications

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/patient/{patient_id}/history` | Render redesigned patient history timeline template |
| `GET` | `/api/visits/{id}/handover` | Generate single-visit SBAR handover JSON |
| `GET` | `/api/patients/{id}/handover` | Generate longitudinal multi-visit SBAR handover JSON |
| `GET` | `/api/visits/{id}/pdf` | Stream generated ReportLab clinical visit summary PDF |
| `POST` | `/api/care-tasks/{id}/toggle` | Toggle care task completion status (`is_completed`) |
| `GET` | `/api/patients/{id}/history-data` | Retrieve structured patient history and vitals trend JSON |

---

## 3. Implementation Steps

### Step 1: Objective SBAR Handover Generator (`app/services/handover.py` & schemas)
- Create `app/schemas/handover.py`:
  - `SBARSection`: title, content, bullet points.
  - `SBARHandoverRead`: visit_id, patient_id, situation, background, assessment, recommendation, disclaimer, generated_at, modality.
- Implement `app/services/handover.py`:
  - `generate_visit_sbar(visit_id: int, db: Session) -> SBARHandoverRead`
  - `generate_patient_longitudinal_sbar(patient_id: int, db: Session) -> SBARHandoverRead`
  - Strict guardrail: filters strictly for verified clinical records; returns explicit refusal if asked for medical diagnoses.

### Step 2: ReportLab PDF Generator Service (`app/services/pdf_generator.py`)
- Implement `app/services/pdf_generator.py`:
  - Custom canvas with page numbering and running headers/footers (`NumberedCanvas`).
  - Clinic header, patient metadata table, vitals matrix with measurement units.
  - Formatted paragraphs for symptoms, procedures, and medications.
  - Structured care task table.
  - Nurse signature and revision audit block.
  - Return `bytes` from `io.BytesIO`.

### Step 3: API Route Integration
- Create `app/routes/handovers.py` for `/api/visits/{id}/handover` and `/api/patients/{id}/handover`.
- Create `app/routes/reports.py` for `/api/visits/{id}/pdf`.
- Create `app/routes/care_tasks.py` for `/api/care-tasks/{id}/toggle`.
- Register new routers in `app/main.py`.

### Step 4: Redesign Patient History Template & Client Script
- Redesign `app/templates/patient_history.html` adhering to `docs/design/SKILL.md` Part B:
  - Demographic header with condition badges and allergy warning.
  - Longitudinal vitals summary banner.
  - Active care tasks interactive checklist.
  - Chronological visit cards with PDF download, SBAR generation, and verification links.
  - SBAR Handover modal with copy to clipboard and text-to-speech audio narration.
- Create `app/static/js/patient_history.js` for handling care task toggles, SBAR retrieval, clipboard copy, and speech synthesis.

### Step 5: Comprehensive Automated Testing (`tests/test_phase5_history_handover_pdf.py`)
- SBAR structure and guardrail tests (validates SBAR format, verifies refusal of speculative diagnoses).
- ReportLab PDF generator tests (asserts `%PDF-` header, non-zero size, valid binary structure, 200 streaming response).
- Care task toggle tests (asserts state change, audit log creation, 404 for invalid task).
- Patient history rendering and data endpoint tests (asserts 200 response, accurate vitals trends).
- Full regression test run across all test suites.

---

## 4. Verification & Acceptance Criteria
1. `pytest tests/test_phase5_history_handover_pdf.py` passes with 100% success rate.
2. SBAR Handover strictly synthesizes verified observations and care tasks, refusing any diagnostic invention.
3. PDF generation downloads a clean, beautifully formatted document with zero external server dependencies.
4. Care tasks can be toggled interactively with immediate state persistence.
5. All 54+ existing regression tests continue to pass.
