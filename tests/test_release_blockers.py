"""
Focused regression tests for final pre-submission release blocker fixes:
1. Explicit trusted full origins and rejection of untrusted origins.
2. Clickjacking protection response headers (X-Frame-Options: DENY, CSP: frame-ancestors 'none').
3. Composite username/IP login throttling across distinct client IP addresses.
4. Missing Wispr credentials handling.
5. Successful OAuth refresh and safe persistence.
6. Credential persistence failure handling.
"""

import json
import os
import tempfile
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.testclient import TestClient

from app.config import settings
from app.database import Base
from app.main import app
from app.models.auth import LoginThrottle
from app.routes.auth import reserve_attempt
from app.security import check_origin, digest
from app.services.wispr_service import (
    _resolve_credential_paths,
    _safe_write_token,
    get_active_wispr_token,
    get_wispr_connection_status,
)


@pytest.fixture
def isolated_db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    TestingSession = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


# -----------------------------------------------------------------------------
# 1. Reverse-Proxy CSRF: Explicit Full Origin Validation
# -----------------------------------------------------------------------------
def test_origin_validation_explicit_full_origins_and_rejection():
    """Verify strict origin validation: matches exact scheme/host/port and rejects mismatch."""
    with patch.object(settings, "TRUSTED_ORIGINS", ["https://nursevoice.health.org:8443", "https://proxy.internal"]):
        class RequestMatchBase:
            base_url = "http://127.0.0.1:8000/"
            headers = {"origin": "http://127.0.0.1:8000"}

        # Local match against base_url
        check_origin(RequestMatchBase())

        class RequestMatchTrusted:
            base_url = "http://127.0.0.1:8000/"
            headers = {"origin": "https://nursevoice.health.org:8443"}

        # Match against trusted reverse-proxy origin
        check_origin(RequestMatchTrusted())

        class RequestUntrusted:
            base_url = "http://127.0.0.1:8000/"
            headers = {"origin": "https://attacker.evil.com"}

        with pytest.raises(HTTPException) as exc_info:
            check_origin(RequestUntrusted())
        assert exc_info.value.status_code == 403
        assert "Invalid request origin" in exc_info.value.detail

        # Scheme mismatch check (http vs https on same host/port)
        class RequestSchemeMismatch:
            base_url = "http://127.0.0.1:8000/"
            headers = {"origin": "http://nursevoice.health.org:8443"}

        with pytest.raises(HTTPException) as exc_scheme:
            check_origin(RequestSchemeMismatch())
        assert exc_scheme.value.status_code == 403


# -----------------------------------------------------------------------------
# 2. Clickjacking Response Headers
# -----------------------------------------------------------------------------
def test_clickjacking_response_headers():
    """Verify X-Frame-Options: DENY and Content-Security-Policy: frame-ancestors 'none' on HTTP responses."""
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.headers.get("x-frame-options") == "DENY"
    assert response.headers.get("content-security-policy") == "frame-ancestors 'none'"
    assert "no-store" in response.headers.get("cache-control", "")


# -----------------------------------------------------------------------------
# 3. Composite Username/IP Login Throttling
# -----------------------------------------------------------------------------
def test_composite_username_ip_throttling(isolated_db):
    """Verify that an attacker on IP A cannot lock out a known username from IP B."""
    now = datetime.utcnow()
    username = "victim.nurse"
    attacker_ip = "198.51.100.1"
    legitimate_ip = "203.0.113.50"

    # Attacker exceeds limit on attacker_ip (5 attempts)
    for _ in range(5):
        reserve_attempt(isolated_db, username, attacker_ip, now)

    # 6th attempt by attacker from same IP is throttled
    with pytest.raises(HTTPException) as exc_attacker:
        reserve_attempt(isolated_db, username, attacker_ip, now)
    assert exc_attacker.value.status_code == 429

    # Legitimate user logging in from legitimate_ip is NOT locked out
    reserve_attempt(isolated_db, username, legitimate_ip, now)
    row = isolated_db.query(LoginThrottle).filter_by(
        key=digest(f"user_ip/{username}@{legitimate_ip}")
    ).first()
    assert row is not None
    assert row.attempts == 1


