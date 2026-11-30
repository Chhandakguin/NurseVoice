"""
Playwright End-to-End Acceptance Test for Phase 4 Remediation.

Automates the exact clinical workflow reported in manual browser failures:
1. Ingests test transcript:
   'Aaj patient ka BP 138 by 86 mmHg hai. Pulse 82 bpm hai. SpO2 97 percent hai. 
    Temperature 98.4 Fahrenheit hai. Patient reports mild foot pain. Dressing completed. 
    Dressing check tomorrow morning.'
2. Validates Clinical Record Review page:
   - SpO2 displays '%' (NOT 'Unit unspecified').
   - Mild foot pain is displayed.
   - Completed dressing procedure is displayed.
   - No surgical wound inspection is invented.
   - Header is 'Clinical Record Review' and engine is 'Offline Demo Mode'.
   - Footer has NO 'API Schema' link.
3. Validates Clinical Verification Workspace:
   - Tests conversational correction 'Change pulse to 78'.
   - Verifies diff preview: '82 to 78 bpm'.
   - Confirms & applies correction -> verifies revision increments to 2 and pulse updates to 78.
   - Verifies individual vital confirmation persistence across page reloads.
   - Verifies finalization blocking on unverified/unacknowledged states.
   - Finalizes visit and verifies redirection to patient history.
   - Captures screenshot: docs/screenshots/verification_workspace_fixed.png.
"""

import os
import sys
import time
import socket
import threading
from pathlib import Path
import tempfile

_temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["DATABASE_URL"] = "sqlite:///" + (Path(_temp.name) / "phase4.sqlite").as_posix()
os.environ["GEMINI_API_KEY"] = ""
os.environ["WISPR_MCP_OAUTH_TOKEN"] = ""

os.environ["DEMO_MODE"] = "false"
os.environ["COOKIE_SECURE"] = "false"

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import uvicorn
from playwright.sync_api import sync_playwright

from app.database import SessionLocal, Base, engine, init_db
from scripts.browser_fixture import create_browser_account, sign_in
from app.models.patient import Patient
from app.models.visit import Visit
from app.models.transcript import Transcript
from app.models.clinical_record import ClinicalRecord
from app.services.extraction_manager import process_clinical_extraction
import app.services.extraction_manager as extraction_manager


def get_free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return port


