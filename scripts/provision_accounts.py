"""Trusted local account provisioning. Credentials are entered at the terminal."""
import argparse
import getpass
import json
from pathlib import Path

from app.config import settings
from app.database import SessionLocal, init_db
from app.models import Patient, PatientAssignment, User
from app.security import hash_password

DEMO_PASSWORD = "NurseVoice-demo-only!"
SEEDS = Path(__file__).resolve().parents[1] / "data" / "seed_patients.json"


def provision_demo(db):
    if not settings.DEMO_MODE:
        raise RuntimeError("Public demonstration identities require DEMO_MODE.")
    accounts = (("nurse.one", "Nurse Asha", "staff"), ("nurse.two", "Nurse Meera", "staff"),
                ("patient.one", "Demo patient one", "patient"), ("patient.two", "Demo patient two", "patient"))
    existing = db.query(User).filter(User.username.in_([a[0] for a in accounts])).all()
    if len(existing) == 4 and all(user.is_demo for user in existing):
        return
    if existing or db.query(Patient).first() or db.query(User).first():
        raise RuntimeError("Demo provisioning requires a dedicated empty database on first startup.")
    patients = [Patient(**row) for row in json.loads(SEEDS.read_text(encoding="utf-8"))]
    db.add_all(patients)
    db.flush()
    by_uid = {p.patient_uid: p for p in patients}
    for index, (username, display_name, role) in enumerate(accounts):
        owner = by_uid[("SYN-PAT-101", "SYN-PAT-102")[index % 2]]
        user = User(username=username, display_name=display_name, role=role, is_demo=True,
                    password_hash=hash_password(DEMO_PASSWORD), patient_id=owner.id if role == "patient" else None)
        db.add(user)
        db.flush()
        if role == "staff":
            for p in patients:
                if (p.patient_uid == "SYN-PAT-102") == (index == 1):
                    db.add(PatientAssignment(user_id=user.id, patient_id=p.id))
    db.commit()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--username", required=True)
    parser.add_argument("--display-name", required=True)
    parser.add_argument("--role", required=True, choices=["staff", "patient"])
    parser.add_argument("--patient-uid", action="append", default=[], help="Independently verified clinic identifier")
    args = parser.parse_args()
    if settings.DEMO_MODE or (args.role == "patient" and len(args.patient_uid) != 1):
        parser.error("Use non-demo mode and exactly one verified patient UID for a patient account.")
    username = args.username.strip().lower()
    if not username or len(username) > 100:
        parser.error("Username must contain 1 to 100 characters.")
    init_db()
    with SessionLocal() as db:
        patients = db.query(Patient).filter(Patient.patient_uid.in_(args.patient_uid)).all()
        if len(patients) != len(set(args.patient_uid)):
            parser.error("Unknown patient UID. Verify the clinic record.")
        if db.query(User).filter_by(username=username).first():
            parser.error("Username already provisioned.")
        password = getpass.getpass("New password: ")
        if password == DEMO_PASSWORD or not 12 <= len(password) <= 1024 or password != getpass.getpass("Confirm password: "):
            parser.error("Use a matching independent password of 12 to 1024 characters.")
        user = User(username=username, display_name=args.display_name, role=args.role,
                    password_hash=hash_password(password), patient_id=patients[0].id if args.role == "patient" else None)
        db.add(user)
        db.flush()
        if args.role == "staff":
            db.add_all(PatientAssignment(user_id=user.id, patient_id=p.id) for p in patients)
        db.commit()


if __name__ == "__main__":
    main()

