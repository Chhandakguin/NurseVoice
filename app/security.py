"""Server-side sessions, browser CSRF and clinical resource dependencies."""
import hashlib
import hmac
import secrets
from datetime import datetime

from argon2 import PasswordHasher, Type
from argon2.exceptions import VerificationError
from fastapi import Depends, HTTPException, Request
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import AuditLog, Patient, PatientAssignment, User, UserSession, Visit

hasher = PasswordHasher(type=Type.ID)


def hash_password(password):
    return hasher.hash(password)


def valid_password(encoded, password):
    try:
        return hasher.verify(encoded, password)
    except VerificationError:
        return False


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def session_csrf(token):
    return hmac.new(token.encode(), b"NurseVoice form csrf", hashlib.sha256).hexdigest()


def check_origin(request):
    origin = request.headers.get("origin")
    if origin:
        base = str(request.base_url).rstrip("/")
        trusted = {base}
        for t in settings.TRUSTED_ORIGINS:
            cleaned = str(t).strip().rstrip("/")
            if cleaned:
                trusted.add(cleaned)
        if origin not in trusted:
            raise HTTPException(403, "Invalid request origin.")
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Cross-site submission denied.")


async def current_user(request: Request, db: Session = Depends(get_db)):
    token = request.cookies.get("nv_session", "")
    session = db.get(UserSession, digest(token)) if token else None
    user = None
    if session and not session.revoked_at and session.expires_at > datetime.utcnow():
        user = db.get(User, session.user_id)
    if not user or (user.is_demo and not settings.DEMO_MODE):
        if request.method == "GET" and not request.url.path.startswith("/api/"):
            raise HTTPException(303, headers={"Location": "/login"})
        raise HTTPException(401, "Sign in required.")
    request.state.user = user
    request.state.csrf_token = session_csrf(token)
    request.state.session = session
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        check_origin(request)
        supplied = request.headers.get("x-csrf-token", "")
        if not supplied and request.url.path == "/logout":
            supplied = (await request.form()).get("csrf_token", "")
        if not isinstance(supplied, str) or not secrets.compare_digest(
                supplied.encode(), request.state.csrf_token.encode()):
            raise HTTPException(403, "Invalid CSRF token.")
    return user


def staff(user=Depends(current_user), db: Session = Depends(get_db)):
    if user.role != "staff":
        raise HTTPException(403, "Clinical staff access required.")
    db.info["authenticated_staff"] = (user.id, user.display_name)
    return user


def portal_user(user=Depends(current_user)):
    if user.role != "patient":
        raise HTTPException(403, "Patient access required.")
    return user


@event.listens_for(Session, "before_flush")
def attribute_new_events(db, flush_context, instances):
    identity = db.info.get("authenticated_staff")
    if identity:
        for row in db.new:
            if isinstance(row, AuditLog):
                row.actor_user_id, row.actor = identity


def assigned_patients(db, user):
    return db.query(Patient).join(PatientAssignment).filter(PatientAssignment.user_id == user.id)


def assigned_visits(db, user):
    return db.query(Visit).join(PatientAssignment, PatientAssignment.patient_id == Visit.patient_id).filter(
        PatientAssignment.user_id == user.id)


def require_patient(db, user, patient_id):
    patient = assigned_patients(db, user).filter(Patient.id == patient_id).first()
    if patient is None:
        raise HTTPException(404, "Patient not found.")
    return patient


def require_visit(db, user, visit_id):
    visit = assigned_visits(db, user).filter(Visit.id == visit_id).first()
    if visit is None:
        raise HTTPException(404, "Visit not found.")
    return visit


def clinical_scope(request: Request, db: Session = Depends(get_db), user=Depends(staff)):
    for key, check in (("patient_id", require_patient), ("visit_id", require_visit)):
        value = request.path_params.get(key, request.query_params.get(key))
        if value is not None:
            try:
                resource_id = int(value)
            except ValueError:
                raise HTTPException(422, "Invalid resource identifier.")
            check(db, user, resource_id)