def run_e2e_playwright():
    init_db()
    extraction_manager.extract_with_gemini = lambda raw_text, patient_context=None: None
    port = get_free_port()
    base_url = f"http://127.0.0.1:{port}"

    # Setup database with test patient and visit
    db = SessionLocal()
    patient = db.query(Patient).filter(Patient.patient_uid == "PLAYWRIGHT-TEST-PAT").first()
    if not patient:
        patient = Patient(
            patient_uid="PLAYWRIGHT-TEST-PAT",
            name="Ananya Roy",
            age=62,
            gender="Female",
            conditions=["Type 2 Diabetes", "Post-op Recovery"],
            allergies=["Penicillin"]
        )
        db.add(patient)
        db.commit()
        db.refresh(patient)

    visit = Visit(
        patient_id=patient.id,
        nurse_name="Sister Anjali",
        mode="quick_dictation",
        consent_status="not_applicable",
        status="draft"
    )
    db.add(visit)
    db.commit()
    db.refresh(visit)

    transcript_text = (
        "Aaj patient ka BP 138 by 86 mmHg hai. Pulse 82 bpm hai. SpO2 97 percent hai. "
        "Temperature 98.4 Fahrenheit hai. Patient reports mild foot pain. Dressing completed. "
        "Dressing check tomorrow morning."
    )
    tx = Transcript(visit_id=visit.id, raw_text=transcript_text, source="synthetic_demo")
    db.add(tx)
    db.commit()

    # Extract record
    rec = process_clinical_extraction(visit.id, db)
    db.commit()

    visit_id = visit.id
    patient_id = patient.id
    rec_id = rec.id
    db.close()

    print(f"[TEST SETUP] Visit #{visit_id} created for Patient #{patient_id} with extracted record #{rec_id}.")

    password = create_browser_account(patient_id)

    # Start Uvicorn in background thread
    config = uvicorn.Config("app.main:app", host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    server_thread = threading.Thread(target=server.run, daemon=True)
    server_thread.start()

    # Wait for server to start
    for _ in range(30):
        try:
            s = socket.create_connection(('127.0.0.1', port), timeout=0.5)
            s.close()
            break
        except (ConnectionRefusedError, socket.timeout):
            time.sleep(0.1)

    print(f"[SERVER READY] Running on {base_url}")

    os.makedirs("docs/screenshots", exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        page = context.new_page()
        sign_in(page, base_url, password)
        console_errors = []
        failed_requests = []
        page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
        page.on("requestfailed", lambda request: failed_requests.append(f"{request.method} {request.url} :: {request.failure}"))

        # Handle dialogs automatically
        dialog_messages = []
        page.on("dialog", lambda dialog: (dialog_messages.append(dialog.message), dialog.accept("Unavailable during this visit") if dialog.type == "prompt" else dialog.accept()))

        # =====================================================================
        # Step 1: Verify Extraction Review Page
        # =====================================================================
        print("[STEP 1] Navigating to Extraction Review page...")
        page.goto(f"{base_url}/visit/{visit_id}/extraction", wait_until="networkidle")

        # 1. Header
        header_text = page.locator("h1").inner_text()
        assert "Clinical Record Review" in header_text, f"Unexpected header: {header_text}"

        # 2. Engine
        page_content = page.content()
        assert "Offline Demo Mode" in page_content, "Missing 'Offline Demo Mode' engine label"

        # 3. Footer: NO API Schema link
        footer_text = page.locator("footer").inner_text()
        assert "API Schema" not in footer_text, f"API Schema link still in footer: {footer_text}"

        # 4. SpO2 unit
        spo2_card_text = page.locator("div.p-3:has-text('Oxygen Saturation')").inner_text()
        assert "%" in spo2_card_text, f"SpO2 missing '%' unit: {spo2_card_text}"
        assert "Unit unspecified" not in spo2_card_text, "SpO2 incorrectly marked 'Unit unspecified'"

        # 5. Symptoms: Mild foot pain
        assert "Mild Foot pain" in page_content or "foot pain" in page_content.lower(), "Mild foot pain missing from review"

        # 6. Completed dressing procedure
        assert "Wound Dressing Change" in page_content, "Wound Dressing Change missing from procedures"

        # 7. No surgical wound observation
        assert "Surgical wound site inspected during visit" not in page_content, "Invented surgical wound observation found!"

        print("  -> Extraction review assertions passed.")

        # =====================================================================
        # Step 2: Verify Clinical Verification Workspace
        # =====================================================================
        print("[STEP 2] Navigating to Clinical Verification Workspace...")
        page.goto(f"{base_url}/visit/{visit_id}/verify", wait_until="networkidle")

        # Check revision badge
        rev_badge = page.locator("#recordRevisionBadge").inner_text()
        assert "Rev #1" in rev_badge, f"Initial revision expected Rev #1, got: {rev_badge}"

        # Check initial pulse
        initial_pulse = page.locator("#displayPulse").inner_text().strip()
        assert initial_pulse == "82", f"Expected initial pulse 82, got: {initial_pulse}"

        correction_evidence_block = page.locator("text=Original Evidence:")
        assert correction_evidence_block.count() >= 1, "Original evidence block missing"

        # =====================================================================
        # Step 3: Test Conversational Voice/Text Correction Flow
        # =====================================================================
        print("[STEP 3] Testing correction: 'Change pulse to 78'...")
        correction_input = page.locator("#correctionTextInput")
        correction_input.fill("Change pulse to 78")

        # Click Preview Change
        page.locator("#previewCorrectionBtn").click()
        page.wait_for_selector("#correctionPreviewBox:not(.d-none)", timeout=5000)

        preview_exp = page.locator("#previewExplanationText").inner_text()
        print(f"  -> Preview received: '{preview_exp}'")
        assert "78 bpm" in preview_exp, f"Unexpected preview diff: {preview_exp}"

        # Confirm & Apply Change
        page.locator("#applyCorrectionBtn").click()

        # Wait for reload and verify updated pulse & revision
        page.wait_for_function(
            "() => document.getElementById('displayPulse') && document.getElementById('displayPulse').innerText.trim() === '78'",
            timeout=8000
        )
        updated_pulse = page.locator("#displayPulse").inner_text().strip()
        updated_rev = page.locator("#recordRevisionBadge").inner_text().strip()
        assert updated_pulse == "78", f"Pulse not updated! Still: {updated_pulse}"
        assert "Rev #2" in updated_rev, f"Revision not incremented! Still: {updated_rev}"
        verify_page_content = page.content()
        assert "Original Evidence:" in verify_page_content, "Original evidence not displayed after correction"
        assert "Nurse Correction:" in verify_page_content, "Correction evidence not displayed after correction"
        print("  -> Pulse successfully updated to 78 and revision incremented to Rev #2.")

        # =====================================================================
        # Step 4: Individual Vital Verification & Persistence
        # =====================================================================
        print("[STEP 4] Verifying individual vitals...")
        pulse_verify_btn = page.locator("button.verify-item-btn[data-key='pulse']")
        pulse_verify_btn.click()
        page.wait_for_function(
            "() => document.querySelector(\"button.verify-item-btn[data-key='pulse']\").disabled === true",
            timeout=5000
        )
        assert pulse_verify_btn.is_disabled(), "Pulse verify button should be disabled after confirmation"

        # Reload page to assert persistence
        page.reload(wait_until="networkidle")
        pulse_btn_reloaded = page.locator("button.verify-item-btn[data-key='pulse']")
        assert pulse_btn_reloaded.is_disabled(), "Pulse verification did not persist after page reload!"
        print("  -> Pulse verification persisted across reload.")

        # Not Measured flow with persistence and disabled verify state
        nm_button = page.locator(".not-measured-btn[data-field='blood_glucose']")
        assert nm_button.is_visible()
        dialog_messages.clear()
        nm_button.click()
        page.wait_for_load_state("networkidle")
        assert any("not measuring blood_glucose" in message.lower() for message in dialog_messages), "Not Measured rationale prompt did not appear"
        assert "Not Measured" in page.locator("#displayGlucose").inner_text(), "Blood glucose did not persist as Not Measured"

        # =====================================================================
        # Step 5: Finalization Gateway Enforcement
        # =====================================================================
        print("[STEP 5] Testing premature finalization blocking...")
        finalize_btn = page.locator("#finalizeVisitBtn")
        assert finalize_btn.is_disabled(), "Finalize button should be disabled when record is unverified!"

        # Acknowledge any remaining review flags
        ack_btns = page.locator(".ack-btn").all()
        for ab in ack_btns:
            ab.click()
            time.sleep(0.2)

        # Confirm all remaining values via bulk verify
        page.locator("#verifyAllBtn").click()
        page.wait_for_function(
            "() => document.getElementById('finalizeVisitBtn') && document.getElementById('finalizeVisitBtn').disabled === false",
            timeout=5000
        )
        assert not finalize_btn.is_disabled(), "Finalize button should now be enabled"

        # Capture Screenshot
        screenshot_path = "docs/screenshots/verification_workspace_fixed.png"
        page.screenshot(path=screenshot_path, full_page=True)
        print(f"  -> Captured verification workspace screenshot: {screenshot_path}")

        # Finalize Visit
        print("[STEP 6] Finalizing visit documentation...")
        finalize_btn.click()

        # Should redirect to patient history
        page.wait_for_url(f"**/patient/{patient_id}/history**", timeout=8000)
        current_url = page.url
        print(f"  -> Successfully redirected to: {current_url}")
        assert f"/patient/{patient_id}/history" in current_url, f"Incorrect redirection: {current_url}"
        assert not console_errors, f"Console errors found: {console_errors}"
        filtered_failed_requests = [
            entry for entry in failed_requests
            if not any(token in entry for token in ["/verify-all", "/finalize"])
        ]
        assert not filtered_failed_requests, f"Failed network requests found: {filtered_failed_requests}"

        browser.close()

    server.should_exit = True
    print("\n[SUCCESS] Playwright End-to-End Acceptance Test PASSED completely!")


if __name__ == "__main__":
    run_e2e_playwright()
