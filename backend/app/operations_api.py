"""Prompt 09: Pipeline, Assets, Security (Sessions & Audit Log), and Action Center APIs."""
import base64
import secrets
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session
from app.auth import SESSION_COOKIE_NAME, _hash_token, get_current_user
from app.config import settings
from app.database import get_db
from app.models import (
    Analysis,
    AuditEvent,
    Business,
    BusinessAsset,
    ExecutionTask,
    PipelineItem,
    PipelineStageHistory,
    Report,
    User,
    UserSession,
    now,
)
from app.services.audit import record_audit_event
from app.services.data_import_service import get_storage_root, sanitize_filename
from app.services.document_extract import extract_document_text

router = APIRouter(prefix="/api/ops", tags=["operations"])

MAX_ASSET_BYTES = 8 * 1024 * 1024  # 8 MB
ALLOWED_ASSET_EXTS = {".pdf", ".docx", ".txt", ".md", ".csv", ".xlsx", ".png", ".jpg", ".jpeg", ".json"}
ALLOWED_ASSET_MIMES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain; charset=utf-8",
    ".md": "text/markdown; charset=utf-8",
    ".csv": "text/csv; charset=utf-8",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".json": "application/json",
}


def _iso(dt: datetime | None) -> str | None:
    if not dt:
        return None
    return (dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt).isoformat()


def _owned_business_opt(business_id: int | None, db: Session, user: User) -> Business | None:
    if business_id is None:
        return None
    b = db.get(Business, business_id)
    if not b or b.owner_id != user.id:
        raise HTTPException(404, "Business not found")
    return b


def _check_date(raw: str | None) -> str | None:
    if not raw or not raw.strip():
        return None
    val = raw.strip()[:10]
    try:
        date.fromisoformat(val)
    except ValueError:
        raise HTTPException(422, "Date must use YYYY-MM-DD format.")
    return val


def _safe_url(raw: str) -> str:
    s = (raw or "").strip()
    if not s:
        return ""
    p = urlsplit(s)
    if p.scheme.lower() not in {"http", "https"} or not p.hostname:
        raise HTTPException(422, "URL must start with http:// or https://")
    return s[:1000]


