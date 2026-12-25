"""Authentication, password hashing, cookie session management, CSRF & rate limiting."""
import base64
import hashlib
import hmac
import re
import secrets
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from threading import Lock
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.config import settings
from app.database import get_db
from app.models import Analysis, Business, ChatConversation, LegacyClaimBatch, Report, User, UserSession, now
from app.schemas import AccountSettingsIn, LoginIn, PasswordChangeIn, ProfileUpdateIn, RegisterIn
from app.services.audit import record_audit_event

SESSION_COOKIE_NAME = "stratwise_session"
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32

_rate_lock = Lock()
_failed_attempts: dict[tuple[str, str], list[float]] = defaultdict(list)
_RATE_WINDOW_SEC = 900
_MAX_FAILURES = 5

router = APIRouter(prefix="/api/auth", tags=["auth"])
account_router = APIRouter(prefix="/api/account", tags=["account"])


def reset_rate_limiter() -> None:
    """Clear login failure tracking (used in automated tests)."""
    with _rate_lock:
        _failed_attempts.clear()


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def normalize_email(raw: str) -> str:
    email = raw.strip().lower()
    if not _EMAIL_RE.match(email) or len(email) > 254:
        raise HTTPException(422, "Enter a valid email address.")
    return email


def hash_password(password: str) -> str:
    """Hash a password with per-user salt using memory-hard scrypt."""
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, dklen=_SCRYPT_DKLEN)
    return (
        f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}$"
        f"{base64.urlsafe_b64encode(salt).decode('ascii')}$"
        f"{base64.urlsafe_b64encode(dk).decode('ascii')}"
    )


def verify_password(password: str, stored: str) -> bool:
    """Verify a password against its stored scrypt hash in constant time."""
    try:
        scheme, n_s, r_s, p_s, salt_b64, dk_b64 = stored.split("$")
        if scheme != "scrypt":
            return False
        salt = base64.urlsafe_b64decode(salt_b64.encode("ascii"))
        expected = base64.urlsafe_b64decode(dk_b64.encode("ascii"))
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n_s),
            r=int(r_s),
            p=int(p_s),
            dklen=len(expected),
        )
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def _hash_token(raw_token: str) -> str:
    if settings.session_secret:
        return hmac.new(settings.session_secret.encode("utf-8"), raw_token.encode("utf-8"), hashlib.sha256).hexdigest()
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _user_preferences(user: User) -> dict:
    prefs = user.preferences if isinstance(user.preferences, dict) else {}
    mode = prefs.get("default_analysis_mode", "demo")
    if mode not in {"demo", "gemini"}:
        mode = "demo"
    if mode == "gemini" and not settings.gemini_api_key:
        mode = "demo"
    return {"default_analysis_mode": mode}


def user_out(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "display_name": user.display_name,
        "role": user.role,
        "preferences": _user_preferences(user),
        "created_at": _utc(user.created_at).isoformat(),
    }


def _set_cookie(response: Response, raw_token: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=settings.session_ttl_hours * 3600,
        path="/",
    )


def _clear_cookie(response: Response) -> None:
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )


