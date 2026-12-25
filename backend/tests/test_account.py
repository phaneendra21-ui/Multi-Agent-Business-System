from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.auth import reset_rate_limiter
from app.config import settings
from app.database import Base, get_db
from app.main import app


def _fresh_db(tmp_path, monkeypatch):
    import app.main as main
    db_file = tmp_path / "account_test.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def dep():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = dep
    monkeypatch.setattr(main, "SessionLocal", factory)
    reset_rate_limiter()
    return engine


def test_profile_settings_and_password_change_revoke_other_sessions(tmp_path, monkeypatch):
    engine = _fresh_db(tmp_path, monkeypatch)
    try:
        with TestClient(app) as c1, TestClient(app) as c2:
            # Unauthenticated profile access rejected
            assert c1.get("/api/account/profile").status_code == 401
            assert c1.patch("/api/account/profile", json={"display_name": "Hack"}).status_code == 401

            # Register user A in c1
            reg = c1.post(
                "/api/auth/register",
                json={"display_name": "Alice Founder", "email": "alice@example.com", "password": "Password123!", "confirm_password": "Password123!"},
            )
            assert reg.status_code == 201
            csrf1 = reg.json()["csrf_token"]
            c1.headers["X-CSRF-Token"] = csrf1

            # Second session for Alice in c2
            login2 = c2.post("/api/auth/login", json={"email": "alice@example.com", "password": "Password123!"})
            assert login2.status_code == 200
            c2.headers["X-CSRF-Token"] = login2.json()["csrf_token"]

            prof = c1.get("/api/account/profile").json()
            assert prof["display_name"] == "Alice Founder"
            assert prof["active_sessions"] == 2
            assert "password" not in prof and "password_hash" not in prof

            # Invalid profile update
            assert c1.patch("/api/account/profile", json={"display_name": "A"}).status_code == 422

            # Update display name
            updated = c1.patch("/api/account/profile", json={"display_name": "Alice Updated", "id": 999})
            assert updated.status_code == 200
            assert updated.json()["display_name"] == "Alice Updated"
            assert updated.json()["id"] == prof["id"]

            # Settings update: gemini rejected when unconfigured, allowed when configured
            monkeypatch.setattr(settings, "gemini_api_key", "")
            assert c1.patch("/api/account/settings", json={"default_analysis_mode": "gemini"}).status_code == 400
            monkeypatch.setattr(settings, "gemini_api_key", "test-key")
            s_res = c1.patch("/api/account/settings", json={"default_analysis_mode": "gemini"})
            assert s_res.status_code == 200
            assert s_res.json()["preferences"]["default_analysis_mode"] == "gemini"

            # Password change validation
            assert c1.post("/api/account/password", json={"current_password": "wrong", "new_password": "NewPassword1!", "confirm_password": "NewPassword1!"}).status_code == 400
            assert c1.post("/api/account/password", json={"current_password": "Password123!", "new_password": "NewPassword1!", "confirm_password": "Different1!"}).status_code == 422
            assert c1.post("/api/account/password", json={"current_password": "Password123!", "new_password": "Password123!", "confirm_password": "Password123!"}).status_code == 422

            # Valid password change revokes c2 session and keeps c1 valid
            pw_ok = c1.post("/api/account/password", json={"current_password": "Password123!", "new_password": "NewPassword1!", "confirm_password": "NewPassword1!"})
            assert pw_ok.status_code == 200
            assert pw_ok.json()["revoked_other_sessions"] == 1
            assert c1.get("/api/account/profile").json()["active_sessions"] == 1
            assert c2.get("/api/account/profile").status_code == 401

            # Old password rejected, new password works
            c2.cookies.clear()
            assert c2.post("/api/auth/login", json={"email": "alice@example.com", "password": "Password123!"}).status_code == 401
            assert c2.post("/api/auth/login", json={"email": "alice@example.com", "password": "NewPassword1!"}).status_code == 200
            assert c1.post("/api/account/sessions/revoke-others").json()["revoked_other_sessions"] == 1
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def test_profile_identity_isolated_between_users(tmp_path, monkeypatch):
    engine = _fresh_db(tmp_path, monkeypatch)
    try:
        with TestClient(app) as c1, TestClient(app) as c2:
            r1 = c1.post("/api/auth/register", json={"display_name": "User One", "email": "u1@example.com", "password": "Password123!", "confirm_password": "Password123!"})
            r2 = c2.post("/api/auth/register", json={"display_name": "User Two", "email": "u2@example.com", "password": "Password123!", "confirm_password": "Password123!"})
            c1.headers["X-CSRF-Token"] = r1.json()["csrf_token"]
            c2.headers["X-CSRF-Token"] = r2.json()["csrf_token"]
            # Attempting to supply user 1's id while signed in as user 2 only affects user 2
            res = c2.patch("/api/account/profile", json={"display_name": "User Two Renamed", "id": r1.json()["user"]["id"], "user_id": r1.json()["user"]["id"]})
            assert res.status_code == 200 and res.json()["email"] == "u2@example.com"
            assert c1.get("/api/account/profile").json()["display_name"] == "User One"
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()
