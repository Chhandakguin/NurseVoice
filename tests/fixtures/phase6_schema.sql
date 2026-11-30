-- Phase 6 clinical schema before authentication.
CREATE TABLE audit_logs (
	id INTEGER NOT NULL, 
	visit_id INTEGER NOT NULL, 
	action VARCHAR(60) NOT NULL, 
	actor VARCHAR(100) NOT NULL, 
	revision INTEGER NOT NULL, 
	details JSON, 
	timestamp DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(visit_id) REFERENCES visits (id) ON DELETE CASCADE
);
CREATE TABLE care_tasks (
	id INTEGER NOT NULL, 
	visit_id INTEGER NOT NULL, 
	description TEXT NOT NULL, 
	due_date VARCHAR(50), 
	priority VARCHAR(20) NOT NULL, 
	is_completed BOOLEAN NOT NULL, 
	is_verified BOOLEAN NOT NULL, 
	provenance VARCHAR(50) NOT NULL, 
	evidence JSON, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(visit_id) REFERENCES visits (id) ON DELETE CASCADE
);
CREATE TABLE clinical_records (
	id INTEGER NOT NULL, 
	visit_id INTEGER NOT NULL, 
	record_revision INTEGER NOT NULL, 
	verification_status VARCHAR(30) NOT NULL, 
	confirmed_by_nurse BOOLEAN NOT NULL, 
	verified_vitals JSON NOT NULL, 
	systolic_bp INTEGER, 
	diastolic_bp INTEGER, 
	pulse INTEGER, 
	respiratory_rate INTEGER, 
	spo2 FLOAT, 
	temperature FLOAT, 
	blood_glucose FLOAT, 
	glucose_context VARCHAR(30), 
	measurement_units JSON NOT NULL, 
	symptoms JSON NOT NULL, 
	observations JSON NOT NULL, 
	procedures JSON NOT NULL, 
	medications_administered JSON NOT NULL, 
	medication_instructions JSON NOT NULL, 
	missing_fields JSON NOT NULL, 
	flagged_ambiguities JSON NOT NULL, 
	field_evidence JSON NOT NULL, 
	correction_evidence JSON NOT NULL, 
	not_measured_fields JSON NOT NULL, 
	extraction_engine VARCHAR(30) NOT NULL, 
	created_at DATETIME, 
	updated_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(visit_id) REFERENCES visits (id) ON DELETE CASCADE
);
CREATE TABLE patients (
	id INTEGER NOT NULL, 
	patient_uid VARCHAR(32) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	age INTEGER NOT NULL, 
	gender VARCHAR(20) NOT NULL, 
	phone VARCHAR(30), 
	address TEXT, 
	conditions JSON NOT NULL, 
	allergies JSON NOT NULL, 
	attending_physician VARCHAR(120), 
	emergency_contact VARCHAR(120), 
	created_at DATETIME, 
	PRIMARY KEY (id)
);
CREATE TABLE transcripts (
	id INTEGER NOT NULL, 
	visit_id INTEGER NOT NULL, 
	raw_text TEXT NOT NULL, 
	source VARCHAR(50) NOT NULL, 
	detected_language VARCHAR(20), 
	speaker_segments JSON NOT NULL, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(visit_id) REFERENCES visits (id) ON DELETE CASCADE
);
CREATE TABLE visits (
	id INTEGER NOT NULL, 
	patient_id INTEGER NOT NULL, 
	visit_date DATETIME NOT NULL, 
	nurse_name VARCHAR(100) NOT NULL, 
	mode VARCHAR(30) NOT NULL, 
	consent_status VARCHAR(20) NOT NULL, 
	external_meeting_id VARCHAR(100), 
	status VARCHAR(30) NOT NULL, 
	created_at DATETIME, 
	updated_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(patient_id) REFERENCES patients (id) ON DELETE CASCADE
);
CREATE INDEX ix_audit_logs_visit_id ON audit_logs (visit_id);
CREATE INDEX ix_care_tasks_visit_id ON care_tasks (visit_id);
CREATE UNIQUE INDEX ix_clinical_records_visit_id ON clinical_records (visit_id);
CREATE UNIQUE INDEX ix_patients_patient_uid ON patients (patient_uid);
CREATE UNIQUE INDEX ix_transcripts_visit_id ON transcripts (visit_id);
CREATE UNIQUE INDEX ix_visits_external_meeting_id ON visits (external_meeting_id);
CREATE INDEX ix_visits_patient_id ON visits (patient_id);
