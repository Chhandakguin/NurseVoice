"""Synthetic fixture identity for the isolated browser verification scripts."""
import secrets

from app.database import SessionLocal
from app.models import PatientAssignment, User
from app.security import hash_password


def create_browser_account(patient_id):
    password = secrets.token_urlsafe(32)
    with SessionLocal.begin() as db:
        user = User(username="browser.fixture", display_name="Fixture Nurse", role="staff",
                    password_hash=hash_password(password))
        db.add(user)
        db.flush()
        db.add(PatientAssignment(user_id=user.id, patient_id=patient_id))
    return password


def sign_in(page, base_url, password):
    page.goto(f"{base_url}/login")
    form = page.locator("form[action='/login']")
    form.locator("[name=username]").fill("browser.fixture")
    form.locator("[name=password]").fill(password)
    form.locator("button[type=submit]").click()
    page.wait_for_url(f"{base_url}/dashboard", timeout=10000)
