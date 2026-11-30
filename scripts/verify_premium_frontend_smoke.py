"""Focused Playwright browser smoke test for NurseVoice frontend acceptance.

Verifies:
1. Landing page desktop (1440x900) and mobile (390x844).
2. Navigation and CTA functionality.
3. Staff login and dashboard redirect.
4. Patient login and portal redirect.
5. Reduced-motion behavior.
6. Browser console errors.
7. Captures updated screenshots in docs/screenshots/.
"""

import os
import sys
import time
import socket
import tempfile
import subprocess
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT_DIR = Path(__file__).resolve().parent.parent
SCREENSHOTS_DIR = ROOT_DIR / "docs" / "screenshots"
SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)


def get_free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def main():
    print("[1/5] Setting up isolated database and provisioning demo accounts...")
    temp_dir = tempfile.TemporaryDirectory()
    db_path = Path(temp_dir.name) / "smoke.db"
    db_url = f"sqlite:///{db_path}"

    env = os.environ.copy()
    env["DATABASE_URL"] = db_url
    env["SECRET_KEY"] = "smoke-test-secret-key-32-chars-long-123456"
    env["DEMO_MODE"] = "true"
    env["PYTHONPATH"] = str(ROOT_DIR)

    # App startup handles provision_demo automatically when DEMO_MODE is true and DB is empty.
    print("Database configured with DEMO_MODE=true.")

    port = get_free_port()
    print(f"[2/5] Starting ephemeral Uvicorn server on port {port}...")
    server_proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ],
        cwd=str(ROOT_DIR),
        env=env,
    )

    base_url = f"http://127.0.0.1:{port}"
    max_wait = 15
    start_time = time.time()
    ready = False

    while time.time() - start_time < max_wait:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                ready = True
                break
        except OSError:
            time.sleep(0.3)

    if not ready:
        server_proc.kill()
        print("Server failed to start in time.")
        sys.exit(1)

    print("Server ready. Starting Playwright browser tests...")

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)

            # --- TEST 1: Landing Page Desktop (1440x900) ---
            print("\n[Test 1] Testing Landing Page Desktop (1440x900)...")
            context = browser.new_context(viewport={"width": 1440, "height": 900})
            page = context.new_page()

            console_errors = []
            page.on("pageerror", lambda err: console_errors.append(f"PageError: {err}"))
            page.on(
                "console",
                lambda msg: console_errors.append(f"ConsoleError: {msg.text}")
                if msg.type == "error"
                else None,
            )

            page.goto(f"{base_url}/", wait_until="networkidle")
            time.sleep(1)

            # Assert key landing components
            assert "NurseVoice" in page.title()
            assert page.locator("h1").is_visible()
            assert page.locator("#heroVantaCanvas").is_visible()
            assert page.locator(".nv-3d-stage").is_visible()
            assert page.locator(".nv-proof-bar").is_visible()

            # Check CTA links
            staff_cta = page.locator("a[href='/login']").first
            assert staff_cta.is_visible()

            # Take desktop screenshot
            desktop_shot = SCREENSHOTS_DIR / "landing_desktop.png"
            page.screenshot(path=str(desktop_shot), full_page=False)
            print(f"Captured: {desktop_shot.name}")

            # Verify zero console errors
            assert len(console_errors) == 0, f"Errors on landing desktop: {console_errors}"
            print("Landing desktop passed with zero console errors.")
            context.close()

            # --- TEST 2: Landing Page Mobile (390x844) ---
            print("\n[Test 2] Testing Landing Page Mobile (390x844)...")
            context_mob = browser.new_context(
                viewport={"width": 390, "height": 844},
                user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15",
                is_mobile=True,
                has_touch=True,
            )
            page_mob = context_mob.new_page()
            mob_errors = []
            page_mob.on("pageerror", lambda err: mob_errors.append(f"PageError: {err}"))
            page_mob.on(
                "console",
                lambda msg: mob_errors.append(f"ConsoleError: {msg.text}")
                if msg.type == "error"
                else None,
            )

            page_mob.goto(f"{base_url}/", wait_until="networkidle")
            time.sleep(1)

            # On mobile, Vanta canvas should be safely hidden/suppressed
            vanta_elem = page_mob.locator("#heroVantaCanvas")
            # CSS display should be none or visibility hidden per mobile rules
            assert vanta_elem.evaluate("el => getComputedStyle(el).display") == "none"

            mobile_shot = SCREENSHOTS_DIR / "landing_mobile.png"
            page_mob.screenshot(path=str(mobile_shot), full_page=False)
            print(f"Captured: {mobile_shot.name}")

            assert len(mob_errors) == 0, f"Errors on landing mobile: {mob_errors}"
            print("Landing mobile passed with canvas properly suppressed and zero errors.")
            context_mob.close()

            # --- TEST 3: Reduced-Motion Behavior ---
            print("\n[Test 3] Testing Reduced-Motion Emulation...")
            context_rm = browser.new_context(
                viewport={"width": 1440, "height": 900},
                reduced_motion="reduce",
            )
            page_rm = context_rm.new_page()
            rm_errors = []
            page_rm.on("pageerror", lambda err: rm_errors.append(f"PageError: {err}"))
            page_rm.on(
                "console",
                lambda msg: rm_errors.append(f"ConsoleError: {msg.text}")
                if msg.type == "error"
                else None,
            )

            page_rm.goto(f"{base_url}/", wait_until="networkidle")
            time.sleep(0.5)

            # Vanta canvas should be display: none under reduced motion
            vanta_rm = page_rm.locator("#heroVantaCanvas")
            assert vanta_rm.evaluate("el => getComputedStyle(el).display") == "none"
            assert len(rm_errors) == 0, f"Errors under reduced-motion: {rm_errors}"
            print("Reduced-motion passed: motion canvas disabled, zero errors.")
            context_rm.close()

            # --- TEST 4: Login Page & Staff Login Redirect ---
            print("\n[Test 4] Testing Login Page & Staff Login Redirect...")
            context_auth = browser.new_context(viewport={"width": 1440, "height": 900})
            page_auth = context_auth.new_page()
            auth_errors = []
            page_auth.on("pageerror", lambda err: auth_errors.append(f"PageError: {err}"))
            page_auth.on(
                "console",
                lambda msg: auth_errors.append(f"ConsoleError: {msg.text}")
                if msg.type == "error"
                else None,
            )

            page_auth.goto(f"{base_url}/login", wait_until="networkidle")
            time.sleep(0.5)

            # Verify dual-panel card
            assert page_auth.locator("h1:has-text('Sign in to Workspace')").is_visible()
            assert page_auth.locator("input[name='csrf_token']").count() == 1
            csrf_token_val = page_auth.locator("input[name='csrf_token']").get_attribute("value")
            assert csrf_token_val and len(csrf_token_val) > 10

            # Capture login screenshot
            login_shot = SCREENSHOTS_DIR / "login_desktop.png"
            page_auth.screenshot(path=str(login_shot), full_page=False)
            print(f"Captured: {login_shot.name}")

            # Test demo quick fill button
            nurse_btn = page_auth.locator("button:has-text('Explore as Nurse')")
            assert nurse_btn.is_visible()
            nurse_btn.click()

            username_val = page_auth.locator("#usernameInput").input_value()
            password_val = page_auth.locator("#passwordInput").input_value()
            assert username_val == "nurse.one"
            assert password_val == "NurseVoice-demo-only!"

            # Submit login
            page_auth.locator("#submitLoginBtn").click()
            page_auth.wait_for_url(f"{base_url}/dashboard", timeout=5000)
            assert "/dashboard" in page_auth.url
            print("Staff login succeeded and redirected to /dashboard.")
            context_auth.close()

            # --- TEST 5: Patient Login & Portal Redirect ---
            print("\n[Test 5] Testing Patient Login & Portal Redirect...")
            context_patient = browser.new_context(viewport={"width": 1440, "height": 900})
            page_patient = context_patient.new_page()
            pat_errors = []
            page_patient.on("pageerror", lambda err: pat_errors.append(f"PageError: {err}"))
            page_patient.on(
                "console",
                lambda msg: pat_errors.append(f"ConsoleError: {msg.text}")
                if msg.type == "error"
                else None,
            )

            page_patient.goto(f"{base_url}/login", wait_until="networkidle")
            time.sleep(0.5)

            # Click patient demo button
            pat_btn = page_patient.locator("button:has-text('Explore as Patient')")
            assert pat_btn.is_visible()
            pat_btn.click()

            page_patient.locator("#submitLoginBtn").click()
            page_patient.wait_for_url(f"{base_url}/patient/dashboard", timeout=5000)
            assert "/patient/dashboard" in page_patient.url
            print("Patient login succeeded and redirected to /patient/dashboard.")

            time.sleep(1)
            # Verify patient dashboard presentation
            assert page_patient.locator(".nv-badge:has-text('Patient Portal')").is_visible()

            # Capture patient dashboard desktop & mobile
            pat_shot = SCREENSHOTS_DIR / "patient_portal_desktop.png"
            page_patient.screenshot(path=str(pat_shot), full_page=False)
            print(f"Captured: {pat_shot.name}")

            # Mobile view of patient dashboard
            page_patient.set_viewport_size({"width": 390, "height": 844})
            time.sleep(0.5)
            pat_mob_shot = SCREENSHOTS_DIR / "patient_portal_mobile.png"
            page_patient.screenshot(path=str(pat_mob_shot), full_page=False)
            print(f"Captured: {pat_mob_shot.name}")

            assert len(pat_errors) == 0, f"Errors in patient portal: {pat_errors}"
            context_patient.close()

            browser.close()

        print("\nAll 5 focused frontend smoke tests PASSED successfully!")

    finally:
        server_proc.terminate()
        try:
            server_proc.wait(timeout=5)
        except Exception:
            server_proc.kill()
        time.sleep(1)
        try:
            temp_dir.cleanup()
        except Exception as e:
            print(f"Warning: temp_dir cleanup error: {e}")


if __name__ == "__main__":
    main()