def _create_session(db: Session, user: User) -> tuple[str, UserSession]:
    raw_token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(24)
    current_time = now()
    session = UserSession(
        user_id=user.id,
        token_hash=_hash_token(raw_token),
        csrf_token=csrf_token,
        expires_at=current_time + timedelta(hours=settings.session_ttl_hours),
        last_seen_at=current_time,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return raw_token, session


def _client_ip(request: Request) -> str:
    return request.client.host if request.client and request.client.host else "local"


def _check_rate_limit(ip: str, email: str) -> None:
    cutoff = time.monotonic() - _RATE_WINDOW_SEC
    with _rate_lock:
        key = (ip, email)
        attempts = [t for t in _failed_attempts.get(key, []) if t > cutoff]
        if attempts:
            _failed_attempts[key] = attempts
        else:
            _failed_attempts.pop(key, None)
        if len(attempts) >= _MAX_FAILURES:
            raise HTTPException(429, "Too many failed sign-in attempts. Wait before trying again.")


def _record_failure(ip: str, email: str) -> None:
    now_mono = time.monotonic()
    cutoff = now_mono - _RATE_WINDOW_SEC
    with _rate_lock:
        key = (ip, email)
        attempts = [t for t in _failed_attempts.get(key, []) if t > cutoff]
        attempts.append(now_mono)
        _failed_attempts[key] = attempts


def _clear_failures(ip: str, email: str) -> None:
    with _rate_lock:
        _failed_attempts.pop((ip, email), None)


def _lookup_session(request: Request, db: Session) -> tuple[UserSession | None, User | None, str | None]:
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_token:
        return None, None, None
    session = db.query(UserSession).filter_by(token_hash=_hash_token(raw_token)).first()
    if not session or session.revoked_at is not None:
        return None, None, "invalid"
    if _utc(session.expires_at) <= now():
        session.revoked_at = now()
        exp_user = db.get(User, session.user_id)
        record_audit_event(db, "auth.session_expired", f"Session #{session.id} expired", exp_user, "user_session", session.id)
        db.commit()
        return None, None, "expired"
    user = db.get(User, session.user_id)
    if not user or not user.is_active:
        return None, None, "invalid"
    return session, user, None


def get_current_session(request: Request, db: Session = Depends(get_db)) -> tuple[User, UserSession]:
    session, user, reason = _lookup_session(request, db)
    if not session or not user:
        detail = "Session expired. Please sign in again." if reason == "expired" else "Authentication required."
        raise HTTPException(401, detail)
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        header_csrf = request.headers.get("X-CSRF-Token", "")
        if not header_csrf or not hmac.compare_digest(header_csrf, session.csrf_token):
            raise HTTPException(403, "Invalid or missing CSRF token.")
    current_time = now()
    if (current_time - _utc(session.last_seen_at)).total_seconds() > 60:
        session.last_seen_at = current_time
        db.commit()
    return user, session


def get_current_user(auth: tuple[User, UserSession] = Depends(get_current_session)) -> User:
    return auth[0]


@router.get("/session")
def session_status(request: Request, response: Response, db: Session = Depends(get_db)):
    needs_setup = db.query(User.id).count() == 0
    session, user, reason = _lookup_session(request, db)
    if not session or not user:
        if reason:
            _clear_cookie(response)
        return {
            "authenticated": False,
            "needs_setup": needs_setup,
            "allow_registration": settings.allow_registration,
            "user": None,
            "csrf_token": None,
            "reason": reason,
        }
    return {
        "authenticated": True,
        "needs_setup": False,
        "allow_registration": settings.allow_registration,
        "user": user_out(user),
        "csrf_token": session.csrf_token,
        "expires_at": _utc(session.expires_at).isoformat(),
        "reason": None,
    }


@router.post("/register", status_code=201)
def register(data: RegisterIn, response: Response, db: Session = Depends(get_db)):
    users_count = db.query(User.id).count()
    if users_count > 0 and not settings.allow_registration:
        raise HTTPException(403, "Account registration is disabled on this server.")
    display_name = data.display_name.strip()
    if len(display_name) < 2:
        raise HTTPException(422, "Display name must be at least 2 characters.")
    email = normalize_email(data.email)
    if data.password != data.confirm_password:
        raise HTTPException(422, "Password and confirm password do not match.")
    if db.query(User.id).filter_by(email=email).first():
        raise HTTPException(409, "An account with this email already exists.")
    user = User(
        email=email,
        display_name=display_name,
        password_hash=hash_password(data.password),
        role="owner" if users_count == 0 else "member",
    )
    db.add(user)
    try:
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists.")
    raw_token, session = _create_session(db, user)
    record_audit_event(db, "auth.register", f"Registered account '{user.email}'", user, "user", user.id, {"role": user.role}, commit=True)
    _set_cookie(response, raw_token)
    return {
        "user": user_out(user),
        "csrf_token": session.csrf_token,
        "expires_at": _utc(session.expires_at).isoformat(),
    }


@router.post("/login")
def login(data: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    email = normalize_email(data.email)
    ip = _client_ip(request)
    _check_rate_limit(ip, email)
    user = db.query(User).filter_by(email=email).first()
    if not user or not user.is_active or not verify_password(data.password, user.password_hash):
        _record_failure(ip, email)
        record_audit_event(
            db,
            "auth.login.failed",
            f"Failed sign-in attempt for '{email}'",
            user if user else None,
            "user",
            user.id if user else "",
            {"reason": "invalid_credentials", "ip": ip},
            commit=True,
        )
        raise HTTPException(401, "Invalid email or password.")
    _clear_failures(ip, email)
    raw_token, session = _create_session(db, user)
    record_audit_event(db, "auth.login.succeeded", f"Signed in '{user.email}'", user, "user_session", session.id, {"ip": ip}, commit=True)
    _set_cookie(response, raw_token)
    return {
        "user": user_out(user),
        "csrf_token": session.csrf_token,
        "expires_at": _utc(session.expires_at).isoformat(),
    }


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    session, user, _ = _lookup_session(request, db)
    if session and user:
        header_csrf = request.headers.get("X-CSRF-Token", "")
        if not header_csrf or not hmac.compare_digest(header_csrf, session.csrf_token):
            raise HTTPException(403, "Invalid or missing CSRF token.")
        session.revoked_at = now()
        record_audit_event(db, "auth.logout", f"Signed out session #{session.id}", user, "user_session", session.id)
        db.commit()
    _clear_cookie(response)
    return {"ok": True}


def _active_sessions_count(db: Session, user_id: int) -> int:
    current_time = now()
    sessions = db.query(UserSession).filter_by(user_id=user_id, revoked_at=None).all()
    return sum(1 for s in sessions if _utc(s.expires_at) > current_time)


def _profile_payload(db: Session, user: User, session: UserSession) -> dict:
    return {
        **user_out(user),
        "active_sessions": _active_sessions_count(db, user.id),
        "current_session_expires_at": _utc(session.expires_at).isoformat(),
    }


@account_router.get("/profile")
def get_profile(
    auth: tuple[User, UserSession] = Depends(get_current_session),
    db: Session = Depends(get_db),
):
    user, session = auth
    return _profile_payload(db, user, session)


@account_router.patch("/profile")
def update_profile(
    data: ProfileUpdateIn,
    auth: tuple[User, UserSession] = Depends(get_current_session),
    db: Session = Depends(get_db),
):
    user, session = auth
    display_name = data.display_name.strip()
    if len(display_name) < 2:
        raise HTTPException(422, "Display name must be at least 2 characters.")
    user.display_name = display_name
    user.updated_at = now()
    db.commit()
    db.refresh(user)
    return _profile_payload(db, user, session)


@account_router.patch("/settings")
def update_settings(
    data: AccountSettingsIn,
    auth: tuple[User, UserSession] = Depends(get_current_session),
    db: Session = Depends(get_db),
):
    user, session = auth
    if data.default_analysis_mode == "gemini" and not settings.gemini_api_key:
        raise HTTPException(400, "Gemini mode cannot be set as default until GEMINI_API_KEY is configured.")
    prefs = dict(user.preferences) if isinstance(user.preferences, dict) else {}
    prefs["default_analysis_mode"] = data.default_analysis_mode
    user.preferences = prefs
    user.updated_at = now()
    db.commit()
    db.refresh(user)
    return _profile_payload(db, user, session)


@account_router.post("/password")
def change_password(
    data: PasswordChangeIn,
    auth: tuple[User, UserSession] = Depends(get_current_session),
    db: Session = Depends(get_db),
):
    user, current_session = auth
    if not verify_password(data.current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect.")
    if data.new_password != data.confirm_password:
        raise HTTPException(422, "New password and confirmation do not match.")
    if verify_password(data.new_password, user.password_hash):
        raise HTTPException(422, "New password must be different from your current password.")
    user.password_hash = hash_password(data.new_password)
    user.updated_at = now()
    current_time = now()
    revoked_count = 0
    for other in db.query(UserSession).filter_by(user_id=user.id, revoked_at=None).all():
        if other.id != current_session.id:
            other.revoked_at = current_time
            revoked_count += 1
    record_audit_event(
        db,
        "account.password_changed",
        f"Changed password ({revoked_count} other session(s) revoked)",
        user,
        "user",
        user.id,
        {"revoked_other_sessions": revoked_count},
    )
    db.commit()
    return {"ok": True, "revoked_other_sessions": revoked_count}


@account_router.post("/sessions/revoke-others")
def revoke_other_sessions(
    auth: tuple[User, UserSession] = Depends(get_current_session),
    db: Session = Depends(get_db),
):
    user, current_session = auth
    current_time = now()
    revoked_count = 0
    for other in db.query(UserSession).filter_by(user_id=user.id, revoked_at=None).all():
        if other.id != current_session.id:
            other.revoked_at = current_time
            revoked_count += 1
    record_audit_event(
        db,
        "account.password_changed",
        f"Changed password ({revoked_count} other session(s) revoked)",
        user,
        "user",
        user.id,
        {"revoked_other_sessions": revoked_count},
    )
    db.commit()
    return {
        "ok": True,
        "revoked_other_sessions": revoked_count,
        "active_sessions": _active_sessions_count(db, user.id),
    }


def _legacy_counts(db: Session) -> dict:
    b_count = db.query(Business.id).filter(Business.owner_id.is_(None)).count()
    a_count = db.query(Analysis.id).filter(Analysis.owner_id.is_(None)).count()
    c_count = db.query(ChatConversation.id).filter(ChatConversation.owner_id.is_(None)).count()
    r_count = (
        db.query(Report.id)
        .join(Analysis, Report.analysis_id == Analysis.id)
        .filter(Analysis.owner_id.is_(None))
        .count()
    )
    return {
        "businesses": b_count,
        "analyses": a_count,
        "reports": r_count,
        "conversations": c_count,
        "total": b_count + a_count + c_count,
    }


@account_router.get("/legacy-records")
def legacy_records_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "owner":
        return {"eligible": False, "unclaimed": {"businesses": 0, "analyses": 0, "reports": 0, "conversations": 0, "total": 0}, "can_revert_last_claim": False}
    last_batch = (
        db.query(LegacyClaimBatch)
        .filter(LegacyClaimBatch.claimed_by_user_id == current_user.id, LegacyClaimBatch.reverted_at.is_(None))
        .order_by(LegacyClaimBatch.id.desc())
        .first()
    )
    return {
        "eligible": True,
        "unclaimed": _legacy_counts(db),
        "can_revert_last_claim": last_batch is not None,
    }


@account_router.post("/legacy-records/claim")
def claim_legacy_records(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "owner":
        raise HTTPException(403, "Only the workspace owner can claim pre-authentication records.")
    businesses = db.query(Business).filter(Business.owner_id.is_(None)).all()
    analyses = db.query(Analysis).filter(Analysis.owner_id.is_(None)).all()
    conversations = db.query(ChatConversation).filter(ChatConversation.owner_id.is_(None)).all()
    if not (businesses or analyses or conversations):
        return {"claimed": {"businesses": 0, "analyses": 0, "conversations": 0}, "batch_id": None}
    b_ids = [b.id for b in businesses]
    a_ids = [a.id for a in analyses]
    c_ids = [c.id for c in conversations]
    for b in businesses:
        b.owner_id = current_user.id
    for a in analyses:
        a.owner_id = current_user.id
    for c in conversations:
        c.owner_id = current_user.id
    batch = LegacyClaimBatch(
        claimed_by_user_id=current_user.id,
        business_ids=b_ids,
        analysis_ids=a_ids,
        conversation_ids=c_ids,
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)
    return {
        "batch_id": batch.id,
        "claimed": {"businesses": len(b_ids), "analyses": len(a_ids), "conversations": len(c_ids)},
    }


@account_router.post("/legacy-records/unclaim")
def unclaim_legacy_records(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "owner":
        raise HTTPException(403, "Only the workspace owner can revert a legacy claim.")
    batch = (
        db.query(LegacyClaimBatch)
        .filter(LegacyClaimBatch.claimed_by_user_id == current_user.id, LegacyClaimBatch.reverted_at.is_(None))
        .order_by(LegacyClaimBatch.id.desc())
        .first()
    )
    if not batch:
        raise HTTPException(404, "No active legacy claim batch found to revert.")
    b_count = 0
    for bid in batch.business_ids or []:
        b = db.get(Business, bid)
        if b and b.owner_id == current_user.id:
            b.owner_id = None
            b_count += 1
    a_count = 0
    for aid in batch.analysis_ids or []:
        a = db.get(Analysis, aid)
        if a and a.owner_id == current_user.id:
            a.owner_id = None
            a_count += 1
    c_count = 0
    for cid in batch.conversation_ids or []:
        c = db.get(ChatConversation, cid)
        if c and c.owner_id == current_user.id:
            c.owner_id = None
            c_count += 1
    batch.reverted_at = now()
    db.commit()
    return {"reverted": {"businesses": b_count, "analyses": a_count, "conversations": c_count}}
