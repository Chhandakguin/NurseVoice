"""Upgrade a copied, populated Phase 6 SQLite database, preserving every clinical table."""
import shutil
import sqlite3

from sqlalchemy import create_engine, inspect, text

from app.database import init_db


def test_phase6_copy_and_fresh_database(tmp_path):
    previous = tmp_path / "previous.sqlite"
    with sqlite3.connect(previous) as conn:
        from pathlib import Path
        conn.executescript((Path(__file__).parent / "fixtures" / "phase6_schema.sql").read_text())
        conn.executescript("""
            INSERT INTO patients(id, patient_uid, name, age, gender, conditions, allergies)
            VALUES (5, 'SYN-HIST', 'Historical Patient', 55, 'Male', '[]', '[]');
            INSERT INTO visits(id, patient_id, visit_date, nurse_name, mode, consent_status, status)
            VALUES (7, 5, '2025-04-01', 'Historical Nurse', 'quick_dictation', 'not_applicable', 'draft');
            INSERT INTO transcripts(id, visit_id, raw_text, source, speaker_segments)
            VALUES (9, 7, 'Historical transcript', 'manual_import', '[]');
            INSERT INTO clinical_records(id, visit_id, record_revision, verification_status,
                confirmed_by_nurse, verified_vitals, measurement_units, symptoms, observations, procedures,
                medications_administered, medication_instructions, missing_fields, flagged_ambiguities,
                field_evidence, correction_evidence, not_measured_fields, extraction_engine)
            VALUES (10, 7, 2, 'unverified', 0, '{}', '{}','[]','[]','[]','[]','[]','[]','[]','{}','{}','{}','synthetic_fixture');
            INSERT INTO care_tasks(id, visit_id, description, priority, is_completed, is_verified, provenance)
            VALUES (11,7,'Observe hand', 'routine',0,0,'manual');
            INSERT INTO audit_logs(id, visit_id, action, actor, revision, timestamp)
            VALUES (12,7,'created','Historical Nurse',1,'2025-04-01');
        """)
        prior = {table: conn.execute(f"SELECT * FROM {table}").fetchone()
                 for table in ("patients", "visits", "transcripts", "clinical_records", "care_tasks", "audit_logs")}
    copy = tmp_path / "upgrade.sqlite"
    shutil.copyfile(previous, copy)
    for path in (copy, tmp_path / "fresh.sqlite"):
        engine = create_engine("sqlite:///" + path.as_posix())
        init_db(bind=engine)
        init_db(bind=engine)
        with engine.connect() as conn:
            assert "users" in inspect(conn).get_table_names()
            if path == copy:
                for table, old_row in prior.items():
                    row = conn.execute(text(f"SELECT * FROM {table}")).one()
                    assert tuple(row[:len(old_row)]) == old_row
                assert conn.execute(text("SELECT staff_user_id FROM visits")).scalar_one() is None
                assert conn.execute(text("SELECT actor_user_id FROM audit_logs")).scalar_one() is None
        engine.dispose()
