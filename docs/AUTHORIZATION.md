# NurseVoice access control

The clinic operator provisions accounts. A staff assignment grants access to a patient's encounters, including encounters documented by another assigned colleague. A patient account links to one patient by foreign key. Staff and patient routes use separate projections. An unassigned resource returns 404. A role mismatch returns 403. An anonymous API request returns 401 and an anonymous browser GET to a protected page redirects to sign-in.

## Route inventory

All state-changing staff and patient-session requests require session-bound CSRF validation. JSON controllers use the X-CSRF-Token header. Login uses a short-lived sign-in cookie and matching form field. Logout accepts the same-origin CSRF header or form field. Clinical pages and API responses carry private, no-store cache directives.

| Method | Endpoint | Access and resource rule |
|---|---|---|
| GET | / | Public landing |
| GET | /login | Public sign-in form |
| POST | /login | Sign-in CSRF, valid credentials and throttling |
| POST | /logout | Either authenticated role, revokes current session |
| GET | /health | Public minimal readiness |
| GET | /about, /user-guide, /faq, /clinical-safety, /privacy, /terms, /cookies, /accessibility, /support | Public information |
| GET, HEAD | /static/{path} | Public application assets |
| GET | /dashboard | Staff, assigned patient directory and latest assigned visits |
| GET | /documentation | Staff, assigned patient and matching assigned draft, mode and status |
| GET | /patient/{patient_id}/history | Staff, assigned patient |
| GET | /visit/{visit_id}/extraction, /visit/{visit_id}/verify | Staff, visit belongs to assigned patient |
| GET | /api/patients | Staff, assigned patients |
| POST | /api/patients | Staff, creates a new patient and creator assignment atomically |
| GET | /api/patients/{patient_id} | Staff, assigned patient |
| GET | /api/patients/{patient_id}/history-data | Staff, assigned patient, released measurements |
| GET | /api/visits | Staff, assigned visits, optional assigned patient filter |
| POST | /api/visits | Staff, assigned patient in body, authenticated visit author, consent and meeting association checked |
| GET | /api/visits/{visit_id} | Staff, assigned visit including clinical working data |
| POST | /api/transcripts/import | Staff, assigned visit in body, mode, consent and finalization gates |
| GET | /api/wispr/status | Staff, connection availability |
| GET | /api/wispr/meetings | Staff, assigned patient query parameter, configured meeting IDs only |
| GET | /api/wispr/demo-scenarios | Staff, assigned patient query parameter, synthetic scenarios in demo mode |
| POST | /api/wispr/import-consultation | Staff, assigned consultation visit in body, consent, source and patient association checked |
| POST | /api/visits/{visit_id}/extract | Staff, assigned visit |
| GET | /api/visits/{visit_id}/clinical-record | Staff, assigned visit |
| POST | /api/visits/{visit_id}/verify-item, /api/visits/{visit_id}/verify-all | Staff, assigned visit and current revision |
| POST | /api/visits/{visit_id}/correct/preview, /api/visits/{visit_id}/correct/apply | Staff, assigned visit, revision and signed preview required to apply |
| POST | /api/visits/{visit_id}/clarify, /api/visits/{visit_id}/finalize | Staff, assigned visit, revision and verification gates |
| POST | /api/visits/{visit_id}/care-tasks/{task_id}/complete | Staff, task must belong to assigned visit |
| PUT | /api/patients/{patient_id}/visits/{visit_id}/care-tasks/{task_id}/completion | Staff, assigned patient, matching visit and verified task on a finalized record |
| GET | /api/visits/{visit_id}/handover, /api/visits/{visit_id}/pdf | Staff, assigned finalized and confirmed encounter |
| GET | /api/patients/{patient_id}/handover | Staff, assigned patient's finalized and confirmed encounters |
| GET | /patient/dashboard | Patient, linked profile and released visits only |
| GET | /patient/visits/{visit_id}/pdf | Patient, own released visit, patient-safe PDF |

## Storage and deployment

SQLite stores user identities, salted Argon2id hashes, assignment pairs, expiring login counters and session digests. Each session has a 256-bit opaque random bearer value in an HttpOnly, SameSite=Lax cookie. Logout revokes its database row. A successful login rotates the current browser session. SESSION_HOURS defaults to 8. Secure cookies default on. The server binds the CSRF token to the session and checks browser origin on mutations.

Startup creates the identity tables and adds nullable visits.staff_user_id and audit_logs.actor_user_id foreign keys in an explicit SQLite transaction. It inspects columns on each run. Errors abort startup. Historical clinical rows and recorded names stay intact. Back up the database before deploying a migration. Trusted provisioning independently links accounts to clinic patient UIDs. New staff audit entries record the acting account even when a colleague created the encounter.

## Local synthetic demonstration

Run `docker compose up --build`, open http://127.0.0.1:8000 and select **Sign in**. The Compose service binds to loopback, uses a dedicated named demo volume, enables DEMO_MODE and permits HTTP cookies. It creates fresh synthetic patients and accounts in one transaction. Subsequent starts reuse them. It refuses initial demo provisioning over a populated database.

| Username | Workspace |
|---|---|
| nurse.one | Clinical staff assigned SYN-PAT-101, 103, 104 and 105 |
| nurse.two | Clinical staff assigned SYN-PAT-102 |
| patient.one | Patient linked to SYN-PAT-101 |
| patient.two | Patient linked to SYN-PAT-102 |

The public synthetic-only password is `NurseVoice-demo-only!`. Sign in as nurse.one, document and finalize a visit for SYN-PAT-101, sign out, then open patient.one's dashboard to see the released visit and download its report. Stop with `docker compose down`. The named volume persists.

For a clinic-managed instance, supply its SQLite path and HTTPS configuration, set DEMO_MODE=false and COOKIE_SECURE=true, and provision operator-verified identities locally, for example:

```console
python -m scripts.provision_accounts --username clinic.nurse --display-name "Visiting Nurse" --role staff --patient-uid VERIFIED-CLINIC-UID
python -m scripts.provision_accounts --username clinic.patient --display-name "Patient" --role patient --patient-uid VERIFIED-CLINIC-UID
```

Passwords are entered at a hidden prompt. A staff account can start with zero assignments and create a new patient. A patient account requires one existing verified UID. There is no public registration, password reset service, administrator dashboard, MFA or tenant boundary. Restrict database, filesystem, backup and deployment access independently.

Set WISPR_MEETING_PATIENTS to an operator-maintained JSON object mapping each approved external meeting identifier to an existing, verified patient UID. Runtime retrieval requires a separately configured OAuth credential. Empty configuration grants no live meetings. Use synthetic information in the local demo. Verify external processing arrangements before connecting any clinical data. This work package does not establish production or clinical certification.

