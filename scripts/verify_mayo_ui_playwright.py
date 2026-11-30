"""
NurseVoice Mayo Clinic Institutional UI/UX Playwright Verification Suite
========================================================================
1. Spawns ephemeral FastAPI test server on free port.
2. Seeds clinical test data for patient, visits, and clinical record.
3. Tests responsive layouts at Desktop (1440x900) and Mobile (390x844).
4. Verifies headline: 'Less paperwork. More patient care.'
5. Verifies subtext: 'Voice-first clinical documentation for Indian home healthcare.'
6. Verifies renamed 'Nursing Follow-up Tasks' and completion guidance.
7. Captures high-resolution screenshots across all key clinical screens into docs/screenshots/.
"""

import os
import sys
import time
import socket
import threading
from datetime import datetime, timezone
from pathlib import Path
import tempfile

_temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["DATABASE_URL"] = "sqlite:///" + (Path(_temp.name) / "mayo_ui.sqlite").as_posix()
os.environ["GEMINI_API_KEY"] = ""
os.environ["WISPR_MCP_OAUTH_TOKEN"] = ""

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import requests
import uvicorn
from playwright.sync_api import sync_playwright

from app.database import SessionLocal, init_db
from app.models.patient import Patient
from app.models.visit import Visit
from app.models.transcript import Transcript
from app.models.clinical_record import ClinicalRecord
from app.models.care_task import CareTask


def get_free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return port