# ---------------- PIPELINE ----------------
class PipelineCreateIn(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    business_id: int | None = Field(default=None, gt=0)
    opportunity_type: str = Field(default="partnership", pattern="^(customer|partnership|supplier|distribution|investor|expansion|other)$")
    name: str = Field(min_length=2, max_length=200)
    stage: str = Field(default="identified", pattern="^(identified|contacted|evaluating|negotiating|won|lost)$")
    estimated_value: float | None = Field(default=None, ge=0)
    currency: str = Field(default="INR", pattern="^(INR|USD|EUR|GBP|AED|SGD)$")
    priority: str = Field(default="medium", pattern="^(low|medium|high)$")
    assignee_label: str = Field(default="", max_length=120)
    expected_date: str | None = Field(default=None, max_length=10)
    source_note: str = Field(default="", max_length=240)
    next_action: str = Field(default="", max_length=300)
    notes: str = Field(default="", max_length=2000)


class PipelinePatchIn(BaseModel):
    stage: str | None = Field(default=None, pattern="^(identified|contacted|evaluating|negotiating|won|lost)$")
    priority: str | None = Field(default=None, pattern="^(low|medium|high)$")
    next_action: str | None = Field(default=None, max_length=300)
    notes: str | None = Field(default=None, max_length=2000)
    stage_note: str = Field(default="", max_length=500)


@router.get("/pipeline")
def list_pipeline(business_id: int | None = None, stage: str = "", db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    q = db.query(PipelineItem).filter(PipelineItem.owner_id == current_user.id)
    if business_id is not None:
        _owned_business_opt(business_id, db, current_user)
        q = q.filter(PipelineItem.business_id == business_id)
    if stage:
        q = q.filter(PipelineItem.stage == stage)
    items = q.order_by(PipelineItem.updated_at.desc(), PipelineItem.id.desc()).all()
    b_names = {b.id: b.name for b in db.query(Business.id, Business.name).filter(Business.owner_id == current_user.id).all()}
    ids = [i.id for i in items]
    hist_map: dict[int, list[dict]] = {i: [] for i in ids}
    if ids:
        for h in db.query(PipelineStageHistory).filter(PipelineStageHistory.owner_id == current_user.id, PipelineStageHistory.item_id.in_(ids)).order_by(PipelineStageHistory.id.desc()).all():
            hist_map[h.item_id].append({"from_stage": h.from_stage, "to_stage": h.to_stage, "note": h.note, "changed_at": _iso(h.changed_at)})
    return [
        {
            "id": i.id,
            "business_id": i.business_id,
            "business_name": b_names.get(i.business_id, "Workspace-wide") if i.business_id else "Workspace-wide",
            "opportunity_type": i.opportunity_type,
            "name": i.name,
            "stage": i.stage,
            "estimated_value": i.estimated_value,
            "currency": i.currency,
            "priority": i.priority,
            "assignee_label": i.assignee_label,
            "expected_date": i.expected_date,
            "source_note": i.source_note,
            "next_action": i.next_action,
            "notes": i.notes,
            "linked_task_id": i.linked_task_id,
            "last_activity_at": _iso(i.last_activity_at),
            "history": hist_map.get(i.id, [])[:5],
        }
        for i in items
    ]


@router.post("/pipeline", status_code=201)
def create_pipeline_item(data: PipelineCreateIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    b = _owned_business_opt(data.business_id, db, current_user)
    item = PipelineItem(
        owner_id=current_user.id,
        business_id=b.id if b else None,
        opportunity_type=data.opportunity_type,
        name=data.name.strip(),
        stage=data.stage,
        estimated_value=round(data.estimated_value, 2) if data.estimated_value is not None else None,
        currency=data.currency,
        priority=data.priority,
        assignee_label=data.assignee_label.strip(),
        expected_date=_check_date(data.expected_date),
        source_note=data.source_note.strip(),
        next_action=data.next_action.strip(),
        notes=data.notes.strip(),
    )
    db.add(item)
    db.flush()
    db.add(PipelineStageHistory(owner_id=current_user.id, item_id=item.id, from_stage="new", to_stage=item.stage, note="Created pipeline item"))
    db.commit()
    db.refresh(item)
    return {"id": item.id, "name": item.name, "stage": item.stage}


@router.patch("/pipeline/{item_id}")
def update_pipeline_item(item_id: int, data: PipelinePatchIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    item = db.get(PipelineItem, item_id)
    if not item or item.owner_id != current_user.id:
        raise HTTPException(404, "Pipeline item not found")
    if data.stage and data.stage != item.stage:
        db.add(PipelineStageHistory(
            owner_id=current_user.id,
            item_id=item.id,
            from_stage=item.stage,
            to_stage=data.stage,
            note=data.stage_note.strip() or f"Moved to {data.stage}",
        ))
        item.stage = data.stage
    if data.priority:
        item.priority = data.priority
    if data.next_action is not None:
        item.next_action = data.next_action.strip()
    if data.notes is not None:
        item.notes = data.notes.strip()
    item.last_activity_at = now()
    item.updated_at = now()
    db.commit()
    return {"id": item.id, "stage": item.stage, "priority": item.priority}


@router.delete("/pipeline/{item_id}", status_code=204)
def delete_pipeline_item(item_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    item = db.get(PipelineItem, item_id)
    if not item or item.owner_id != current_user.id:
        raise HTTPException(404, "Pipeline item not found")
    db.query(PipelineStageHistory).filter_by(owner_id=current_user.id, item_id=item.id).delete(synchronize_session=False)
    db.delete(item)
    db.commit()
    return Response(status_code=204)


@router.post("/pipeline/{item_id}/create-task", status_code=201)
def pipeline_to_task(item_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    item = db.get(PipelineItem, item_id)
    if not item or item.owner_id != current_user.id:
        raise HTTPException(404, "Pipeline item not found")
    if item.linked_task_id:
        ex = db.get(ExecutionTask, item.linked_task_id)
        if ex and ex.owner_id == current_user.id:
            return {"task_id": ex.id, "already_existed": True}
    t = ExecutionTask(
        owner_id=current_user.id,
        business_id=item.business_id,
        analysis_id=None,
        source_type="pipeline",
        source_id=item.id,
        phase="immediate",
        title=(item.next_action or f"Follow up: {item.name}")[:300],
        description=f"Pipeline ({item.opportunity_type}, stage: {item.stage}). {item.notes}"[:1500],
        priority=item.priority,
        due_date=item.expected_date,
        status="not_started",
    )
    db.add(t)
    db.flush()
    item.linked_task_id = t.id
    item.last_activity_at = now()
    db.commit()
    return {"task_id": t.id, "already_existed": False}


# ---------------- ASSETS ----------------
class AssetCreateIn(BaseModel):
    business_id: int | None = Field(default=None, gt=0)
    analysis_id: int | None = Field(default=None, gt=0)
    asset_type: str = Field(default="note", pattern="^(document|note|report_link|research_snapshot|dataset)$")
    title: str = Field(min_length=2, max_length=240)
    description: str = Field(default="", max_length=2000)
    tags: list[str] = Field(default_factory=list, max_length=12)
    content_text: str = Field(default="", max_length=20000)
    source_url: str = Field(default="", max_length=1000)
    filename: str = Field(default="", max_length=240)
    content_base64: str = Field(default="", max_length=12_000_000)


@router.get("/assets")
def list_assets(business_id: int | None = None, asset_type: str = "", q: str = "", db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    aq = db.query(BusinessAsset).filter(BusinessAsset.owner_id == current_user.id)
    if business_id is not None:
        _owned_business_opt(business_id, db, current_user)
        aq = aq.filter(BusinessAsset.business_id == business_id)
    if asset_type:
        aq = aq.filter(BusinessAsset.asset_type == asset_type)
    rows = aq.order_by(BusinessAsset.id.desc()).all()
    q_low = q.strip().lower()
    if q_low:
        rows = [r for r in rows if q_low in f"{r.title} {r.description} {r.filename} {' '.join(r.tags or [])}".lower()]
    b_names = {b.id: b.name for b in db.query(Business.id, Business.name).filter(Business.owner_id == current_user.id).all()}
    rep_rows = (
        db.query(Report, Analysis, Business)
        .join(Analysis, Report.analysis_id == Analysis.id)
        .join(Business, Analysis.business_id == Business.id)
        .filter(Analysis.owner_id == current_user.id)
        .order_by(Report.id.desc())
        .limit(20)
        .all()
    )
    return {
        "assets": [
            {
                "id": r.id,
                "business_id": r.business_id,
                "business_name": b_names.get(r.business_id, "Workspace") if r.business_id else "Workspace",
                "analysis_id": r.analysis_id,
                "asset_type": r.asset_type,
                "title": r.title,
                "description": r.description,
                "tags": r.tags or [],
                "filename": r.filename,
                "mime_type": r.mime_type,
                "size_bytes": r.size_bytes,
                "has_file": bool(r.stored_name),
                "content_text": r.content_text[:600] if r.content_text else "",
                "source_url": r.source_url,
                "created_at": _iso(r.created_at),
            }
            for r in rows
        ],
        "linked_reports": [
            {
                "id": rep.id,
                "analysis_id": rep.analysis_id,
                "business_name": bus.name,
                "format": rep.format,
                "created_at": _iso(rep.created_at),
            }
            for rep, _, bus in rep_rows
        ],
    }


@router.post("/assets", status_code=201)
def create_asset(data: AssetCreateIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    b = _owned_business_opt(data.business_id, db, current_user)
    if data.analysis_id:
        an = db.get(Analysis, data.analysis_id)
        if not an or an.owner_id != current_user.id:
            raise HTTPException(404, "Analysis not found")
    url = _safe_url(data.source_url) if data.source_url else ""
    clean_filename = ""
    stored_name = ""
    mime_type = ""
    size_bytes = 0

    if data.content_base64:
        clean_filename = sanitize_filename(data.filename)
        ext = Path(clean_filename).suffix.lower()
        if ext not in ALLOWED_ASSET_EXTS:
            raise HTTPException(422, f"File type '{ext or 'unknown'}' is not permitted. Allowed: {', '.join(sorted(ALLOWED_ASSET_EXTS))}.")
        try:
            raw = base64.b64decode(data.content_base64, validate=True)
        except Exception:
            raise HTTPException(422, "Invalid base64 upload payload.")
        if not raw or len(raw) > MAX_ASSET_BYTES:
            raise HTTPException(422, f"Asset file must be between 1 byte and {MAX_ASSET_BYTES // (1024 * 1024)} MB.")
        if ext in {".pdf"} and not raw.startswith(b"%PDF"):
            raise HTTPException(422, "File extension is .pdf, but header bytes are not a valid PDF.")
        if ext in {".docx", ".xlsx"} and not raw.startswith(b"PK\x03\x04"):
            raise HTTPException(422, f"File extension is {ext}, but content is not a valid OOXML archive.")
        if ext == ".png" and not raw.startswith(b"\x89PNG"):
            raise HTTPException(422, "Invalid PNG file signature.")
        if ext in {".jpg", ".jpeg"} and not raw.startswith(b"\xff\xd8\xff"):
            raise HTTPException(422, "Invalid JPEG file signature.")
        stored_name = f"{secrets.token_hex(16)}{ext}"
        dest = get_storage_root("assets") / stored_name
        dest.write_bytes(raw)
        mime_type = ALLOWED_ASSET_MIMES[ext]
        size_bytes = len(raw)
        extracted = extract_document_text(raw, ext, clean_filename)
    else:
        extracted = {"text": "", "truncated": False, "supports_gemini_binary": False, "note": ""}

    final_content_text = data.content_text.strip() or extracted["text"]

    ast = BusinessAsset(
        owner_id=current_user.id,
        business_id=b.id if b else None,
        analysis_id=data.analysis_id,
        asset_type="document" if stored_name else data.asset_type,
        title=data.title.strip(),
        description=data.description.strip(),
        tags=[t.strip()[:32] for t in data.tags if t.strip()],
        filename=clean_filename,
        stored_name=stored_name,
        mime_type=mime_type,
        size_bytes=size_bytes,
        content_text=final_content_text,
        source_url=url,
    )
    db.add(ast)
    db.flush()
    record_audit_event(db, "asset.created", f"Added asset '{ast.title}'", current_user, "asset", ast.id, {"has_file": bool(ast.stored_name)})
    db.commit()
    db.refresh(ast)
    return {
        "id": ast.id,
        "title": ast.title,
        "filename": ast.filename,
        "mime_type": ast.mime_type,
        "has_file": bool(ast.stored_name),
        "size_bytes": ast.size_bytes,
        "extracted_chars": len(final_content_text),
        "supports_gemini_binary": bool(extracted["supports_gemini_binary"]),
        "extract_note": extracted["note"],
    }


@router.get("/assets/{asset_id}/download")
def download_asset(asset_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    ast = db.get(BusinessAsset, asset_id)
    if not ast or ast.owner_id != current_user.id or not ast.stored_name:
        raise HTTPException(404, "Asset file not found")
    root = get_storage_root("assets").resolve()
    target = (root / Path(ast.stored_name).name).resolve()
    if root not in target.parents or not target.exists():
        raise HTTPException(404, "Stored file missing")
    return Response(
        content=target.read_bytes(),
        media_type=ast.mime_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{sanitize_filename(ast.filename)}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete("/assets/{asset_id}", status_code=204)
def delete_asset(asset_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    ast = db.get(BusinessAsset, asset_id)
    if not ast or ast.owner_id != current_user.id:
        raise HTTPException(404, "Asset not found")
    if ast.stored_name:
        root = get_storage_root("assets").resolve()
        target = (root / Path(ast.stored_name).name).resolve()
        if root in target.parents and target.exists():
            try:
                target.unlink()
            except OSError:
                pass
    db.delete(ast)
    db.commit()
    return Response(status_code=204)


# ---------------- SECURITY ----------------
@router.get("/security/overview")
def security_overview(request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    current_hash = _hash_token(raw_token) if raw_token else ""
    sessions = (
        db.query(UserSession)
        .filter(UserSession.user_id == current_user.id, UserSession.revoked_at.is_(None))
        .order_by(UserSession.last_seen_at.desc())
        .all()
    )
    events = (
        db.query(AuditEvent)
        .filter((AuditEvent.owner_id == current_user.id))
        .order_by(AuditEvent.id.desc())
        .limit(40)
        .all()
    )
    return {
        "posture": {
            "auth_enabled": True,
            "password_hashing": "scrypt (salted, constant-time verify)",
            "session_storage": "HttpOnly cookie + server-side hashed token",
            "csrf_protection": "X-CSRF-Token enforced on state-changing routes",
            "cookie_secure_flag": bool(settings.cookie_secure),
            "registration_open": bool(settings.allow_registration),
            "ai_rate_limiting": bool(settings.ai_rate_limit_enabled),
            "ai_rate_limit_per_minute": settings.ai_rate_limit_per_minute,
            "session_ttl_hours": settings.session_ttl_hours,
            "owner_isolation": "Server-side owner_id scoping on workspace APIs",
            "disclosure": "Covers application-level controls only. Does not include external penetration testing, antivirus, or real-time network threat monitoring.",
        },
        "active_sessions": [
            {
                "id": s.id,
                "is_current": bool(current_hash and s.token_hash == current_hash),
                "created_at": _iso(s.created_at),
                "last_seen_at": _iso(s.last_seen_at),
                "expires_at": _iso(s.expires_at),
            }
            for s in sessions
        ],
        "audit_events": [
            {
                "id": e.id,
                "event_type": e.event_type,
                "resource_type": e.resource_type,
                "summary": e.summary,
                "created_at": _iso(e.created_at),
            }
            for e in events
        ],
    }


@router.post("/security/sessions/{session_id}/revoke")
def revoke_session(session_id: int, request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    s = db.get(UserSession, session_id)
    if not s or s.user_id != current_user.id:
        raise HTTPException(404, "Session not found")
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if raw_token and s.token_hash == _hash_token(raw_token):
        raise HTTPException(409, "Use Sign Out to end your current active session.")
    s.revoked_at = now()
    record_audit_event(db, "session.revoked", f"Revoked session #{s.id}", current_user, "user_session", s.id)
    db.commit()
    return {"id": s.id, "revoked": True}


# ---------------- ACTION CENTER ----------------
class TaskCreateIn(BaseModel):
    business_id: int | None = Field(default=None, gt=0)
    analysis_id: int | None = Field(default=None, gt=0)
    phase: str = Field(default="immediate", pattern="^(immediate|short_term|medium_term)$")
    title: str = Field(min_length=2, max_length=300)
    description: str = Field(default="", max_length=2000)
    priority: str = Field(default="medium", pattern="^(low|medium|high)$")
    due_date: str | None = Field(default=None, max_length=10)
    source_type: str = Field(default="manual", pattern="^(manual|roadmap|opportunity|insight|pipeline)$")


class TaskUpdateIn(BaseModel):
    status: str | None = Field(default=None, pattern="^(not_started|in_progress|completed|blocked)$")
    priority: str | None = Field(default=None, pattern="^(low|medium|high)$")
    phase: str | None = Field(default=None, pattern="^(immediate|short_term|medium_term)$")
    due_date: str | None = Field(default=None, max_length=10)
    notes: str | None = Field(default=None, max_length=2000)
    completion_evidence: str | None = Field(default=None, max_length=1000)


@router.get("/tasks")
def list_all_tasks(business_id: int | None = None, status: str = "", source_type: str = "", db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    tq = db.query(ExecutionTask).filter(ExecutionTask.owner_id == current_user.id)
    if business_id is not None:
        _owned_business_opt(business_id, db, current_user)
        a_ids = [a.id for a in db.query(Analysis.id).filter_by(owner_id=current_user.id, business_id=business_id).all()]
        if a_ids:
            tq = tq.filter((ExecutionTask.business_id == business_id) | (ExecutionTask.analysis_id.in_(a_ids)))
        else:
            tq = tq.filter(ExecutionTask.business_id == business_id)
    if status:
        tq = tq.filter(ExecutionTask.status == status)
    if source_type:
        tq = tq.filter(ExecutionTask.source_type == source_type)
    rows = tq.order_by(ExecutionTask.updated_at.desc(), ExecutionTask.id.desc()).all()
    b_names = {b.id: b.name for b in db.query(Business.id, Business.name).filter(Business.owner_id == current_user.id).all()}
    return {
        "tasks": [
            {
                "id": t.id,
                "business_id": t.business_id,
                "business_name": b_names.get(t.business_id, "Workspace") if t.business_id else "Workspace",
                "analysis_id": t.analysis_id,
                "source_type": t.source_type or "roadmap",
                "source_id": t.source_id,
                "phase": t.phase,
                "title": t.title,
                "description": t.description or t.milestone_detail,
                "priority": t.priority,
                "due_date": t.due_date,
                "status": t.status,
                "notes": t.notes,
                "completion_evidence": t.completion_evidence,
                "completed_at": _iso(t.completed_at),
                "updated_at": _iso(t.updated_at),
            }
            for t in rows
        ],
        "counts": {
            "total": len(rows),
            "not_started": sum(1 for t in rows if t.status == "not_started"),
            "in_progress": sum(1 for t in rows if t.status == "in_progress"),
            "completed": sum(1 for t in rows if t.status == "completed"),
            "blocked": sum(1 for t in rows if t.status == "blocked"),
        },
    }


@router.post("/tasks", status_code=201)
def create_task(data: TaskCreateIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    b = _owned_business_opt(data.business_id, db, current_user)
    if data.analysis_id:
        an = db.get(Analysis, data.analysis_id)
        if not an or an.owner_id != current_user.id:
            raise HTTPException(404, "Analysis not found")
    t = ExecutionTask(
        owner_id=current_user.id,
        business_id=b.id if b else None,
        analysis_id=data.analysis_id,
        source_type=data.source_type,
        phase=data.phase,
        title=data.title.strip(),
        description=data.description.strip(),
        priority=data.priority,
        due_date=_check_date(data.due_date),
        status="not_started",
    )
    db.add(t)
    db.commit()
    db.refresh(t)
    return {"id": t.id, "title": t.title, "status": t.status}


@router.patch("/tasks/{task_id}")
def update_task(task_id: int, data: TaskUpdateIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    t = db.get(ExecutionTask, task_id)
    if not t or t.owner_id != current_user.id:
        raise HTTPException(404, "Task not found")
    if data.status:
        t.status = data.status
        t.completed_at = now() if data.status == "completed" else None
    if data.priority:
        t.priority = data.priority
    if data.phase:
        t.phase = data.phase
    if data.due_date is not None:
        t.due_date = _check_date(data.due_date)
    if data.notes is not None:
        t.notes = data.notes.strip()
    if data.completion_evidence is not None:
        t.completion_evidence = data.completion_evidence.strip()
    t.updated_at = now()
    db.commit()
    return {"id": t.id, "status": t.status, "completed_at": _iso(t.completed_at)}


@router.delete("/tasks/{task_id}", status_code=204)
def delete_task(task_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    t = db.get(ExecutionTask, task_id)
    if not t or t.owner_id != current_user.id:
        raise HTTPException(404, "Task not found")
    db.delete(t)
    db.commit()
    return Response(status_code=204)
