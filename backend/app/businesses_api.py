"""Prompt 03: Business Portfolio and unified Business Profile context APIs."""
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session
from app.auth import get_current_user
from app.database import get_db
from app.models import (
    Analysis,
    Business,
    BusinessAsset,
    BusinessInsight,
    ChatConversation,
    ExecutionTask,
    MarketEntity,
    MarketOpportunity,
    NetworkRelationship,
    PerformanceKPI,
    PipelineItem,
    PriceObservation,
    Report,
    RevenueActual,
    RevenueStream,
    Scenario,
    User,
    now,
)
from app.services.audit import record_audit_event

router = APIRouter(prefix="/api/businesses", tags=["businesses-portfolio"])


class BusinessPatchIn(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    name: str | None = Field(default=None, min_length=2, max_length=160)
    idea: str | None = Field(default=None, min_length=12, max_length=10000)
    industry: str | None = Field(default=None, max_length=120)
    location: str | None = Field(default=None, max_length=160)
    target_customers: str | None = Field(default=None, max_length=1000)
    startup_budget: float | None = Field(default=None, ge=0)
    objectives: str | None = Field(default=None, max_length=2000)
    timeline: str | None = Field(default=None, max_length=120)
    context: str | None = Field(default=None, max_length=4000)
    stage: str | None = Field(default=None, pattern="^(idea|validating|pilot|operating|scaling|paused)$")
    business_model: str | None = Field(default=None, max_length=80)
    notes: str | None = Field(default=None, max_length=4000)


def _owned_business(business_id: int, db: Session, user: User) -> Business:
    b = db.get(Business, business_id)
    if not b or b.owner_id != user.id:
        raise HTTPException(404, "Business not found")
    return b


def _iso(dt: datetime | None) -> str | None:
    if not dt:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def _serialize_business(b: Business) -> dict:
    return {
        "id": b.id,
        "name": b.name,
        "idea": b.idea,
        "industry": b.industry,
        "location": b.location,
        "target_customers": b.target_customers,
        "startup_budget": b.startup_budget,
        "objectives": b.objectives,
        "timeline": b.timeline,
        "context": b.context,
        "stage": b.stage or "idea",
        "business_model": b.business_model or "",
        "notes": b.notes or "",
        "assumptions": b.assumptions or {},
        "market_sizing": b.market_sizing,
        "archived_at": _iso(b.archived_at),
        "created_at": _iso(b.created_at),
        "updated_at": _iso(b.updated_at or b.created_at),
    }


@router.get("/portfolio")
def list_portfolio(
    q: str = "",
    stage: str = "",
    industry: str = "",
    archived: str = "active",
    sort: str = "newest",
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if archived not in {"active", "archived", "all"}:
        raise HTTPException(422, "archived must be active, archived, or all")
    if sort not in {"newest", "oldest", "name_asc", "name_desc"}:
        raise HTTPException(422, "Invalid sort option")
    rows = (
        db.query(Business)
        .filter(Business.owner_id == current_user.id)
        .order_by(Business.created_at.desc(), Business.id.desc())
        .all()
    )
    industries = sorted({(b.industry or "").strip() for b in rows if (b.industry or "").strip()}, key=str.lower)

    q_low = q.strip().lower()
    ind_low = industry.strip().lower()
    filtered = []
    for b in rows:
        if archived == "active" and b.archived_at is not None:
            continue
        if archived == "archived" and b.archived_at is None:
            continue
        if stage and (b.stage or "idea") != stage:
            continue
        if ind_low and (b.industry or "").strip().lower() != ind_low:
            continue
        if q_low:
            hay = " ".join([b.name, b.industry, b.location, b.target_customers, b.idea]).lower()
            if q_low not in hay:
                continue
        filtered.append(b)

    b_ids = [b.id for b in filtered]
    analysis_map: dict[int, list[Analysis]] = {bid: [] for bid in b_ids}
    comp_counts: dict[int, int] = {}
    price_counts: dict[int, int] = {}
    opp_counts: dict[int, int] = {}
    insight_counts: dict[int, int] = {}
    rel_counts: dict[int, int] = {}
    task_counts: dict[int, int] = {}
    pipe_counts: dict[int, int] = {}
    asset_counts: dict[int, int] = {}
    rep_counts: dict[int, int] = {}
    chat_counts: dict[int, int] = {}

    if b_ids:
        all_analyses = (
            db.query(Analysis)
            .filter(Analysis.owner_id == current_user.id, Analysis.business_id.in_(b_ids))
            .order_by(Analysis.created_at.desc(), Analysis.id.desc())
            .all()
        )
        a_to_b: dict[int, int] = {}
        for a in all_analyses:
            analysis_map[a.business_id].append(a)
            a_to_b[a.id] = a.business_id
        a_ids = list(a_to_b.keys())
        if a_ids:
            for (aid,) in db.query(Report.analysis_id).filter(Report.analysis_id.in_(a_ids)).all():
                bid = a_to_b[aid]
                rep_counts[bid] = rep_counts.get(bid, 0) + 1
            for (aid,) in db.query(ChatConversation.analysis_id).filter(
                ChatConversation.owner_id == current_user.id,
                ChatConversation.analysis_id.in_(a_ids),
            ).all():
                bid = a_to_b[aid]
                chat_counts[bid] = chat_counts.get(bid, 0) + 1

        for (bid,) in db.query(MarketEntity.business_id).filter(MarketEntity.owner_id == current_user.id, MarketEntity.business_id.in_(b_ids)).all():
            comp_counts[bid] = comp_counts.get(bid, 0) + 1
        for (bid,) in db.query(PriceObservation.business_id).filter(PriceObservation.owner_id == current_user.id, PriceObservation.business_id.in_(b_ids)).all():
            price_counts[bid] = price_counts.get(bid, 0) + 1
        for (bid,) in db.query(MarketOpportunity.business_id).filter(MarketOpportunity.owner_id == current_user.id, MarketOpportunity.business_id.in_(b_ids)).all():
            opp_counts[bid] = opp_counts.get(bid, 0) + 1
        for (bid,) in db.query(BusinessInsight.business_id).filter(BusinessInsight.owner_id == current_user.id, BusinessInsight.business_id.in_(b_ids)).all():
            insight_counts[bid] = insight_counts.get(bid, 0) + 1
        for (bid,) in db.query(NetworkRelationship.business_id).filter(NetworkRelationship.owner_id == current_user.id, NetworkRelationship.business_id.in_(b_ids)).all():
            rel_counts[bid] = rel_counts.get(bid, 0) + 1
        for (bid,) in db.query(PipelineItem.business_id).filter(PipelineItem.owner_id == current_user.id, PipelineItem.business_id.in_(b_ids)).all():
            if bid:
                pipe_counts[bid] = pipe_counts.get(bid, 0) + 1
        for (bid,) in db.query(BusinessAsset.business_id).filter(BusinessAsset.owner_id == current_user.id, BusinessAsset.business_id.in_(b_ids)).all():
            if bid:
                asset_counts[bid] = asset_counts.get(bid, 0) + 1
        for t_bid, t_aid in db.query(ExecutionTask.business_id, ExecutionTask.analysis_id).filter(ExecutionTask.owner_id == current_user.id).all():
            resolved = t_bid or (a_to_b.get(t_aid) if t_aid else None)
            if resolved in task_counts or resolved in b_ids:
                task_counts[resolved] = task_counts.get(resolved, 0) + 1

    items = []
    for b in filtered:
        ans = analysis_map.get(b.id, [])
        latest = ans[0] if ans else None
        completed = next((a for a in ans if a.status == "completed"), None)
        latest_decision = (completed.result or {}).get("decision", {}).get("decision") if completed else None
        last_activity = _iso(latest.created_at) if latest else _iso(b.updated_at or b.created_at)
        data = _serialize_business(b)
        data.update({
            "analysis_count": len(ans),
            "completed_analysis_count": sum(1 for a in ans if a.status == "completed"),
            "latest_analysis_id": latest.id if latest else None,
            "latest_decision": latest_decision,
            "latest_mode": latest.mode if latest else None,
            "last_activity_at": last_activity,
            "competitor_count": comp_counts.get(b.id, 0),
            "price_observation_count": price_counts.get(b.id, 0),
            "opportunity_count": opp_counts.get(b.id, 0),
            "insight_count": insight_counts.get(b.id, 0),
            "relationship_count": rel_counts.get(b.id, 0),
            "task_count": task_counts.get(b.id, 0),
            "pipeline_count": pipe_counts.get(b.id, 0),
            "asset_count": asset_counts.get(b.id, 0),
            "report_count": rep_counts.get(b.id, 0),
            "chat_count": chat_counts.get(b.id, 0),
        })
        items.append(data)

    if sort == "oldest":
        items.sort(key=lambda x: (x["created_at"] or "", x["id"]))
    elif sort == "name_asc":
        items.sort(key=lambda x: ((x["name"] or "").lower(), x["id"]))
    elif sort == "name_desc":
        items.sort(key=lambda x: ((x["name"] or "").lower(), -x["id"]), reverse=True)

    return {
        "items": items,
        "total": len(items),
        "counts": {
            "total": len(rows),
            "active": sum(1 for b in rows if b.archived_at is None),
            "archived": sum(1 for b in rows if b.archived_at is not None),
        },
        "industries": industries,
    }


@router.get("/{business_id}/detail")
def get_business_detail(
    business_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    b = _owned_business(business_id, db, current_user)
    analyses = (
        db.query(Analysis)
        .filter(Analysis.owner_id == current_user.id, Analysis.business_id == b.id)
        .order_by(Analysis.created_at.desc(), Analysis.id.desc())
        .all()
    )
    a_ids = [a.id for a in analyses]
    reports = []
    scenarios = []
    chats = []
    if a_ids:
        for r in db.query(Report).filter(Report.analysis_id.in_(a_ids)).order_by(Report.created_at.desc()).all():
            reports.append({"id": r.id, "analysis_id": r.analysis_id, "format": r.format, "created_at": _iso(r.created_at)})
        for s in db.query(Scenario).filter(Scenario.analysis_id.in_(a_ids)).order_by(Scenario.created_at.desc()).all():
            scenarios.append({
                "id": s.id,
                "analysis_id": s.analysis_id,
                "kind": s.kind,
                "label": s.label,
                "status": s.status,
                "changed_fields": s.changed_fields or [],
                "decision": (s.result or {}).get("decision", {}).get("decision"),
                "created_at": _iso(s.created_at),
            })
        for c in db.query(ChatConversation).filter(ChatConversation.owner_id == current_user.id, ChatConversation.analysis_id.in_(a_ids)).order_by(ChatConversation.updated_at.desc()).all():
            chats.append({"id": c.id, "title": c.title, "analysis_id": c.analysis_id, "updated_at": _iso(c.updated_at)})

    entities = db.query(MarketEntity).filter_by(owner_id=current_user.id, business_id=b.id).order_by(MarketEntity.name).all()
    prices = db.query(PriceObservation).filter_by(owner_id=current_user.id, business_id=b.id).order_by(PriceObservation.observed_date.desc()).limit(30).all()
    opportunities = db.query(MarketOpportunity).filter_by(owner_id=current_user.id, business_id=b.id).order_by(MarketOpportunity.created_at.desc()).all()
    insights = db.query(BusinessInsight).filter_by(owner_id=current_user.id, business_id=b.id).order_by(BusinessInsight.created_at.desc()).all()
    relationships = db.query(NetworkRelationship).filter_by(owner_id=current_user.id, business_id=b.id).order_by(NetworkRelationship.created_at.desc()).all()
    kpis = db.query(PerformanceKPI).filter_by(owner_id=current_user.id, business_id=b.id).order_by(PerformanceKPI.name).all()
    streams = db.query(RevenueStream).filter_by(owner_id=current_user.id, business_id=b.id).order_by(RevenueStream.name).all()
    rev_actuals = db.query(RevenueActual).filter_by(owner_id=current_user.id, business_id=b.id).order_by(RevenueActual.period_date.desc()).limit(24).all()
    pipeline = db.query(PipelineItem).filter_by(owner_id=current_user.id, business_id=b.id).order_by(PipelineItem.updated_at.desc()).all()
    assets = db.query(BusinessAsset).filter_by(owner_id=current_user.id, business_id=b.id).order_by(BusinessAsset.created_at.desc()).all()
    tasks_q = db.query(ExecutionTask).filter(ExecutionTask.owner_id == current_user.id)
    if a_ids:
        tasks_q = tasks_q.filter((ExecutionTask.business_id == b.id) | (ExecutionTask.analysis_id.in_(a_ids)))
    else:
        tasks_q = tasks_q.filter(ExecutionTask.business_id == b.id)
    tasks = tasks_q.order_by(ExecutionTask.updated_at.desc()).all()

    return {
        "business": _serialize_business(b),
        "analyses": [
            {
                "id": a.id,
                "status": a.status,
                "mode": a.mode,
                "decision": (a.result or {}).get("decision", {}).get("decision"),
                "archived_at": _iso(a.archived_at),
                "created_at": _iso(a.created_at),
            }
            for a in analyses
        ],
        "scenarios": scenarios,
        "reports": reports,
        "conversations": chats,
        "market_entities": [
            {"id": e.id, "name": e.name, "entity_type": e.entity_type, "brand_key": e.brand_key, "location": e.location, "data_class": e.data_class}
            for e in entities
        ],
        "price_observations": [
            {"id": p.id, "entity_name": p.entity_name, "product_name": p.product_name, "channel": p.channel, "currency": p.currency, "price_value": p.price_value, "observed_date": p.observed_date, "data_class": p.data_class}
            for p in prices
        ],
        "opportunities": [
            {"id": o.id, "title": o.title, "segment": o.segment, "status": o.status, "data_class": o.data_class, "linked_task_id": o.linked_task_id}
            for o in opportunities
        ],
        "insights": [
            {"id": i.id, "title": i.title, "category": i.category, "data_class": i.data_class, "status": i.status, "freshness_date": i.freshness_date}
            for i in insights
        ],
        "relationships": [
            {"id": r.id, "entity_name": r.entity_name, "relationship_type": r.relationship_type, "origin": r.origin, "verification_status": r.verification_status}
            for r in relationships
        ],
        "kpis": [
            {"id": k.id, "name": k.name, "unit": k.unit, "period_type": k.period_type, "target_value": k.target_value}
            for k in kpis
        ],
        "revenue_streams": [
            {"id": s.id, "name": s.name, "pricing_model": s.pricing_model, "currency": s.currency, "unit_price": s.unit_price}
            for s in streams
        ],
        "revenue_actuals": [
            {"id": rv.id, "period_date": rv.period_date, "gross_revenue": rv.gross_revenue, "currency": rv.currency, "data_class": rv.data_class}
            for rv in rev_actuals
        ],
        "pipeline_items": [
            {"id": pi.id, "name": pi.name, "opportunity_type": pi.opportunity_type, "stage": pi.stage, "estimated_value": pi.estimated_value, "priority": pi.priority}
            for pi in pipeline
        ],
        "assets": [
            {"id": ast.id, "title": ast.title, "asset_type": ast.asset_type, "filename": ast.filename, "created_at": _iso(ast.created_at)}
            for ast in assets
        ],
        "tasks": [
            {"id": t.id, "title": t.title, "phase": t.phase, "priority": t.priority, "status": t.status, "source_type": t.source_type, "due_date": t.due_date}
            for t in tasks
        ],
    }


@router.patch("/{business_id}/metadata")
def patch_business(
    business_id: int,
    data: BusinessPatchIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    b = _owned_business(business_id, db, current_user)
    updates = data.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(b, k, v)
    b.updated_at = now()
    record_audit_event(db, "business.updated", f"Updated business '{b.name}'", current_user, "business", b.id, {"fields": list(updates.keys())})
    db.commit()
    db.refresh(b)
    return _serialize_business(b)


@router.post("/{business_id}/archive")
def archive_business(business_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    b = _owned_business(business_id, db, current_user)
    if b.archived_at is None:
        b.archived_at = now()
        b.updated_at = now()
        record_audit_event(db, "business.archived", f"Archived business '{b.name}'", current_user, "business", b.id)
        db.commit()
        db.refresh(b)
    return _serialize_business(b)


@router.post("/{business_id}/restore")
def restore_business(business_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    b = _owned_business(business_id, db, current_user)
    if b.archived_at is not None:
        b.archived_at = None
        b.updated_at = now()
        record_audit_event(db, "business.restored", f"Restored business '{b.name}'", current_user, "business", b.id)
        db.commit()
        db.refresh(b)
    return _serialize_business(b)