# -----------------------------------------------------------------------------
# 4. Missing Wispr Credentials
# -----------------------------------------------------------------------------
def test_missing_wispr_credentials_clean_handling(tmp_path):
    """Verify that completely missing Wispr credentials return clean unconfigured status."""
    with patch.object(settings, "WISPR_MCP_OAUTH_TOKEN", None), \
         patch("app.services.wispr_service._resolve_credential_paths", return_value=(None, None)):
        token = get_active_wispr_token()
        assert token is None

        status = get_wispr_connection_status()
        assert status["connected"] is False
        assert status["status"] == "unconfigured"
        assert status["mode"] == "demo_fallback"


# -----------------------------------------------------------------------------
# 5. Successful OAuth Refresh and Persistence
# -----------------------------------------------------------------------------
def test_successful_oauth_refresh_and_persistence(tmp_path):
    """Verify thread-safe token refresh and safe file persistence when expired."""
    token_file = tmp_path / ".wispr_token.json"
    client_file = tmp_path / ".wispr_client.json"

    # Expired token (issued in past, exp in past)
    token_file.write_text(json.dumps({
        "access_token": "expired_jwt_placeholder",
        "refresh_token": "valid_refresh_token_123"
    }), encoding="utf-8")

    client_file.write_text(json.dumps({
        "client_id": "test_client_id_abc"
    }), encoding="utf-8")

    with patch.object(settings, "WISPR_MCP_OAUTH_TOKEN", None), \
         patch.object(settings, "WISPR_CREDENTIALS_DIR", str(tmp_path)), \
         patch("jwt.decode", return_value={"exp": 1000}), \
         patch("time.time", return_value=5000), \
         patch("httpx.post") as mock_post:

        mock_post.return_value = MagicMock(
            status_code=200,
            json=lambda: {
                "access_token": "new_refreshed_access_token",
                "refresh_token": "new_rotated_refresh_token"
            }
        )

        active_token = get_active_wispr_token()
        assert active_token == "new_refreshed_access_token"

        # Verify disk persistence with rotated refresh token
        saved_data = json.loads(token_file.read_text(encoding="utf-8"))
        assert saved_data["access_token"] == "new_refreshed_access_token"
        assert saved_data["refresh_token"] == "new_rotated_refresh_token"


# -----------------------------------------------------------------------------
# 6. Credential Persistence Failure Graceful Handling
# -----------------------------------------------------------------------------
def test_credential_persistence_failure_handling(tmp_path):
    """Verify that write failures do not crash the service and return in-memory token."""
    token_file = tmp_path / ".wispr_token.json"
    client_file = tmp_path / ".wispr_client.json"

    token_file.write_text(json.dumps({
        "access_token": "expired_token_mock",
        "refresh_token": "mock_refresh_token"
    }), encoding="utf-8")

    client_file.write_text(json.dumps({
        "client_id": "client_id_1"
    }), encoding="utf-8")

    with patch.object(settings, "WISPR_MCP_OAUTH_TOKEN", None), \
         patch.object(settings, "WISPR_CREDENTIALS_DIR", str(tmp_path)), \
         patch("jwt.decode", return_value={"exp": 100}), \
         patch("time.time", return_value=1000), \
         patch("httpx.post") as mock_post, \
         patch("app.services.wispr_service._safe_write_token", return_value=False):

        mock_post.return_value = MagicMock(
            status_code=200,
            json=lambda: {
                "access_token": "refreshed_in_memory_token",
                "refresh_token": "new_refresh"
            }
        )

        # Service still returns valid token in memory without unhandled crash
        token = get_active_wispr_token()
        assert token == "refreshed_in_memory_token"
