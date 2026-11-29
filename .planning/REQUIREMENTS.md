# NurseVoice: Requirements Specification

## 1. Functional Requirements

### 1.1 Multilingual Voice Capture & Input
- **REQ-VOICE-01 (Primary Dictation):** Support dictation integration with Wispr Flow for real-time multilingual voice-to-text.
- **REQ-VOICE-02 (Browser Web Speech Fallback):** Provide built-in Web Speech API (`webkitSpeechRecognition`) supporting English (India), Hindi (`hi-IN`), and Bengali (`bn-IN`) directly in modern browsers without third-party extension dependencies.
- **REQ-VOICE-03 (Audio Recording & Upload):** Support in-browser microphone recording via MediaRecorder API as well as recorded audio file upload (`.wav`, `.mp3`, `.m4a`, `.webm`).
- **REQ-VOICE-04 (Manual Text Edit & Override):** Always display the transcribed transcript in an editable text area allowing the nurse to review, correct, or supplement text manually before analysis.

### 1.2 Clinical Information Extraction
- **REQ-EXTRACT-01 (Multilingual Understanding):** Extract structured clinical entities from natural spoken utterances in English, Hindi, Bengali, or code-mixed speech (e.g., *"Patient ka BP 130 by 85 tha, pulse 74, dressing change kiya aur Betadine lagaya"*).
- **REQ-EXTRACT-02 (Clinical Entity Schema):**
  - **Vitals:** Systolic BP, Diastolic BP, Heart Rate / Pulse, Respiratory Rate, SpO2 (Oxygen Saturation), Body Temperature (°F / °C), Blood Glucose (mg/dL), Blood Glucose timing (Fasting, Postprandial, Random).
  - **Chief Complaints / Reported Symptoms:** Severity, onset, description.
  - **Clinical Observations:** Wound status, mobility, pain level (1-10), mental alertness.
  - **Procedures Completed:** Wound dressing, IV cannulation, catheter care, insulin administration, nebulization, etc.
  - **Medications Administered:** Drug name, dosage, route, administration time.
  - **Dietary & Lifestyle Advice Given:** Hydration, diabetic diet, fluid restriction.
  - **Pending Actions / Follow-up Tasks:** Next dressing date, lab test due, physician consultation needed.
- **REQ-EXTRACT-03 (Pydantic Schema Validation):** Parse and validate AI model outputs into strictly typed Pydantic models with sanitization and boundary checking.
- **REQ-EXTRACT-04 (Offline / Regex Rule Fallback Engine):** When `GEMINI_API_KEY` is absent or the network fails, automatically fallback to a pure Python regex and keyword parsing engine capable of extracting vitals (BP, SpO2, Pulse, Temp, Sugar) and common procedural tags so the application remains 100% demoable.

### 1.3 Clinical Verification & Safety Gateways
- **REQ-SAFE-01 (Critical Value Flagging):** Automatically evaluate vitals against clinical thresholds:
  - Systolic BP > 160 or < 90 mmHg
  - Diastolic BP > 100 or < 60 mmHg
  - SpO2 < 92% (Hypoxia warning)
  - Pulse > 110 bpm (Tachycardia) or < 50 bpm (Bradycardia)
  - Temperature > 101.5°F (Fever alert)
  - Blood Glucose < 70 mg/dL (Hypoglycemia alert) or > 250 mg/dL (Hyperglycemia alert)
- **REQ-SAFE-02 (Explicit Confirmation Gate):** When any vital falls into the Alert or Critical range, require the nurse to review an alert card and click an explicit "Confirm Critical Values" button before saving the record to the database.
- **REQ-SAFE-03 (Missing Data Detection):** Identify missing routine vitals or incomplete visit elements (e.g., *"Missing SpO2 and Pulse"* or *"Wound condition not specified"*).
- **REQ-SAFE-04 (Voice Prompting / TTS):** Speak concise follow-up inquiries via the Web SpeechSynthesis API to prompt the nurse for missing or critical items (e.g., *"Please confirm: Blood pressure was recorded as 180 over 110. Is this correct?"*).

### 1.4 Patient Management & Visit Records
- **REQ-PATIENT-01:** Manage patient profiles (Patient ID, Name, Age, Gender, Primary Diagnoses, Attending Physician, Emergency Contact, Address/Location).
- **REQ-PATIENT-02:** Associate each voice documentation session with an active patient visit.
- **REQ-VISIT-01:** View structured chronological visit timeline with vitals trend chips (normal = green, alert = amber, critical = red).
- **REQ-VISIT-02:** Ability to review and edit structured records before final commit.

### 1.5 Handover Summary & PDF Export
- **REQ-HANDOVER-01:** Automatically generate a standardized clinical handover note using the SBAR (Situation, Background, Assessment, Recommendation) format based on recent visit logs.
- **REQ-PDF-01:** Generate a downloadable, professional PDF nursing visit sheet using ReportLab, containing patient demographics, timestamp, vitals table, completed procedures, nurse signature line, and pending items.

---

## 2. Non-Functional Requirements

- **NFR-PERF-01 (Latency):** Total turnaround time for transcription processing and structured extraction under 3.5 seconds on typical broadband/4G.
- **NFR-MOBILE-01 (Responsive Design):** The UI must be fully responsive, thumb-friendly on 360px+ screens (Android smartphones commonly used by nurses in India), with high-contrast text and clean touch targets.
- **NFR-RELIABLE-01 (Graceful Degradation):** The application must never crash or display an unhandled error if microphone permissions are denied, an API key is missing, or network drops.
- **NFR-CONTAINER-01 (Docker Compose):** Single-command startup (`docker compose up --build`) launching web app, database, and dependencies.

---

## 3. Data Dictionary & Schemas

### 3.1 Patient Model
- `id` (Integer, Primary Key)
- `patient_uid` (String, Unique e.g. "PAT-1001")
- `name` (String)
- `age` (Integer)
- `gender` (String: Male/Female/Other)
- `phone` (String)
- `address` (Text)
- `chronic_conditions` (Text / JSON list e.g. ["Hypertension", "Type 2 Diabetes"])
- `allergies` (Text / JSON list e.g. ["Penicillin"])
- `created_at` (DateTime)

### 3.2 Visit Record Model
- `id` (Integer, Primary Key)
- `patient_id` (ForeignKey -> Patient.id)
- `visit_date` (DateTime)
- `raw_transcript` (Text)
- `detected_language` (String: "en", "hi", "bn", "mixed")
- `systolic_bp` (Integer, nullable)
- `diastolic_bp` (Integer, nullable)
- `heart_rate` (Integer, nullable)
- `respiratory_rate` (Integer, nullable)
- `spo2` (Float, nullable)
- `temperature_f` (Float, nullable)
- `blood_glucose` (Float, nullable)
- `glucose_context` (String: Fasting / Postprandial / Random, nullable)
- `symptoms` (JSON: list of strings)
- `observations` (JSON: list of strings)
- `procedures` (JSON: list of strings)
- `medications_given` (JSON: list of objects `{name, dose, route, time}`)
- `pending_tasks` (JSON: list of strings)
- `has_critical_values` (Boolean)
- `critical_values_confirmed` (Boolean)
- `notes` (Text)
- `nurse_name` (String)
