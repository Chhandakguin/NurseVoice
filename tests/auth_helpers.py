"""Real form authentication shared by isolated application tests."""
from functools import lru_cache
from html.parser import HTMLParser

from app.models import Patient
from app.models.auth import PatientAssignment, User
from app.security import hash_password

TEST_PASSWORD = "isolated-test-password"


class CSRFParser(HTMLParser):
    def __init__(self, selector):
        super().__init__()
        self.selector = selector
        self.value = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "input" and self.selector == "form" and attrs.get("name") == "csrf_token":
            self.value = attrs["value"]
        if tag == "meta" and self.selector == "meta" and attrs.get("name") == "csrf-token":
            self.value = attrs["content"]


def csrf(html, selector):
    parser = CSRFParser(selector)
    parser.feed(html)
    assert parser.value, f"Missing {selector} CSRF token"
    return parser.value


@lru_cache(maxsize=1)
def fixture_hash():
    return hash_password(TEST_PASSWORD)


def make_user(db, username, role="staff", patient=None):
    user = User(username=username, display_name=username.title(), role=role,
                password_hash=fixture_hash(), patient_id=patient.id if patient else None)
    db.add(user)
    db.flush()
    return user


def assign(db, user, patient):
    db.add(PatientAssignment(user_id=user.id, patient_id=patient.id))


def assign_regression_patient(db, patient):
    user = db.query(User).filter_by(username="regression.nurse").first()
    if not user:
        user = make_user(db, "regression.nurse")
    exists = db.query(PatientAssignment).filter_by(user_id=user.id, patient_id=patient.id).first()
    if not exists:
        assign(db, user, patient)
        db.flush()


def submit_login(client, username, password=TEST_PASSWORD):
    form = client.get("/login")
    assert form.status_code == 200
    return client.post("/login", data={"username": username, "password": password,
                       "csrf_token": csrf(form.text, "form")}, follow_redirects=False)


def login(client, username):
    response = submit_login(client, username)
    assert response.status_code == 303
    dashboard = client.get(response.headers["location"])
    assert dashboard.status_code == 200
    client.headers["X-CSRF-Token"] = csrf(dashboard.text, "meta")


def authenticate_clinical_fixture(client, db):
    user = db.query(User).filter_by(username="regression.nurse").first()
    if not user:
        user = make_user(db, "regression.nurse")
    existing_assignments = {a.patient_id for a in db.query(PatientAssignment).filter_by(user_id=user.id).all()}
    for patient in db.query(Patient).all():
        if patient.id not in existing_assignments:
            assign(db, user, patient)
    db.commit()
    login(client, user.username)
