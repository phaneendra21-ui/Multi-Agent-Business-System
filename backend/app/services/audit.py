"""Secret-safe audit event logging for account, security, and workspace mutations."""
from sqlalchemy.orm import Session
from app.models import AuditEvent, User
from app.observability import redact_secrets


def _scrub(value):
    if isinstance(value, str):
        return redact_secrets(value)[:500]
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            key_low = str(k).lower()
            if any(tok in key_low for tok in ("password", "secret", "token", "api_key", "cookie", "csrf")):
                continue
            out[str(k)[:60]] = _scrub(v)
        return out
    if isinstance(value, list):
        return [_scrub(x) for x in value[:20]]
    return value


def record_audit_event(
    db: Session,
    event_type: str,
    summary: str,
    user: User | None = None,
    resource_type: str = "",
    resource_id: str | int = "",
    metadata: dict | None = None,
    commit: bool = False,
) -> AuditEvent:
    ev = AuditEvent(
        owner_id=user.id if user else None,
        actor_email=user.email if user else "",
        event_type=event_type[:64],
        resource_type=resource_type[:48],
        resource_id=str(resource_id)[:64] if resource_id not in ("", None) else "",
        summary=redact_secrets(summary)[:400],
        metadata_json=_scrub(metadata or {}),
    )
    db.add(ev)
    if commit:
        db.commit()
        db.refresh(ev)
    return ev