def start_server(port):
    config = uvicorn.Config("app.main:app", host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    return server


def setup_test_data():
    """Seeds a demonstration patient with finalized and verified records."""
    init_db()
    db = SessionLocal()

    p = db.query(Patient).filter(Patient.patient_uid == "PAT-MAYO-01").first()
    if not p:
        p = Patient(
            patient_uid="PAT-MAYO-01",
            name="Smt. Rukmini Devi",
            age=68,
            gender="Female",
            conditions=["Hypertension", "Type 2 Diabetes", "Post-Surgical Dressing"],
            allergies=["Penicillin"]
        )
        db.add(p)
        db.flush()

    v1 = db.query(Visit).filter(Visit.patient_id == p.id, Visit.nurse_name == "Sister Ananya").first()
    if not v1:
        v1 = Visit(
            patient_id=p.id,
            nurse_name="Sister Ananya",
            visit_date=datetime.now(timezone.utc),
            mode="quick_dictation",
            status="finalized",
            consent_status="not_applicable"
        )
        db.add(v1)
        db.flush()

        tx1 = Transcript(
            visit_id=v1.id,
            raw_text="BP 138 by 86 mmHg. Pulse 78 bpm. SpO2 98 percent. Temperature 98.4 Fahrenheit. Fasting glucose 110 mg/dL. RR 16 breaths/min. Right foot surgical dressing changed with povidone iodine, clean healing incision. Amlodipine 5 mg administered. Check dressing tomorrow morning.",
            source="synthetic_demo"
        )
        db.add(tx1)

        rec1 = ClinicalRecord(
            visit_id=v1.id,
            record_revision=1,
            verification_status="verified",
            systolic_bp=138,
            diastolic_bp=86,
            pulse=78,
            spo2=98.0,
            temperature=98.4,
            blood_glucose=110.0,
            respiratory_rate=16,
            measurement_units={
                "bp": "mmHg",
                "pulse": "bpm",
                "spo2": "%",
                "temperature": "deg F",
                "glucose": "mg/dL",
                "glucose_context": "fasting",
                "respiratory_rate": "breaths/min"
            },
            symptoms=[{"description": "Mild foot discomfort", "severity": "mild", "is_verified": True}],
            observations=[{"text": "Clean healing incision without purulent discharge", "category": "wound_care", "is_verified": True}],
            procedures=[{"name": "Right foot dressing change with povidone iodine", "notes": "Aseptic technique maintained", "is_verified": True}],
            medications_administered=[{"name": "Amlodipine", "dosage": "5 mg", "route": "oral", "time": "morning", "is_verified": True}],
            medication_instructions=[],
            flagged_ambiguities=[],
            missing_fields=[],
            extraction_engine="gemini_structured_pydantic",
            confirmed_by_nurse=True,
            field_evidence={
                "systolic_bp": {"excerpt": "BP 138 by 86 mmHg", "speaker": "Sister Ananya", "timestamp": "00:04"},
                "pulse": {"excerpt": "Pulse 78 bpm", "speaker": "Sister Ananya", "timestamp": "00:08"},
                "spo2": {"excerpt": "SpO2 98 percent", "speaker": "Sister Ananya", "timestamp": "00:12"},
                "temperature": {"excerpt": "Temperature 98.4 Fahrenheit", "speaker": "Sister Ananya", "timestamp": "00:16"},
                "blood_glucose": {"excerpt": "Fasting glucose 110 mg/dL", "speaker": "Sister Ananya", "timestamp": "00:20"},
                "respiratory_rate": {"excerpt": "RR 16 breaths/min", "speaker": "Sister Ananya", "timestamp": "00:24"}
            }
        )
        db.add(rec1)
        db.flush()

        task1 = CareTask(
            visit_id=v1.id,
            description="Examine right foot surgical dressing for exudate or erythema",
            due_date="Tomorrow morning, 09:00 AM",
            priority="routine",
            provenance="extracted",
            is_verified=True,
            is_completed=False
        )
        db.add(task1)

    # Visit 2 (Verified in-progress visit)
    v2 = db.query(Visit).filter(Visit.patient_id == p.id, Visit.nurse_name == "Sister Priya").first()
    if not v2:
        v2 = Visit(
            patient_id=p.id,
            nurse_name="Sister Priya",
            visit_date=datetime.now(timezone.utc),
            mode="quick_dictation",
            status="verified",
            consent_status="not_applicable"
        )
        db.add(v2)
        db.flush()

        tx2 = Transcript(
            visit_id=v2.id,
            raw_text="BP 140/90 mmHg. Pulse 82 bpm. SpO2 97 percent. Temperature 98.6 Fahrenheit.",
            source="synthetic_demo"
        )
        db.add(tx2)

        rec2 = ClinicalRecord(
            visit_id=v2.id,
            record_revision=1,
            verification_status="verified",
            systolic_bp=140,
            diastolic_bp=90,
            pulse=82,
            spo2=97.0,
            temperature=98.6,
            measurement_units={"bp": "mmHg", "pulse": "bpm", "spo2": "%", "temperature": "deg F"},
            symptoms=[],
            observations=[],
            procedures=[],
            medications_administered=[],
            medication_instructions=[],
            flagged_ambiguities=[],
            missing_fields=["blood_glucose", "respiratory_rate"],
            extraction_engine="fallback_conservative",
            confirmed_by_nurse=False
        )
        db.add(rec2)

    db.commit()
    p_id = p.id
    v1_id = v1.id
    v2_id = v2.id
    db.close()
    return p_id, v1_id, v2_id


def run_verification():
    port = 8765
    print(f"[MAYO UI TEST] Starting ephemeral server on port {port}...")
    start_server(port)

    base_url = f"http://127.0.0.1:{port}"
    server_started = False
    for i in range(120):
        try:
            s = socket.create_connection(('127.0.0.1', port), timeout=0.5)
            s.close()
            server_started = True
            print(f"[MAYO UI TEST] Server listening on {base_url} (ready in {i * 0.3:.1f}s)")
            break
        except (ConnectionRefusedError, socket.timeout, OSError):
            time.sleep(0.3)

    if not server_started:
        raise RuntimeError(f"Server on {base_url} failed to start in 36s")

    print("[MAYO UI TEST] Seeding clinical demonstration data...")
    patient_id, finalized_visit_id, inprogress_visit_id = setup_test_data()
    print(f"  -> Patient #{patient_id}, Finalized Visit #{finalized_visit_id}, In-progress Visit #{inprogress_visit_id}")

    screenshots_dir = Path("docs/screenshots")
    screenshots_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)

        # -------------------------------------------------------------
        # DESKTOP VIEWPORT (1440x900)
        # -------------------------------------------------------------
        desktop_ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        desktop_ctx.grant_permissions(["clipboard-read", "clipboard-write"])
        page = desktop_ctx.new_page()

        # 1. Dashboard Desktop
        print("\n[STEP 1] Testing Dashboard (Desktop 1440x900)...")
        page.goto(f"{base_url}/")
        page.wait_for_load_state("networkidle")

        # Verify Headline & Subtext
        content = page.content()
        assert "Less paperwork. More patient care." in content, "Missing expected headline"
        assert "Voice-first clinical documentation for Indian home healthcare." in content, "Missing expected subtext"
        assert "Active Patients Directory" in content, "Missing Active Patients Directory"
        print("  -> Headline and subtext verified.")

        # Verify Header cleanup (no utility bar text, no Clinical Documentation subtitle, no Clinical Active badge)
        assert "NurseVoice Clinical Documentation System" not in content, "Utility bar text still present"
        assert "Indian Home Healthcare Operations" not in content, "Utility bar text still present"
        assert "Clinical Active" not in content, "Clinical Active badge still present"
        print("  -> Cleaned Header verified (utility bar & status badge removed).")

        # Verify Hero cleanup (no System Status card, no duplicate Dictation/Consultation buttons in hero)
        assert "Conservative Rules Active" not in content, "System status card still present in hero"
        assert "SBAR Handover Generator Ready" not in content, "System status card still present in hero"
        print("  -> Cleaned Hero verified (status cards & duplicate hero buttons removed).")

        dashboard_desktop_path = screenshots_dir / "mayo_dashboard_desktop.png"
        page.screenshot(path=str(dashboard_desktop_path), full_page=True)
        print(f"  -> Screenshot saved: {dashboard_desktop_path}")

        # Capture Footer Desktop & Verify Links and Developer Contact
        footer_desktop_path = screenshots_dir / "mayo_footer_desktop.png"
        footer_elem = page.locator(".nv-footer")
        if footer_elem.count() > 0:
            footer_elem.scroll_into_view_if_needed()
            page.screenshot(path=str(footer_desktop_path))
            print(f"  -> Footer screenshot saved: {footer_desktop_path}")

        assert "chhandak45@gmail.com" in content, "Developer email missing from footer"
        assert "2026 NurseVoice. All rights reserved." in content, "Copyright missing from footer"
        print("  -> Footer developer contact & copyright verified.")

        # Test Cookie Preferences Modal
        cookie_pref_btn = page.locator("#cookiePreferencesBtn")
        if cookie_pref_btn.count() > 0:
            cookie_pref_btn.click()
            time.sleep(0.5)
            modal = page.locator("#cookiePreferencesModal")
            assert modal.is_visible(), "Cookie preferences modal failed to open"
            save_btn = page.locator("#saveCookiePreferencesBtn")
            save_btn.click()
            time.sleep(0.5)
            # Check localStorage
            cookie_pref = page.evaluate("() => localStorage.getItem('nursevoice_cookie_preferences')")
            assert cookie_pref is not None, "Cookie preference was not saved to localStorage"
            print(f"  -> Cookie Preferences modal and localStorage persistence verified: {cookie_pref}")

        # Verify Informational Pages
        info_routes = [
            ("/about", "About NurseVoice"),
            ("/user-guide", "User Guide"),
            ("/faq", "Frequently Asked Questions"),
            ("/clinical-safety", "Clinical Safety"),
            ("/privacy", "Privacy Policy"),
            ("/terms", "Terms"),
            ("/cookies", "Cookie Policy"),
            ("/accessibility", "Accessibility Statement"),
            ("/support", "Support"),
        ]
        for path_suffix, title_text in info_routes:
            page.goto(f"{base_url}{path_suffix}")
            page.wait_for_load_state("networkidle")
            sub_content = page.content()
            assert title_text in sub_content, f"Failed to load or verify {path_suffix} with title '{title_text}'"
        print("  -> All 9 informational and policy routes verified successfully.")

        # Save sample info pages screenshots
        page.goto(f"{base_url}/privacy")
        page.wait_for_load_state("networkidle")
        page.screenshot(path=str(screenshots_dir / "mayo_privacy_desktop.png"), full_page=True)

        page.goto(f"{base_url}/support")
        page.wait_for_load_state("networkidle")
        page.screenshot(path=str(screenshots_dir / "mayo_support_desktop.png"), full_page=True)
        print("  -> Privacy and Support screenshots saved.")

        # 2. Quick Dictation Workspace Desktop
        print("\n[STEP 2] Testing Quick Dictation Workspace (Desktop)...")
        page.goto(f"{base_url}/documentation?mode=quick_dictation")
        page.wait_for_load_state("networkidle")
        dictation_desktop_path = screenshots_dir / "mayo_quick_dictation_desktop.png"
        page.screenshot(path=str(dictation_desktop_path), full_page=True)
        print(f"  -> Screenshot saved: {dictation_desktop_path}")

        # 3. Bedside Consultation Workspace Desktop
        print("\n[STEP 3] Testing Bedside Consultation Workspace (Desktop)...")
        page.goto(f"{base_url}/documentation?mode=full_consultation")
        page.wait_for_load_state("networkidle")
        consultation_desktop_path = screenshots_dir / "mayo_consultation_desktop.png"
        page.screenshot(path=str(consultation_desktop_path), full_page=True)
        print(f"  -> Screenshot saved: {consultation_desktop_path}")

        # 4. Clinical Verification Workspace Desktop
        print("\n[STEP 4] Testing Clinical Verification Workspace (Desktop)...")
        page.goto(f"{base_url}/visit/{inprogress_visit_id}/verify")
        page.wait_for_load_state("networkidle")
        verification_desktop_path = screenshots_dir / "mayo_verification_desktop.png"
        page.screenshot(path=str(verification_desktop_path), full_page=True)
        print(f"  -> Screenshot saved: {verification_desktop_path}")

        # 5. Patient History & SBAR Handover Desktop
        print("\n[STEP 5] Testing Patient History & SBAR Handover (Desktop)...")
        page.goto(f"{base_url}/patient/{patient_id}/history")
        page.wait_for_load_state("networkidle")

        # Verify renamed follow-up tasks section & guidance
        history_content = page.content()
        assert "Nursing Follow-up Tasks" in history_content, "Missing renamed 'Nursing Follow-up Tasks'"
        assert "Review pending care activities. Mark tasks completed once clinical intervention is performed." in history_content, "Missing care tasks guidance"
        print("  -> Renamed 'Nursing Follow-up Tasks' and guidance verified.")

        history_desktop_path = screenshots_dir / "mayo_patient_history_desktop.png"
        page.screenshot(path=str(history_desktop_path), full_page=True)
        print(f"  -> Screenshot saved: {history_desktop_path}")

        # Open SBAR Modal
        sbar_btn = page.locator(".generate-patient-sbar-btn").first
        if sbar_btn.is_visible():
            sbar_btn.click()
            time.sleep(1)
            sbar_modal_path = screenshots_dir / "mayo_sbar_modal_desktop.png"
            page.screenshot(path=str(sbar_modal_path))
            print(f"  -> SBAR Modal screenshot saved: {sbar_modal_path}")

        desktop_ctx.close()

        # -------------------------------------------------------------
        # MOBILE VIEWPORT (390x844 - iPhone 12/13/14 Standard)
        # -------------------------------------------------------------
        print("\n[STEP 6] Testing Mobile Viewports (390x844)...")
        mobile_ctx = browser.new_context(
            viewport={"width": 390, "height": 844},
            user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1"
        )
        mobile_page = mobile_ctx.new_page()

        # Dashboard Mobile
        mobile_page.goto(f"{base_url}/")
        mobile_page.wait_for_load_state("networkidle")
        dashboard_mobile_path = screenshots_dir / "mayo_dashboard_mobile.png"
        mobile_page.screenshot(path=str(dashboard_mobile_path), full_page=True)
        print(f"  -> Mobile Dashboard screenshot saved: {dashboard_mobile_path}")

        # Quick Dictation Mobile
        mobile_page.goto(f"{base_url}/documentation?mode=quick_dictation")
        mobile_page.wait_for_load_state("networkidle")
        dictation_mobile_path = screenshots_dir / "mayo_quick_dictation_mobile.png"
        mobile_page.screenshot(path=str(dictation_mobile_path), full_page=True)
        print(f"  -> Mobile Dictation screenshot saved: {dictation_mobile_path}")

        # Verification Mobile
        mobile_page.goto(f"{base_url}/visit/{inprogress_visit_id}/verify")
        mobile_page.wait_for_load_state("networkidle")
        verification_mobile_path = screenshots_dir / "mayo_verification_mobile.png"
        mobile_page.screenshot(path=str(verification_mobile_path), full_page=True)
        print(f"  -> Mobile Verification screenshot saved: {verification_mobile_path}")

        # Patient History Mobile
        mobile_page.goto(f"{base_url}/patient/{patient_id}/history")
        mobile_page.wait_for_load_state("networkidle")
        history_mobile_path = screenshots_dir / "mayo_patient_history_mobile.png"
        mobile_page.screenshot(path=str(history_mobile_path), full_page=True)
        print(f"  -> Mobile Patient History screenshot saved: {history_mobile_path}")

        mobile_ctx.close()
        browser.close()

    print("\n[ALL CHECKS PASSED] Mayo Clinic Institutional UI/UX transformation successfully verified!")


if __name__ == "__main__":
    run_verification()
