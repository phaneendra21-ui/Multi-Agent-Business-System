"""Phase 15 security, SQLite reliability, rate limiting, and backup-restore tests."""
import sqlite3
from pathlib import Path
from fastapi.testclient import TestClient
from sqlalchemy import text
from app.database import SessionLocal
from app.main import app
from app.observability import (
    check_ai_rate_limit,
    log_startup_posture,
    redact_secrets,
    reset_ai_rate_limits,
)
from tests.conftest import login_or_register

client = TestClient(app)


def test_security_and_correlation_headers_present():
    res = client.get("/api/health", headers={"X-Request-ID": "phase15-probe-01"})
    assert res.status_code == 200
    assert res.headers.get("X-Request-ID") == "phase15-probe-01"
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "DENY"
    assert res.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"


def test_sqlite_foreign_keys_and_busy_timeout_enabled():
    with SessionLocal() as db:
        fk = db.execute(text("PRAGMA foreign_keys")).scalar()
        busy = db.execute(text("PRAGMA busy_timeout")).scalar()
    assert fk == 1
    assert busy >= 5000


def test_redact_secrets_and_startup_posture_warnings(monkeypatch):
    from app import observability

    monkeypatch.setattr(observability.settings, "gemini_api_key", "fake-gemini-secret")
    monkeypatch.setattr(observability.settings, "tavily_api_key", "fake-tavily-secret")
    monkeypatch.setattr(observability.settings, "session_secret", "")
    monkeypatch.setattr(observability.settings, "frontend_origins", "https://app.example.com")
    monkeypatch.setattr(observability.settings, "cookie_secure", False)
    monkeypatch.setattr(observability.settings, "allow_registration", True)

    assert redact_secrets("failed with fake-gemini-secret and fake-tavily-secret") == "failed with [REDACTED] and [REDACTED]"
    warnings = log_startup_posture()
    assert any("SESSION_SECRET" in w for w in warnings)
    assert any("COOKIE_SECURE" in w for w in warnings)
    assert any("ALLOW_REGISTRATION" in w for w in warnings)


def test_ai_rate_limit_blocks_excess_live_requests(monkeypatch):
    from app import observability

    reset_ai_rate_limits()
    monkeypatch.setattr(observability.settings, "ai_rate_limit_enabled", True)
    monkeypatch.setattr(observability.settings, "ai_rate_limit_per_minute", 2)
    try:
        check_ai_rate_limit("chat", 999)
        check_ai_rate_limit("chat", 999)
        try:
            check_ai_rate_limit("chat", 999)
            raise AssertionError("Expected 429 HTTPException on 3rd request")
        except Exception as exc:
            assert getattr(exc, "status_code", None) == 429
            assert exc.headers.get("Retry-After")
    finally:
        reset_ai_rate_limits()


def test_refresh_endpoint_rate_limited(monkeypatch):
    from app import observability, tracking_api

    login_or_register(client)
    created = client.post(
        "/api/analyses",
        json={
            "mode": "demo",
            "business": {
                "name": "Phase15 Rate Probe",
                "idea": "Online craft supply catalog with neighborhood pickup.",
                "industry": "Retail",
            },
        },
    )
    assert created.status_code == 202
    aid = created.json()["id"]

    reset_ai_rate_limits()
    monkeypatch.setattr(observability.settings, "ai_rate_limit_enabled", True)
    monkeypatch.setattr(observability.settings, "ai_rate_limit_per_minute", 1)
    monkeypatch.setattr(tracking_api.settings, "tavily_api_key", "fake-key")
    monkeypatch.setattr(
        tracking_api.TavilyResearchProvider,
        "market_context",
        lambda self, business: {"sources": []},
    )
    try:
        first = client.post(f"/api/analyses/{aid}/refresh-intelligence", json={"scope": "market"})
        assert first.status_code == 201
        second = client.post(f"/api/analyses/{aid}/refresh-intelligence", json={"scope": "market"})
        assert second.status_code == 429
        assert second.headers.get("Retry-After")
    finally:
        reset_ai_rate_limits()


def test_sqlite_backup_and_restore_preserves_integrity(tmp_path: Path):
    with SessionLocal() as db:
        db_url_path = db.bind.url.database
    src = sqlite3.connect(db_url_path)
    backup_path = tmp_path / "backup_copy.db"
    restored_path = tmp_path / "restored_copy.db"
    try:
        dst = sqlite3.connect(str(backup_path))
        src.backup(dst)
        dst.close()
    finally:
        src.close()

    b_conn = sqlite3.connect(str(backup_path))
    r_conn = sqlite3.connect(str(restored_path))
    try:
        b_conn.backup(r_conn)
        assert r_conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert r_conn.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        b_conn.close()
        r_conn.close()
