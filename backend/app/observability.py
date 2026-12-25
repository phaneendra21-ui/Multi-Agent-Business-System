"""Request correlation logging, secret scrubbing, startup posture checks, and AI quota rate limiting."""
from collections import defaultdict
import logging
from threading import Lock
import time
import uuid
from fastapi import HTTPException, Request, Response
from app.config import settings

logger = logging.getLogger("stratwise")
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s"))
    logger.addHandler(_handler)
logger.setLevel(logging.INFO)
logger.propagate = False

_ai_rate_lock = Lock()
_ai_requests: dict[tuple[str, int], list[float]] = defaultdict(list)


def redact_secrets(message: str) -> str:
    """Scrub configured secrets from strings before storing or logging."""
    cleaned = message
    for secret in (settings.gemini_api_key, settings.tavily_api_key, settings.session_secret):
        if secret:
            cleaned = cleaned.replace(secret, "[REDACTED]")
    return cleaned


def reset_ai_rate_limits() -> None:
    """Clear per-user AI/research request buckets (used in automated tests)."""
    with _ai_rate_lock:
        _ai_requests.clear()


def check_ai_rate_limit(scope: str, user_id: int, limit: int | None = None, window_seconds: int = 60) -> None:
    """Enforce a bounded per-user sliding window on live AI/Tavily operations."""
    if not settings.ai_rate_limit_enabled:
        return
    max_requests = limit if limit is not None else settings.ai_rate_limit_per_minute
    now_ts = time.monotonic()
    cutoff = now_ts - window_seconds
    with _ai_rate_lock:
        key = (scope, user_id)
        recent = [ts for ts in _ai_requests.get(key, []) if ts > cutoff]
        if len(recent) >= max_requests:
            retry_after = max(1, int(window_seconds - (now_ts - recent[0])) + 1)
            raise HTTPException(
                429,
                f"Rate limit exceeded for live {scope} requests ({max_requests} per {window_seconds}s). Try again in {retry_after}s.",
                headers={"Retry-After": str(retry_after)},
            )
        recent.append(now_ts)
        _ai_requests[key] = recent


def is_local_only_origins(origins: list[str]) -> bool:
    return all(
        origin.startswith("http://localhost")
        or origin.startswith("http://127.0.0.1")
        or origin.startswith("https://localhost")
        or origin.startswith("https://127.0.0.1")
        for origin in origins
    )


def log_startup_posture() -> list[str]:
    """Emit non-sensitive startup posture warnings without breaking local HTTP dev."""
    warnings: list[str] = []
    if not settings.session_secret:
        warnings.append("SESSION_SECRET is empty; session tokens use plain SHA-256 instead of HMAC-SHA256.")
    if not is_local_only_origins(settings.origins) and not settings.cookie_secure:
        warnings.append("Non-localhost FRONTEND_ORIGINS configured while COOKIE_SECURE is false.")
    if not is_local_only_origins(settings.origins) and settings.allow_registration:
        warnings.append("ALLOW_REGISTRATION is true with non-localhost FRONTEND_ORIGINS; review account signup policy.")
    if "*" in settings.origins:
        warnings.append("Wildcard '*' in FRONTEND_ORIGINS is unsafe with credentialed cookies.")
    for item in warnings:
        logger.warning(item)
    return warnings


async def request_context_middleware(request: Request, call_next) -> Response:
    """Attach X-Request-ID, basic security headers, and non-sensitive request timing logs."""
    raw_req_id = request.headers.get("X-Request-ID", "").strip()
    req_id = raw_req_id[:64] if raw_req_id and raw_req_id.replace("-", "").isalnum() else str(uuid.uuid4())
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
        logger.error(
            "req_id=%s method=%s path=%s status=500 elapsed_ms=%.1f error=%s",
            req_id,
            request.method,
            request.url.path,
            elapsed_ms,
            redact_secrets(type(exc).__name__),
        )
        raise
    elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
    response.headers["X-Request-ID"] = req_id
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if response.status_code >= 500:
        logger.warning(
            "req_id=%s method=%s path=%s status=%s elapsed_ms=%.1f",
            req_id,
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
        )
    elif elapsed_ms >= 2000:
        logger.info(
            "slow_request req_id=%s method=%s path=%s status=%s elapsed_ms=%.1f",
            req_id,
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
        )
    return response
