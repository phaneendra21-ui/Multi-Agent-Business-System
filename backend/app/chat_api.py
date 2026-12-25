"""Persistent user-owned conversation API for Stratwise."""
import json
from threading import Lock
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from app.auth import get_current_user
from app.database import get_db
from app.observability import check_ai_rate_limit
from pathlib import Path
from app.models import Analysis, BusinessAsset, Report, Scenario, FollowupTurn, ChatConversation, ChatMessage, User, now
from app.schemas import ChatContext, ChatCreate, ChatUpdate, ChatSend, BusinessOut
from app.services.data_import_service import get_storage_root
from app.services.document_extract import BINARY_GEMINI_MIMES, extract_document_text
from app.services.sample_analyses import get_sample, list_samples
from app.services.chat_answers import answer_chat, stream_chat_answer
from app.services.gemini_client import ProviderFailure

router = APIRouter(prefix="/api/chat", tags=["chat"], dependencies=[Depends(get_current_user)])
_reservation = Lock()


def resolve_context(db, selection: ChatContext, current_user: User):
    aid, rid, slug = selection.analysis_id, selection.report_id, selection.sample_slug
    if slug and (aid or rid):
        raise HTTPException(422, "Select a sample or a saved analysis, not both")
    if slug:
        try:
            sample = get_sample(slug)
        except KeyError:
            raise HTTPException(404, "Sample not found")
        return None, None, slug, "local", sample["business"]["name"]
    if rid:
        report = db.get(Report, rid)
        if not report:
            raise HTTPException(404, "Report not found")
        report_analysis = db.get(Analysis, report.analysis_id)
        if not report_analysis or report_analysis.owner_id != current_user.id:
            raise HTTPException(404, "Report not found")
        if aid and aid != report.analysis_id:
            raise HTTPException(422, "Report belongs to a different analysis")
        aid = report.analysis_id
    if aid:
        a = db.get(Analysis, aid)
        if not a or a.owner_id != current_user.id:
            raise HTTPException(404, "Analysis not found")
        if a.status != "completed":
            raise HTTPException(409, "Chat requires a completed analysis")
        profile = (a.result or {}).get("business_snapshot") or BusinessOut.model_validate(a.business).model_dump()
        return aid, rid, None, ("local" if a.mode == "demo" else "gemini"), profile["name"]
    return None, None, None, "gemini", "General discussion"


def context_data(db, c, current_user: User):
    if c.sample_slug:
        try:
            sample = get_sample(c.sample_slug)
        except KeyError:
            raise HTTPException(404, "Sample context is no longer available")
        return {
            "kind": "sample",
            "business": sample["business"],
            "result": sample["result"],
            "scenarios": sample.get("scenarios", []),
            "followups": sample.get("followups", []),
        }
    if not c.analysis_id:
        return None
    a = db.get(Analysis, c.analysis_id)
    if not a or a.owner_id != current_user.id or a.status != "completed":
        raise HTTPException(404, "Saved analysis context is no longer available")
    business = (a.result or {}).get("business_snapshot") or BusinessOut.model_validate(a.business).model_dump()
    scenarios = [
        {
            "id": s.id,
            "kind": s.kind,
            "label": s.label,
            "status": s.status,
            "business_profile": s.business_profile,
            "changed_fields": s.changed_fields,
            "affected_agents": s.affected_agents,
            "result": s.result,
        }
        for s in db.query(Scenario).filter_by(analysis_id=a.id).order_by(Scenario.id)
    ]
    followups = [
        {"question": t.question, "answer": t.answer, "scenario_id": t.scenario_id}
        for t in db.query(FollowupTurn).filter_by(analysis_id=a.id).order_by(FollowupTurn.id)
    ]
    reports = [
        {"id": r.id, "format": r.format, "created_at": r.created_at.isoformat()}
        for r in db.query(Report).filter_by(analysis_id=a.id).order_by(Report.id)
    ]
    return {
        "kind": "analysis",
        "analysis_id": a.id,
        "report_id": c.report_id,
        "mode": a.mode,
        "business": business,
        "result": a.result,
        "scenarios": scenarios,
        "followups": followups,
        "reports": reports,
    }


def conversation_label(db, c, current_user: User):
    if c.sample_slug:
        try:
            return get_sample(c.sample_slug)["business"]["name"] + " · Demo sample"
        except KeyError:
            return "Unavailable sample"
    if c.analysis_id:
        a = db.get(Analysis, c.analysis_id)
        if not a or a.owner_id != current_user.id:
            return "Unavailable analysis"
        p = (a.result or {}).get("business_snapshot") or {"name": a.business.name}
        return p["name"] + f" · Analysis #{a.id}" + (f" · Report #{c.report_id}" if c.report_id else "")
    return "General discussion"


