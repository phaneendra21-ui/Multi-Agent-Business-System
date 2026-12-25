from datetime import timedelta
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker
from app.auth import reset_rate_limiter
from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.models import Business, User, UserSession, now


def _fresh_db(tmp_path, monkeypatch):
    import app.main as main
    db_file = tmp_path / "auth_test.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def dep():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = dep
    monkeypatch.setattr(main, "SessionLocal", factory)
    reset_rate_limiter()
    return engine, factory


def test_first_run_registration_login_session_and_logout(tmp_path, monkeypatch):
    engine, factory = _fresh_db(tmp_path, monkeypatch)
    try:
        with TestClient(app) as c:
            s0 = c.get("/api/auth/session").json()
            assert s0["authenticated"] is False and s0["needs_setup"] is True

            # Unauthenticated access to protected endpoints is rejected
            assert c.get("/api/businesses").status_code == 401
            assert c.get("/api/analyses").status_code == 401
            assert c.get("/api/samples").status_code == 401
            assert c.get("/api/reports").status_code == 401
            assert c.get("/api/chat/conversations").status_code == 401

            # Invalid registration cases
            assert c.post("/api/auth/register", json={"display_name": "A", "email": "user@example.com", "password": "Password123", "confirm_password": "Password123"}).status_code == 422
            assert c.post("/api/auth/register", json={"display_name": "Founder", "email": "bad-email", "password": "Password123", "confirm_password": "Password123"}).status_code == 422
            assert c.post("/api/auth/register", json={"display_name": "Founder", "email": "user@example.com", "password": "short", "confirm_password": "short"}).status_code == 422
            assert c.post("/api/auth/register", json={"display_name": "Founder", "email": "user@example.com", "password": "Password123", "confirm_password": "OtherPassword123"}).status_code == 422

            # First account setup succeeds and sets HttpOnly cookie
            reg = c.post(
                "/api/auth/register",
                json={"display_name": "Founder One", "email": "Founder@Example.com", "password": "Password123!", "confirm_password": "Password123!"},
            )
            assert reg.status_code == 201
            assert "stratwise_session" in reg.cookies
            set_cookie = reg.headers.get("set-cookie", "").lower()
            assert "httponly" in set_cookie and "samesite=lax" in set_cookie
            reg_body = reg.json()
            assert reg_body["user"]["email"] == "founder@example.com"
            assert reg_body["user"]["role"] == "owner"
            assert "password" not in reg_body["user"] and "password_hash" not in reg_body["user"]

            # Duplicate email rejected
            dup = c.post(
                "/api/auth/register",
                json={"display_name": "Founder Two", "email": "founder@example.com", "password": "Password123!", "confirm_password": "Password123!"},
            )
            assert dup.status_code == 409

            # Session persists across requests
            s1 = c.get("/api/auth/session").json()
            assert s1["authenticated"] is True and s1["needs_setup"] is False
            assert s1["user"]["display_name"] == "Founder One"

            # CSRF enforced on state-changing routes when authenticated via cookie
            no_csrf = c.post("/api/businesses", json={"name": "Demo", "idea": "Valid business idea description"})
            assert no_csrf.status_code == 403
            with_csrf = c.post(
                "/api/businesses",
                headers={"X-CSRF-Token": s1["csrf_token"]},
                json={"name": "Demo", "idea": "Valid business idea description"},
            )
            assert with_csrf.status_code == 201

            # Logout invalidates server-side session and rejects subsequent access
            assert c.post("/api/auth/logout").status_code == 403  # missing CSRF
            out = c.post("/api/auth/logout", headers={"X-CSRF-Token": s1["csrf_token"]})
            assert out.status_code == 200
            assert c.get("/api/auth/session").json()["authenticated"] is False
            assert c.get("/api/businesses").status_code == 401

            # Wrong password fails with 401
            bad_login = c.post("/api/auth/login", json={"email": "founder@example.com", "password": "WrongPassword!"})
            assert bad_login.status_code == 401

            # Valid login succeeds
            good_login = c.post("/api/auth/login", json={"email": "founder@example.com", "password": "Password123!"})
            assert good_login.status_code == 200
            assert c.get("/api/businesses").status_code == 200
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def test_login_rate_limiting_and_session_expiry(tmp_path, monkeypatch):
    engine, factory = _fresh_db(tmp_path, monkeypatch)
    try:
        with TestClient(app) as c:
            c.post(
                "/api/auth/register",
                json={"display_name": "Rate User", "email": "rate@example.com", "password": "Password123!", "confirm_password": "Password123!"},
            )
            c.cookies.clear()

            for _ in range(5):
                r = c.post("/api/auth/login", json={"email": "rate@example.com", "password": "wrong"})
                assert r.status_code == 401
            blocked = c.post("/api/auth/login", json={"email": "rate@example.com", "password": "Password123!"})
            assert blocked.status_code == 429

            reset_rate_limiter()
            ok = c.post("/api/auth/login", json={"email": "rate@example.com", "password": "Password123!"})
            assert ok.status_code == 200

            # Force session expiry in DB
            with factory() as db:
                for sess in db.query(UserSession).all():
                    sess.expires_at = now() - timedelta(minutes=5)
                db.commit()

            expired_sess = c.get("/api/auth/session").json()
            assert expired_sess["authenticated"] is False and expired_sess["reason"] == "expired"
            assert c.get("/api/businesses").status_code == 401
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def test_registration_toggle_and_legacy_record_preservation(tmp_path, monkeypatch):
    engine, factory = _fresh_db(tmp_path, monkeypatch)
    monkeypatch.setattr(settings, "allow_registration", False)
    try:
        # Seed a legacy business record prior to any user registration
        with factory() as db:
            db.add(Business(name="Legacy Venture", idea="Existing pre-auth venture record"))
            db.commit()

        with TestClient(app) as c:
            # First-run setup is allowed even when public registration is disabled
            first = c.post(
                "/api/auth/register",
                json={"display_name": "Owner", "email": "owner@example.com", "password": "Password123!", "confirm_password": "Password123!"},
            )
            assert first.status_code == 201

            # Second user registration is blocked when allow_registration=False
            second = c.post(
                "/api/auth/register",
                json={"display_name": "Second", "email": "second@example.com", "password": "Password123!", "confirm_password": "Password123!"},
            )
            assert second.status_code == 403

            # Legacy record remains preserved with owner_id=None
            with factory() as db:
                legacy = db.query(Business).filter_by(name="Legacy Venture").first()
                assert legacy is not None and legacy.owner_id is None
                cols = {col["name"] for col in inspect(engine).get_columns("businesses")}
                assert "owner_id" in cols
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()
