#!/usr/bin/env python3
"""
NurseVoice — Idempotent Database Seeder
======================================
Loads synthetic Indian home healthcare patients into the SQLite database.
Safe to run multiple times without creating duplicates.
"""

import os
import sys
import json

# Ensure project root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.database import SessionLocal, init_db
from app.models.patient import Patient


SEED_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "seed_patients.json")


def seed_patients(db=None) -> int:
    close_db = False
    if db is None:
        init_db()
        db = SessionLocal()
        close_db = True

    try:
        if not os.path.exists(SEED_FILE):
            print(f"[ERROR] Seed file not found at: {SEED_FILE}")
            return 0

        with open(SEED_FILE, "r", encoding="utf-8") as f:
            patients_data = json.load(f)

        added_count = 0
        for p_data in patients_data:
            existing = db.query(Patient).filter(Patient.patient_uid == p_data["patient_uid"]).first()
            if not existing:
                new_patient = Patient(
                    patient_uid=p_data["patient_uid"],
                    name=p_data["name"],
                    age=p_data["age"],
                    gender=p_data["gender"],
                    phone=p_data.get("phone"),
                    address=p_data.get("address"),
                    conditions=p_data.get("conditions", []),
                    allergies=p_data.get("allergies", []),
                    attending_physician=p_data.get("attending_physician"),
                    emergency_contact=p_data.get("emergency_contact")
                )
                db.add(new_patient)
                added_count += 1

        db.commit()
        total_count = db.query(Patient).count()
        print(f"[INFO] Seeding complete: {added_count} new patient(s) added. Total in database: {total_count}.")
        return added_count
    finally:
        if close_db:
            db.close()


if __name__ == "__main__":
    count = seed_patients()
    print(f"Done. Added {count} patients.")
