"""
Phase 5 Playwright End-to-End Acceptance Test:
1. Spawns isolated ephemeral FastAPI server on free port.
2. Seeds dedicated demonstration patient with finalized and draft visits.
3. Navigates to Patient History via direct dashboard button.
4. Verifies Demographic banner, Latest Baseline vitals, and Care Tasks.
5. Tests Care Task Toggle (/api/care-tasks/{id}/toggle).
6. Tests Single-visit SBAR Handover modal and copy action.
7. Tests Longitudinal SBAR Handover modal.
8. Verifies PDF export download from finalized visit.
9. Captures screenshots in docs/screenshots/phase5_patient_history.png.
"""

import os
import sys
import time
import socket
import threading
from datetime import datetime, timezone, timedelta
from pathlib import Path
import tempfile
import fitz

# Bind startup and all sessions before importing application modules.
_temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["DATABASE_URL"] = "sqlite:///" + (Path(_temp.name) / "phase5.sqlite").as_posix()
os.environ["GEMINI_API_KEY"] = ""
os.environ["WISPR_MCP_OAUTH_TOKEN"] = ""

os.environ["DEMO_MODE"] = "false"
os.environ["COOKIE_SECURE"] = "false"

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import requests
import uvicorn
from playwright.sync_api import sync_playwright

