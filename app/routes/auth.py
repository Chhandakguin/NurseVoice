import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.auth import LoginThrottle, User, UserSession
from app.routes.pages import templates
from app.security import check_origin, current_user, digest, hash_password, valid_password

router = APIRouter(include_in_schema=False)
DUMMY_HASH = hash_password(secrets.token_urlsafe(32))


def set_cookie(response, name, value, age):
    response.set_cookie(name, value, max_age=age, secure=settings.COOKIE_SECURE,
                        httponly=True, samesite="lax", path="/")


@router.get("/")
def landing(request: Request):
    return templates.TemplateResponse(request=request, name="landing.html", context={})


@router.get("/login")
def login_form(request: Request):
    token = secrets.token_urlsafe(32)
    response = templates.TemplateResponse(request=request, name="login.html",
                                          context={"login_csrf": token})
    set_cookie(response, "nv_login_csrf", token, 600)
    return response


def reserve_attempt(db, username, address, now):
    db.query(LoginThrottle).filter(LoginThrottle.expires_at <= now).delete()
    for identifier, limit in ((f"user_ip/{username}@{address}", 5), (f"ip/{address}", 30)):
        key = digest(identifier)
        stmt = insert(LoginThrottle).values(key=key, attempts=1, expires_at=now + timedelta(minutes=10))
        result = db.execute(stmt.on_conflict_do_update(index_elements=["key"],
                            set_={"attempts": LoginThrottle.attempts + 1},
                            where=LoginThrottle.attempts < limit))
        if result.rowcount != 1:
            db.rollback()
            raise HTTPException(429, "Too many login attempts. Try again later.", headers={"Retry-After": "600"})
    db.commit()


@router.post("/login")
def login(request: Request, username: str = Form(max_length=100), password: str = Form(max_length=1024),
          csrf_token: str = Form(default=""), db: Session = Depends(get_db)):
    check_origin(request)
    cookie = request.cookies.get("nv_login_csrf", "")
    if not cookie or not secrets.compare_digest(cookie.encode(), csrf_token.encode()):
        raise HTTPException(403, "Invalid sign-in form. Reload the sign-in page.")
    username = username.strip().lower()
    now = datetime.utcnow()
    reserve_attempt(db, username, request.client.host if request.client else "unknown", now)
    user = db.query(User).filter_by(username=username).one_or_none()
    valid = valid_password(user.password_hash if user else DUMMY_HASH, password)
    if not valid or not user or (user.is_demo and not settings.DEMO_MODE):
        return templates.TemplateResponse(request=request, name="login.html", status_code=401,
                                         context={"error": "Invalid username or password.", "login_csrf": csrf_token})
    db.query(LoginThrottle).filter_by(key=digest(f"user_ip/{username}@{request.client.host if request.client else 'unknown'}")).delete()
    db.query(UserSession).filter(UserSession.expires_at <= now).delete()
    old = request.cookies.get("nv_session")
    if old:
        db.query(UserSession).filter_by(token_digest=digest(old)).update({"revoked_at": now})
    token = secrets.token_urlsafe(32)
    db.add(UserSession(token_digest=digest(token), user_id=user.id, expires_at=now + timedelta(hours=settings.SESSION_HOURS)))
    db.commit()
    response = RedirectResponse("/dashboard" if user.role == "staff" else "/patient/dashboard", 303)
    set_cookie(response, "nv_session", token, settings.SESSION_HOURS * 3600)
    response.delete_cookie("nv_login_csrf", secure=settings.COOKIE_SECURE, httponly=True)
    return response


@router.post("/logout")
def logout(request: Request, user=Depends(current_user), db: Session = Depends(get_db)):
    request.state.session.revoked_at = datetime.utcnow()
    db.commit()
    response = RedirectResponse("/", 303)
    response.delete_cookie("nv_session", secure=settings.COOKIE_SECURE, httponly=True)
    return response