def serialize(db, c, current_user: User, include_messages=False):
    out = {
        "id": c.id,
        "title": c.title,
        "analysis_id": c.analysis_id,
        "report_id": c.report_id,
        "sample_slug": c.sample_slug,
        "response_mode": c.response_mode,
        "context_label": conversation_label(db, c, current_user),
        "created_at": c.created_at.isoformat(),
        "updated_at": c.updated_at.isoformat(),
    }
    if include_messages:
        out["messages"] = [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "status": m.status,
                "error": m.error,
                "request_id": m.request_id,
                "context_label": m.context_label,
                "created_at": m.created_at.isoformat(),
            }
            for m in c.messages
        ]
    return out


def find(db, cid, current_user: User):
    c = db.get(ChatConversation, cid)
    if not c or c.owner_id != current_user.id:
        raise HTTPException(404, "Conversation not found")
    return c


def apply_context(db, c, selection, current_user: User, mode=None):
    aid, rid, slug, default, _ = resolve_context(db, selection, current_user)
    chosen = mode or default
    if chosen == "local" and default != "local":
        raise HTTPException(422, "Local answers require a demo analysis or sample")
    c.analysis_id, c.report_id, c.sample_slug, c.response_mode = aid, rid, slug, chosen


@router.get("/contexts")
def contexts(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rows = []
    for a in db.query(Analysis).filter_by(status="completed", owner_id=current_user.id).order_by(Analysis.id.desc()):
        name = ((a.result or {}).get("business_snapshot") or {}).get("name") or a.business.name
        reports = [
            {"id": r.id, "format": r.format}
            for r in db.query(Report).filter_by(analysis_id=a.id).order_by(Report.id.desc())
        ]
        rows.append({"analysis_id": a.id, "name": name, "mode": a.mode, "reports": reports})
    return {"analyses": rows, "samples": list_samples()}


@router.get("/conversations")
def conversations(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return [
        serialize(db, c, current_user)
        for c in db.query(ChatConversation)
        .filter_by(owner_id=current_user.id)
        .order_by(ChatConversation.updated_at.desc(), ChatConversation.id.desc())
    ]


@router.post("/conversations", status_code=201)
def create(data: ChatCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    c = ChatConversation(title=data.title.strip() or "New conversation", owner_id=current_user.id)
    apply_context(db, c, data, current_user, data.response_mode)
    db.add(c)
    db.commit()
    db.refresh(c)
    return serialize(db, c, current_user, True)


@router.get("/conversations/{cid}")
def get_conversation(cid: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return serialize(db, find(db, cid, current_user), current_user, True)


@router.patch("/conversations/{cid}")
def update(cid: int, data: ChatUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    c = find(db, cid, current_user)
    if any(m.status == "pending" for m in c.messages):
        raise HTTPException(409, "Wait for the pending response")
    if data.context is not None:
        apply_context(db, c, data.context, current_user, data.response_mode)
    elif data.response_mode:
        apply_context(
            db,
            c,
            ChatContext(analysis_id=c.analysis_id, report_id=c.report_id, sample_slug=c.sample_slug),
            current_user,
            data.response_mode,
        )
    if data.title is not None:
        if not data.title.strip():
            raise HTTPException(422, "Enter a conversation name")
        c.title = data.title.strip()
    c.updated_at = now()
    db.commit()
    return serialize(db, c, current_user, True)


@router.delete("/conversations/{cid}", status_code=204)
def delete(cid: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    c = find(db, cid, current_user)
    if any(m.status == "pending" for m in c.messages):
        raise HTTPException(409, "Wait for the pending response")
    db.delete(c)
    db.commit()
    return Response(status_code=204)


@router.post("/conversations/{cid}/messages")
def send(cid: int, data: ChatSend, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    question = data.content.strip()
    if not question:
        raise HTTPException(422, "Enter a message")
    request_id = str(data.request_id)
    with _reservation:
        c = find(db, cid, current_user)
        existing = db.query(ChatMessage).filter_by(conversation_id=cid, request_id=request_id).first()
        if existing:
            if existing.content != question:
                raise HTTPException(409, "Request ID was used for a different message")
            if existing.status == "completed":
                return serialize(db, c, current_user, True)
            if existing.status == "pending":
                raise HTTPException(409, "This message is still being answered")
        if db.query(ChatMessage).filter_by(conversation_id=cid, status="pending").first():
            raise HTTPException(409, "Wait for the pending response")
        context = context_data(db, c, current_user)
        docs, _ = _load_attached_documents(db, data.attached_asset_ids, current_user)
        if docs:
            context = dict(context) if context else {"kind": "documents"}
            context["attached_documents"] = docs
        history = [
            {"role": m.role, "content": m.content, "context": m.context_label}
            for m in c.messages
            if m.status == "completed"
        ]
        if existing:
            msg = existing
            msg.status = "pending"
            msg.error = ""
        else:
            msg = ChatMessage(
                conversation_id=cid,
                request_id=request_id,
                role="user",
                content=question,
                status="pending",
                context_label=conversation_label(db, c, current_user),
            )
            db.add(msg)
        label = conversation_label(db, c, current_user)
        mode = c.response_mode
        if mode == "gemini":
            check_ai_rate_limit("chat", current_user.id)
        if c.title == "New conversation":
            c.title = question[:70]
        c.updated_at = now()
        db.commit()
        db.refresh(msg)
    try:
        answer = answer_chat(mode, question, context, history)
    except Exception as exc:
        message = (
            str(exc)
            if isinstance(exc, (ProviderFailure, ValueError))
            else "The assistant could not respond. Please retry."
        )
        msg.status = "failed"
        msg.error = message
        db.commit()
        raise HTTPException(502, message) from None
    msg.status = "completed"
    db.add(ChatMessage(conversation_id=cid, role="assistant", content=answer, status="completed", context_label=label))
    c.updated_at = now()
    db.commit()
    db.refresh(c)
    return serialize(db, c, current_user, True)


def _load_attached_documents(db: Session, asset_ids: list[int], current_user: User) -> tuple[list[dict], list]:
    """Load owner-scoped BusinessAsset docs for grounded Chat / live Gemini analysis."""
    if not asset_ids:
        return [], []
    docs: list[dict] = []
    extra_parts: list = []
    assets_root = get_storage_root("assets").resolve()
    seen: set[int] = set()
    for aid in asset_ids[:3]:
        if aid in seen:
            continue
        seen.add(aid)
        ast = db.get(BusinessAsset, aid)
        if not ast or ast.owner_id != current_user.id:
            raise HTTPException(404, "Attached document not found")
        ext = Path(ast.filename or ast.stored_name or "").suffix.lower()
        text = (ast.content_text or "").strip()
        binary_attached = False
        if ast.stored_name:
            target = (assets_root / Path(ast.stored_name).name).resolve()
            if assets_root in target.parents and target.exists():
                if ext in BINARY_GEMINI_MIMES:
                    from google.genai import types
                    raw = target.read_bytes()
                    extra_parts.append(types.Part.from_bytes(data=raw, mime_type=BINARY_GEMINI_MIMES[ext]))
                    binary_attached = True
                elif not text:
                    extracted = extract_document_text(target.read_bytes(), ext, ast.filename)
                    text = extracted["text"]
        docs.append({
            "asset_id": ast.id,
            "title": ast.title,
            "filename": ast.filename,
            "mime_type": ast.mime_type,
            "extracted_text": text[:16_000] if text else "",
            "attached_as_binary": binary_attached,
        })
    return docs, extra_parts


@router.post("/conversations/{cid}/stream")
def stream_message(cid: int, data: ChatSend, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    question = data.content.strip()
    if not question:
        raise HTTPException(422, "Enter a message")
    request_id = str(data.request_id)
    with _reservation:
        c = find(db, cid, current_user)
        existing = db.query(ChatMessage).filter_by(conversation_id=cid, request_id=request_id).first()
        if existing:
            if existing.content != question:
                raise HTTPException(409, "Request ID was used for a different message")
            if existing.status == "completed":
                conv_data = serialize(db, c, current_user, True)
                def replay_done():
                    yield json.dumps({"type": "done", "conversation": conv_data}) + "\n"
                return StreamingResponse(replay_done(), media_type="application/x-ndjson")
            if existing.status == "pending":
                raise HTTPException(409, "This message is still being answered")
        if db.query(ChatMessage).filter_by(conversation_id=cid, status="pending").first():
            raise HTTPException(409, "Wait for the pending response")
        context = context_data(db, c, current_user)
        docs, extra_parts = _load_attached_documents(db, data.attached_asset_ids, current_user)
        if docs:
            context = dict(context) if context else {"kind": "documents"}
            context["attached_documents"] = docs
        history = [
            {"role": m.role, "content": m.content, "context": m.context_label}
            for m in c.messages
            if m.status == "completed"
        ]
        label = conversation_label(db, c, current_user)
        if docs:
            doc_names = ", ".join(d["filename"] or d["title"] for d in docs)
            label = f"{label} · Docs: {doc_names}"[:180]
        mode = c.response_mode
        if mode == "gemini":
            check_ai_rate_limit("chat", current_user.id)
        if existing:
            msg = existing
            msg.status = "pending"
            msg.error = ""
        else:
            msg = ChatMessage(
                conversation_id=cid,
                request_id=request_id,
                role="user",
                content=question,
                status="pending",
                context_label=label,
            )
            db.add(msg)
        if c.title == "New conversation":
            c.title = question[:70]
        c.updated_at = now()
        db.commit()
        db.refresh(msg)
        msg_id = msg.id

    def event_stream():
        parts: list[str] = []
        try:
            for delta in stream_chat_answer(mode, question, context, history, extra_parts=extra_parts):
                parts.append(delta)
                yield json.dumps({"type": "chunk", "delta": delta}) + "\n"
            full_answer = "".join(parts).strip()
            if not full_answer:
                raise ValueError("The provider returned an empty answer. Please retry.")
            user_msg = db.get(ChatMessage, msg_id)
            conv = db.get(ChatConversation, cid)
            if user_msg and conv:
                user_msg.status = "completed"
                user_msg.error = ""
                db.add(
                    ChatMessage(
                        conversation_id=cid,
                        role="assistant",
                        content=full_answer,
                        status="completed",
                        context_label=label,
                    )
                )
                conv.updated_at = now()
                db.commit()
                db.refresh(conv)
                yield json.dumps({"type": "done", "conversation": serialize(db, conv, current_user, True)}) + "\n"
        except GeneratorExit:
            user_msg = db.get(ChatMessage, msg_id)
            if user_msg and user_msg.status == "pending":
                user_msg.status = "failed"
                user_msg.error = "Generation was stopped before completion."
                db.commit()
            raise
        except Exception as exc:
            message = (
                str(exc)
                if isinstance(exc, (ProviderFailure, ValueError))
                else "The assistant could not respond. Please retry."
            )
            user_msg = db.get(ChatMessage, msg_id)
            conv = db.get(ChatConversation, cid)
            if user_msg:
                user_msg.status = "failed"
                user_msg.error = message
                db.commit()
            if conv:
                db.refresh(conv)
            yield json.dumps(
                {
                    "type": "error",
                    "detail": message,
                    "conversation": serialize(db, conv, current_user, True) if conv else None,
                }
            ) + "\n"

    return StreamingResponse(event_stream(), media_type="application/x-ndjson")


@router.post("/conversations/{cid}/regenerate")
def regenerate(cid: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    with _reservation:
        c = find(db, cid, current_user)
        if any(m.status == "pending" for m in c.messages):
            raise HTTPException(409, "Wait for the pending response")
        msgs = list(c.messages)
        if not msgs:
            raise HTTPException(422, "Nothing to regenerate yet")
        last_assistant = msgs[-1] if msgs[-1].role == "assistant" else None
        last_user = next((m for m in reversed(msgs) if m.role == "user"), None)
        if not last_user:
            raise HTTPException(422, "No user message found to regenerate from")
        context = context_data(db, c, current_user)
        cutoff_id = last_assistant.id if last_assistant else last_user.id
        history = [
            {"role": m.role, "content": m.content, "context": m.context_label}
            for m in msgs
            if m.status == "completed" and m.id < cutoff_id and m.id != last_user.id
        ]
        label = conversation_label(db, c, current_user)
        mode = c.response_mode
        if mode == "gemini":
            check_ai_rate_limit("chat", current_user.id)

    try:
        answer = answer_chat(mode, last_user.content, context, history)
    except Exception as exc:
        message = (
            str(exc)
            if isinstance(exc, (ProviderFailure, ValueError))
            else "The assistant could not regenerate a response. Please retry."
        )
        raise HTTPException(502, message) from None

    if last_assistant:
        last_assistant.content = answer
        last_assistant.context_label = label
    else:
        db.add(ChatMessage(conversation_id=cid, role="assistant", content=answer, status="completed", context_label=label))
    last_user.status = "completed"
    last_user.error = ""
    c.updated_at = now()
    db.commit()
    db.refresh(c)
    return serialize(db, c, current_user, True)