from app.database import SessionLocal, init_db
from scripts.browser_fixture import create_browser_account, sign_in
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
    from app.main import app
    config = uvicorn.Config(app=app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    return server


def setup_phase5_test_data():
    """Seeds a patient with multiple visits and care tasks for Playwright verification."""
    init_db()
    db = SessionLocal()

    p = db.query(Patient).filter(Patient.patient_uid == "PAT-P5-DEMO").first()
    if not p:
        p = Patient(
            patient_uid="PAT-P5-DEMO",
            name="Smt. Kalyani Bannerjee",
            age=64,
            gender="Female",
            conditions=["Hypertension", "Type 2 Diabetes", "Post-Surgical Wound"],
            allergies=["Penicillin"]
        )
        db.add(p)
        db.flush()

    # Visit 1 (Finalized)
    v1 = db.query(Visit).filter(Visit.patient_id == p.id, Visit.nurse_name == "Sister Priya").first()
    if not v1:
        v1 = Visit(
            patient_id=p.id,
            nurse_name="Sister Priya",
            visit_date=datetime.now(timezone.utc),
            mode="quick_dictation",
            status="finalized",
            consent_status="not_applicable"
        )
        db.add(v1)
        db.flush()

        tx1 = Transcript(
            visit_id=v1.id,
            raw_text="BP 136 by 86 mmHg. Pulse 78 bpm. SpO2 98 percent. Temperature 37 Celsius. Fasting glucose 5.6 mmol/L. RR 16 breaths/min. Mild incision tenderness. Surgical dressing changed, clean healing incision. Amlodipine 5 mg once daily in the morning. Examine wound margin in 48 hours, Thursday morning, urgent.",
            source="synthetic_demo"
        )
        db.add(tx1)

        rec1 = ClinicalRecord(
            visit_id=v1.id,
            record_revision=1,
            verification_status="finalized",
            confirmed_by_nurse=True,
            systolic_bp=136,
            diastolic_bp=86,
            pulse=78,
            spo2=98.0,
            temperature=37,
            blood_glucose=5.6,
            glucose_context="Fasting",
            respiratory_rate=16,
            verified_vitals={key: True for key in ("blood_pressure","pulse","spo2","temperature","blood_glucose","respiratory_rate")},
            measurement_units={"bp": "mmHg", "pulse": "bpm", "spo2": "%", "temperature": "°C", "glucose": "mmol/L", "respiratory_rate": "breaths/min"},
            symptoms=[{"description": "Mild incision tenderness", "severity": "mild", "source": "patient", "verified": True}],
            procedures=[{"name": "Surgical dressing change", "notes": "Clean healing incision", "verified": True}],
            medications_administered=[],
            medication_instructions=[{"name": "Amlodipine", "dosage": "5 mg", "frequency": "Once daily", "timing_notes": "in the morning", "verified": True}],
            extraction_engine="synthetic_fixture"
        )
        db.add(rec1)

        ct1 = CareTask(
            visit_id=v1.id,
            description="Examine wound margin for healing in 48 hours",
            priority="urgent",
            due_date="Thursday morning",
            is_completed=False,
            is_verified=True,
            provenance="extracted"
        )
        db.add(ct1)

    older = Visit(patient_id=p.id, nurse_name="Demo nurse", status="finalized",
                  visit_date=v1.visit_date - timedelta(days=2))
    other = Patient(patient_uid="OTHER-SYN", name="Separate synthetic patient", age=44, gender="Female")
    db.add_all([older, other])
    db.flush()
    db.add_all([ClinicalRecord(visit_id=older.id, pulse=75, verified_vitals={"pulse": True},
                               measurement_units={"pulse": "bpm"}, confirmed_by_nurse=True,
                               verification_status="finalized", extraction_engine="synthetic_fixture"),
                Transcript(visit_id=older.id, raw_text="Pulse 75 bpm.", source="synthetic_demo"),
                Visit(patient_id=p.id, status="draft", nurse_name="Draft nurse"),
                Visit(patient_id=other.id, status="draft", nurse_name="Other patient nurse")])
    db.commit()
    patient_id = p.id
    visit_id = v1.id
    db.close()
    return patient_id, visit_id


def run_phase5_playwright_acceptance():
    port = get_free_port()
    base_url = f"http://127.0.0.1:{port}"

    print(f"[TEST SETUP] Starting ephemeral server on {base_url}...")
    server = start_server(port)

    # Wait for server to become responsive
    max_wait = 10
    start = time.time()
    while time.time() - start < max_wait:
        try:
            r = requests.get(f"{base_url}/health", timeout=1)
            if r.status_code == 200:
                print(f"[SERVER READY] Running on {base_url}")
                break
        except Exception:
            time.sleep(0.3)
    else:
        raise RuntimeError(f"Server on {base_url} failed to start in {max_wait}s")

    print("[PHASE 5 TEST SETUP] Seeding dedicated demonstration patient...")
    patient_id, visit_id = setup_phase5_test_data()
    password = create_browser_account(patient_id)
    print(f"  -> Patient #{patient_id} and Visit #{visit_id} ready.")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        context.grant_permissions(["clipboard-read", "clipboard-write"])
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        page.on("requestfailed", lambda req: errors.append(req.url.split("?")[0])
                if req.failure != "net::ERR_ABORTED" else None)
        page.on("response", lambda res: errors.append(str(res.status) + " " + res.url.split("?")[0])
                if res.status >= 400 else None)
        page.add_init_script("speechSynthesis.speak = utterance => { window.spoken = utterance.text; }")


        # 1. Open Dashboard & Navigate to History via Direct Button
        print("\n[STEP 1] Testing Dashboard Direct History Navigation...")
        sign_in(page, base_url, password)
        page.wait_for_load_state("networkidle")
        history_btn = page.locator(f"a[href='/patient/{patient_id}/history']")
        assert history_btn.count() > 0, "Direct History button not found on dashboard"
        history_btn.first.click()
        page.wait_for_load_state("networkidle")
        assert f"/patient/{patient_id}/history" in page.url
        print("  -> Direct history navigation verified.")

        # 2. Verify Baseline Vitals and Patient Banner
        print("\n[STEP 2] Verifying Demographic Banner and Latest Vitals...")
        assert "Smt. Kalyani Bannerjee" in page.content()
        assert "PAT-P5-DEMO" in page.content()
        assert "136/86" in page.content()
        assert "78" in page.content()
        assert "98.0" in page.content()
        print("  -> Baseline vitals matrix verified.")

        assert "Other patient nurse" not in page.locator("body").inner_text()
        assert page.locator(".generate-visit-sbar-btn").count() == 2
        draft = page.locator('a[href*="documentation?visit_id="]').first
        draft.click()
        assert page.locator("#sessionPatientSelect").is_disabled()
        page.go_back()
        page.locator(".toggle-details-btn").last.click()
        assert page.locator(".visit-details-drawer").last.is_visible()
        # 3. Test Care Task Toggle
        print("\n[STEP 3] Testing Care Task Toggle Asynchronous Update...")
        task_toggle = page.locator(".task-toggle-btn").first
        assert task_toggle.is_visible()
        task_toggle.click()
        time.sleep(1)
        assert "Completed" in task_toggle.inner_text()
        print("  -> Care task successfully toggled to completed.")

        assert "0 active" in page.locator("#activeTasks").inner_text()
        page.reload()
        assert "Completed" in page.locator(".task-toggle-btn").first.inner_text()
        # 4. Test Single-Visit SBAR Handover Modal
        print("\n[STEP 4] Testing Single-Visit SBAR Handover Modal...")
        visit_sbar_btn = page.locator(f"button.generate-visit-sbar-btn[data-visit-id='{visit_id}']")
        assert visit_sbar_btn.is_visible()
        visit_sbar_btn.click()
        time.sleep(1)

        modal = page.locator("#sbarModal")
        assert modal.is_visible()
        modal_content = modal.inner_text()
        assert "Situation" in modal_content
        assert "Background" in modal_content
        assert "Assessment" in modal_content
        assert "Recommendation" in modal_content
        assert "Objective nursing synthesis only" in modal_content
        print("  -> SBAR Handover content and mandatory disclaimer confirmed.")

        # Test SBAR Copy
        copy_btn = page.locator("#copySbarBtn")
        assert copy_btn.is_visible()
        copy_btn.click()
        time.sleep(0.5)

        clipboard = page.evaluate("navigator.clipboard.readText()")
        assert "5.6 mmol/L" in clipboard and "Examine wound margin" in clipboard
        page.locator("#listenSbarBtn").click()
        assert "5.6 mmol/L" in page.evaluate("window.spoken")
        assert "Examine wound margin" in page.evaluate("window.spoken")
        # Close modal
        close_btn = modal.locator("button.btn-close")
        close_btn.click()
        time.sleep(0.5)

        # 5. Test Longitudinal SBAR Handover
        print("\n[STEP 5] Testing Longitudinal SBAR Handover Modal...")
        long_sbar_btn = page.locator(".generate-patient-sbar-btn")
        assert long_sbar_btn.is_visible()
        long_sbar_btn.click()
        time.sleep(1)
        assert modal.is_visible()
        assert "Longitudinal" in page.locator("#sbarModalTitle").inner_text()
        modal.locator("button.btn-close").click()
        time.sleep(0.5)
        print("  -> Longitudinal SBAR handover generated and displayed.")

        # 6. Test PDF Export
        print("\n[STEP 6] Testing PDF Export Direct Download...")
        with page.expect_download() as download_info:
            pdf_link = page.locator(f"a[href='/api/visits/{visit_id}/pdf']").first
            pdf_link.click()
        download = download_info.value
        assert "pdf" in download.suggested_filename.lower()
        pdf_path = str(Path(_temp.name) / "clinical_visit_summary.pdf")
        download.save_as(pdf_path)
        print(f"  -> Official clinical PDF successfully exported and saved to {pdf_path}.")

        # 7. Capture Screenshot
        screenshot_path = "docs/screenshots/phase5_patient_history.png"
        page.screenshot(path=screenshot_path, full_page=True)
        print(f"\n[STEP 7] Captured Phase 5 History & Handover Workspace screenshot: {screenshot_path}")

        with fitz.open(pdf_path) as document:
            content = " ".join(page.get_text() for page in document)
            assert "Amlodipine" in content and "mmol/L" in content and "°C" in content
        page.set_viewport_size({"width": 390, "height": 844})
        overflow = page.evaluate("""() => [...document.querySelectorAll('body *')]
            .filter(el => el.getBoundingClientRect().right > innerWidth + 1)
            .slice(0, 12).map(el => [el.tagName,el.className])""")
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), overflow
        page.screenshot(path="docs/screenshots/phase5_patient_history_mobile.png", full_page=True)
        assert not errors, errors
        browser.close()
    server.should_exit = True

    print("\n[SUCCESS] Phase 5 Playwright End-to-End Acceptance Test PASSED completely!")


if __name__ == "__main__":
    run_phase5_playwright_acceptance()
