"""Prompt 08: Network, Insights, Performance, and Revenue APIs."""
from datetime import date, datetime, timezone
from urllib.parse import urlsplit
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session
from app.auth import get_current_user
from app.database import get_db
from app.models import (
    Analysis,
    Business,
    BusinessInsight,
    ExecutionTask,
    MarketEntity,
    MarketOpportunity,
    MarketSignal,
    NetworkRelationship,
    PerformanceEntry,
    PerformanceKPI,
    RevenueActual,
    RevenueStream,
    User,
    now,
)
from app.services.audit import record_audit_event
from app.services.financial_analysis import calculate_financials

router = APIRouter(prefix="/api/growth", tags=["growth"])


def _owned_business(business_id: int, db: Session, user: User) -> Business:
    b = db.get(Business, business_id)
    if not b or b.owner_id != user.id:
        raise HTTPException(404, "Business not found")
    return b


def _safe_url(raw: str) -> str:
    s = (raw or "").strip()
    if not s:
        return ""
    p = urlsplit(s)
    if p.scheme.lower() not in {"http", "https"} or not p.hostname:
        raise HTTPException(422, "URL must start with http:// or https://")
    return s[:1000]


def _check_date(raw: str, required: bool = False) -> str:
    s = (raw or "").strip()
    if not s:
        if required:
            raise HTTPException(422, "Date is required (YYYY-MM-DD).")
        return ""
    try:
        date.fromisoformat(s[:10])
    except ValueError:
        raise HTTPException(422, "Date must use YYYY-MM-DD format.")
    return s[:10]


def _iso(dt: datetime | None) -> str | None:
    if not dt:
        return None
    return (dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt).isoformat()


# ---------------- NETWORK ----------------
VALID_VERIFY_STATES = ("unverified", "pending_verification", "verified", "rejected")


class RelationshipIn(BaseModel):
    business_id: int = Field(gt=0)
    entity_name: str = Field(min_length=2, max_length=200)
    relationship_type: str = Field(pattern="^(competitor|supplier|customer|distributor|partner|investor|advisor|industry_org)$")
    location: str = Field(default="", max_length=180)
    description: str = Field(default="", max_length=2000)
    business_relevance: str = Field(default="", max_length=1500)
    contact_person: str = Field(default="", max_length=160)
    contact_email: str = Field(default="", max_length=254)
    contact_phone: str = Field(default="", max_length=60)
    website: str = Field(default="", max_length=1000)
    relationship_owner: str = Field(default="", max_length=120)
    follow_up_date: str = Field(default="", max_length=10)
    tags: list[str] = Field(default_factory=list, max_length=12)
    notes: str = Field(default="", max_length=2000)
    source_title: str = Field(default="", max_length=300)
    source_url: str = Field(default="", max_length=1000)
    observed_date: str = Field(default="", max_length=10)
    linked_analysis_id: int | None = Field(default=None, gt=0)
    linked_recommendation: str = Field(default="", max_length=600)
    linked_market_signal_id: int | None = Field(default=None, gt=0)


class RelationshipUpdateIn(BaseModel):
    entity_name: str | None = Field(default=None, min_length=2, max_length=200)
    relationship_type: str | None = Field(default=None, pattern="^(competitor|supplier|customer|distributor|partner|investor|advisor|industry_org)$")
    location: str | None = Field(default=None, max_length=180)
    description: str | None = Field(default=None, max_length=2000)
    business_relevance: str | None = Field(default=None, max_length=1500)
    contact_person: str | None = Field(default=None, max_length=160)
    contact_email: str | None = Field(default=None, max_length=254)
    contact_phone: str | None = Field(default=None, max_length=60)
    website: str | None = Field(default=None, max_length=1000)
    relationship_owner: str | None = Field(default=None, max_length=120)
    follow_up_date: str | None = Field(default=None, max_length=10)
    tags: list[str] | None = Field(default=None, max_length=12)
    notes: str | None = Field(default=None, max_length=2000)
    source_title: str | None = Field(default=None, max_length=300)
    source_url: str | None = Field(default=None, max_length=1000)
    observed_date: str | None = Field(default=None, max_length=10)
    linked_analysis_id: int | None = Field(default=None)
    linked_recommendation: str | None = Field(default=None, max_length=600)
    linked_market_signal_id: int | None = Field(default=None)


class RelationshipVerifyIn(BaseModel):
    verification_status: str = Field(pattern="^(unverified|pending_verification|verified|rejected)$")
    verification_notes: str = Field(default="", max_length=1500)
    verification_source: str = Field(default="", max_length=500)


def _check_owned_links(
    db: Session,
    current_user: User,
    business_id: int,
    analysis_id: int | None,
    signal_id: int | None,
) -> tuple[Analysis | None, MarketSignal | None]:
    linked_a = None
    linked_s = None
    if analysis_id is not None:
        linked_a = db.get(Analysis, analysis_id)
        if not linked_a or linked_a.owner_id != current_user.id or linked_a.business_id != business_id:
            raise HTTPException(404, "Linked analysis not found for this business")
    if signal_id is not None:
        linked_s = db.get(MarketSignal, signal_id)
        if not linked_s or linked_s.owner_id != current_user.id or linked_s.business_id != business_id:
            raise HTTPException(404, "Linked market signal not found for this business")
    return linked_a, linked_s


def _serialize_rel(r: NetworkRelationship, b_names: dict[int, str], analyses_map: dict[int, Analysis] | None = None, signals_map: dict[int, MarketSignal] | None = None) -> dict:
    linked_a = analyses_map.get(r.linked_analysis_id) if (analyses_map and r.linked_analysis_id) else None
    linked_s = signals_map.get(r.linked_market_signal_id) if (signals_map and r.linked_market_signal_id) else None
    return {
        "id": r.id,
        "business_id": r.business_id,
        "business_name": b_names.get(r.business_id, ""),
        "entity_name": r.entity_name,
        "relationship_type": r.relationship_type,
        "location": r.location,
        "description": r.description or "",
        "business_relevance": r.business_relevance or "",
        "contact_person": r.contact_person or "",
        "contact_email": r.contact_email or "",
        "contact_phone": r.contact_phone or "",
        "website": r.website or "",
        "relationship_owner": r.relationship_owner or "",
        "follow_up_date": r.follow_up_date or "",
        "tags": r.tags or [],
        "notes": r.notes,
        "origin": r.origin,
        "source_title": r.source_title,
        "source_url": r.source_url,
        "verification_status": r.verification_status,
        "verification_notes": r.verification_notes or "",
        "verification_source": r.verification_source or "",
        "verified_at": _iso(r.verified_at) if r.verified_at else None,
        "observed_date": r.observed_date,
        "market_entity_id": r.market_entity_id,
        "linked_analysis_id": r.linked_analysis_id,
        "linked_analysis_summary": (
            {
                "id": linked_a.id,
                "decision": ((linked_a.result or {}).get("decision") or {}).get("decision") or linked_a.status,
                "mode": linked_a.mode,
                "created_at": _iso(linked_a.created_at),
            }
            if linked_a
            else None
        ),
        "linked_recommendation": r.linked_recommendation or "",
        "linked_market_signal_id": r.linked_market_signal_id,
        "linked_market_signal_summary": (
            {
                "id": linked_s.id,
                "title": linked_s.title,
                "source_domain": linked_s.source_domain,
                "source_url": linked_s.source_url,
            }
            if linked_s
            else None
        ),
        "archived_at": _iso(r.archived_at) if r.archived_at else None,
        "created_at": _iso(r.created_at),
        "updated_at": _iso(r.updated_at),
    }


@router.get("/network/summary")
def network_summary(business_id: int | None = None, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    q = db.query(NetworkRelationship).filter(NetworkRelationship.owner_id == current_user.id)
    if business_id is not None:
        _owned_business(business_id, db, current_user)
        q = q.filter(NetworkRelationship.business_id == business_id)
    rows = q.all()
    active = [r for r in rows if r.archived_at is None]
    archived = len(rows) - len(active)
    b_names = {b.id: b.name for b in db.query(Business.id, Business.name).filter(Business.owner_id == current_user.id).all()}
    by_type: dict[str, int] = {}
    by_business: dict[str, int] = {}
    counts = {"verified": 0, "pending_verification": 0, "unverified": 0, "rejected": 0}
    for r in active:
        by_type[r.relationship_type] = by_type.get(r.relationship_type, 0) + 1
        bn = b_names.get(r.business_id, f"Business #{r.business_id}")
        by_business[bn] = by_business.get(bn, 0) + 1
        st = r.verification_status if r.verification_status in counts else "unverified"
        counts[st] += 1
    return {
        "total": len(active),
        "archived": archived,
        **counts,
        "by_type": [{"type": k, "count": v} for k, v in sorted(by_type.items(), key=lambda x: (-x[1], x[0]))],
        "by_business": [{"business": k, "count": v} for k, v in sorted(by_business.items(), key=lambda x: (-x[1], x[0]))],
    }


@router.get("/network/options/{business_id}")
def network_link_options(business_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _owned_business(business_id, db, current_user)
    analyses = (
        db.query(Analysis)
        .filter(Analysis.owner_id == current_user.id, Analysis.business_id == business_id, Analysis.status == "completed")
        .order_by(Analysis.id.desc())
        .limit(20)
        .all()
    )
    signals = (
        db.query(MarketSignal)
        .filter(MarketSignal.owner_id == current_user.id, MarketSignal.business_id == business_id)
        .order_by(MarketSignal.id.desc())
        .limit(40)
        .all()
    )
    return {
        "analyses": [
            {
                "id": a.id,
                "decision": ((a.result or {}).get("decision") or {}).get("decision") or a.status,
                "mode": a.mode,
                "created_at": _iso(a.created_at),
                "priorities": [str(x) for x in (((a.result or {}).get("decision") or {}).get("priorities") or [])][:6],
                "requirements": [str(x) for x in ((((a.result or {}).get("agents") or {}).get("technology") or {}).get("requirements") or [])][:6],
            }
            for a in analyses
        ],
        "signals": [
            {"id": s.id, "title": s.title, "source_domain": s.source_domain, "source_url": s.source_url}
            for s in signals
        ],
    }


@router.get("/network")
def list_network(
    business_id: int | None = None,
    relationship_type: str = "",
    verification_status: str = "",
    location: str = "",
    include_archived: bool = False,
    sort: str = "newest",
    q: str = "",
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(NetworkRelationship).filter(NetworkRelationship.owner_id == current_user.id)
    if not include_archived:
        query = query.filter(NetworkRelationship.archived_at.is_(None))
    if business_id is not None:
        _owned_business(business_id, db, current_user)
        query = query.filter(NetworkRelationship.business_id == business_id)
    if relationship_type:
        query = query.filter(NetworkRelationship.relationship_type == relationship_type)
    if verification_status:
        query = query.filter(NetworkRelationship.verification_status == verification_status)
    rows = query.order_by(NetworkRelationship.id.desc()).all()
    loc_low = location.strip().lower()
    if loc_low:
        rows = [r for r in rows if loc_low in (r.location or "").lower()]
    q_low = q.strip().lower()
    if q_low:
        rows = [
            r for r in rows
            if q_low in f"{r.entity_name} {r.location} {r.notes} {r.description} {r.business_relevance} {r.contact_person} {' '.join(r.tags or [])}".lower()
        ]
    if sort == "oldest":
        rows.sort(key=lambda r: r.id)
    elif sort == "name_asc":
        rows.sort(key=lambda r: (r.entity_name or "").lower())
    elif sort == "follow_up":
        rows.sort(key=lambda r: (r.follow_up_date or "9999-99-99", r.entity_name.lower()))

    b_names = {b.id: b.name for b in db.query(Business.id, Business.name).filter(Business.owner_id == current_user.id).all()}
    a_ids = {r.linked_analysis_id for r in rows if r.linked_analysis_id}
    s_ids = {r.linked_market_signal_id for r in rows if r.linked_market_signal_id}
    a_map = {a.id: a for a in db.query(Analysis).filter(Analysis.owner_id == current_user.id, Analysis.id.in_(a_ids)).all()} if a_ids else {}
    s_map = {s.id: s for s in db.query(MarketSignal).filter(MarketSignal.owner_id == current_user.id, MarketSignal.id.in_(s_ids)).all()} if s_ids else {}
    return [_serialize_rel(r, b_names, a_map, s_map) for r in rows]


@router.get("/network/{rel_id}")
def get_relationship(rel_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rel = db.get(NetworkRelationship, rel_id)
    if not rel or rel.owner_id != current_user.id:
        raise HTTPException(404, "Relationship not found")
    b_names = {b.id: b.name for b in db.query(Business.id, Business.name).filter(Business.owner_id == current_user.id).all()}
    a_map = {}
    if rel.linked_analysis_id:
        a = db.get(Analysis, rel.linked_analysis_id)
        if a and a.owner_id == current_user.id:
            a_map[a.id] = a
    s_map = {}
    if rel.linked_market_signal_id:
        s = db.get(MarketSignal, rel.linked_market_signal_id)
        if s and s.owner_id == current_user.id:
            s_map[s.id] = s
    return _serialize_rel(rel, b_names, a_map, s_map)


@router.post("/network", status_code=201)
def create_relationship(data: RelationshipIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    b = _owned_business(data.business_id, db, current_user)
    url = _safe_url(data.source_url) if data.source_url else ""
    web = _safe_url(data.website) if data.website else ""
    obs = _check_date(data.observed_date)
    fu = _check_date(data.follow_up_date)
    _check_owned_links(db, current_user, b.id, data.linked_analysis_id, data.linked_market_signal_id)
    rel = NetworkRelationship(
        owner_id=current_user.id,
        business_id=b.id,
        entity_name=data.entity_name.strip(),
        relationship_type=data.relationship_type,
        location=data.location.strip(),
        description=data.description.strip(),
        business_relevance=data.business_relevance.strip(),
        contact_person=data.contact_person.strip(),
        contact_email=data.contact_email.strip(),
        contact_phone=data.contact_phone.strip(),
        website=web,
        relationship_owner=data.relationship_owner.strip(),
        follow_up_date=fu,
        tags=[t.strip()[:32] for t in data.tags if t.strip()],
        notes=data.notes.strip(),
        origin="user_supplied",
        source_title=data.source_title.strip(),
        source_url=url,
        verification_status="unverified",  # NEVER auto-verified on create
        observed_date=obs,
        linked_analysis_id=data.linked_analysis_id,
        linked_recommendation=data.linked_recommendation.strip(),
        linked_market_signal_id=data.linked_market_signal_id,
    )
    db.add(rel)
    db.commit()
    db.refresh(rel)
    return _serialize_rel(rel, {b.id: b.name})


@router.patch("/network/{rel_id}")
def update_relationship(rel_id: int, data: RelationshipUpdateIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rel = db.get(NetworkRelationship, rel_id)
    if not rel or rel.owner_id != current_user.id:
        raise HTTPException(404, "Relationship not found")
    payload = data.model_dump(exclude_unset=True)
    if "source_url" in payload:
        rel.source_url = _safe_url(payload["source_url"]) if payload["source_url"] else ""
    if "website" in payload:
        rel.website = _safe_url(payload["website"]) if payload["website"] else ""
    if "observed_date" in payload:
        rel.observed_date = _check_date(payload["observed_date"] or "")
    if "follow_up_date" in payload:
        rel.follow_up_date = _check_date(payload["follow_up_date"] or "")
    if "tags" in payload and payload["tags"] is not None:
        rel.tags = [t.strip()[:32] for t in payload["tags"] if t.strip()]
    for field in (
        "entity_name", "relationship_type", "location", "description", "business_relevance",
        "contact_person", "contact_email", "contact_phone", "relationship_owner",
        "notes", "source_title", "linked_recommendation",
    ):
        if field in payload and payload[field] is not None:
            setattr(rel, field, payload[field].strip() if isinstance(payload[field], str) else payload[field])

    next_a = payload["linked_analysis_id"] if "linked_analysis_id" in payload else rel.linked_analysis_id
    next_s = payload["linked_market_signal_id"] if "linked_market_signal_id" in payload else rel.linked_market_signal_id
    if "linked_analysis_id" in payload or "linked_market_signal_id" in payload:
        if next_a is not None and next_a <= 0:
            next_a = None
        if next_s is not None and next_s <= 0:
            next_s = None
        _check_owned_links(db, current_user, rel.business_id, next_a, next_s)
        rel.linked_analysis_id = next_a
        rel.linked_market_signal_id = next_s

    rel.updated_at = now()
    db.commit()
    db.refresh(rel)
    return get_relationship(rel_id, db, current_user)


@router.post("/network/{rel_id}/verify")
def verify_relationship(rel_id: int, data: RelationshipVerifyIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rel = db.get(NetworkRelationship, rel_id)
    if not rel or rel.owner_id != current_user.id:
        raise HTTPException(404, "Relationship not found")
    rel.verification_status = data.verification_status
    rel.verification_notes = data.verification_notes.strip()
    rel.verification_source = data.verification_source.strip()
    rel.verified_at = now() if data.verification_status == "verified" else None
    rel.updated_at = now()
    db.commit()
    return get_relationship(rel_id, db, current_user)


@router.post("/network/{rel_id}/archive")
def archive_relationship(rel_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rel = db.get(NetworkRelationship, rel_id)
    if not rel or rel.owner_id != current_user.id:
        raise HTTPException(404, "Relationship not found")
    rel.archived_at = now()
    rel.updated_at = now()
    db.commit()
    return get_relationship(rel_id, db, current_user)


@router.post("/network/{rel_id}/restore")
def restore_relationship(rel_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rel = db.get(NetworkRelationship, rel_id)
    if not rel or rel.owner_id != current_user.id:
        raise HTTPException(404, "Relationship not found")
    rel.archived_at = None
    rel.updated_at = now()
    db.commit()
    return get_relationship(rel_id, db, current_user)


@router.delete("/network/{rel_id}", status_code=204)
def delete_relationship(rel_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rel = db.get(NetworkRelationship, rel_id)
    if not rel or rel.owner_id != current_user.id:
        raise HTTPException(404, "Relationship not found")
    db.delete(rel)
    db.commit()
    return Response(status_code=204)


# ---------------- INSIGHTS ----------------
class InsightStatusIn(BaseModel):
    status: str = Field(pattern="^(new|reviewed|saved|dismissed|actioned)$")


class InsightCreateIn(BaseModel):
    business_id: int = Field(gt=0)
    category: str = Field(default="strategy", max_length=40)
    title: str = Field(min_length=3, max_length=260)
    summary: str = Field(min_length=3, max_length=2000)
    why_it_matters: str = Field(default="", max_length=1000)
    evidence_summary: str = Field(default="", max_length=1000)
    source_url: str = Field(default="", max_length=1000)
    data_class: str = Field(default="user_supplied", pattern="^(observed|user_supplied|calculated|estimated|forecast|ai_interpretation|demo)$")
    limitations: str = Field(default="", max_length=1000)
    suggested_action: str = Field(default="", max_length=600)


@router.get("/insights")
def list_insights(business_id: int | None = None, status: str = "", data_class: str = "", db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    q = db.query(BusinessInsight).filter(BusinessInsight.owner_id == current_user.id)
    if business_id is not None:
        _owned_business(business_id, db, current_user)
        q = q.filter(BusinessInsight.business_id == business_id)
    if status:
        q = q.filter(BusinessInsight.status == status)
    if data_class:
        q = q.filter(BusinessInsight.data_class == data_class)
    rows = q.order_by(BusinessInsight.id.desc()).all()
    b_names = {b.id: b.name for b in db.query(Business.id, Business.name).filter(Business.owner_id == current_user.id).all()}
    return [
        {
            "id": i.id,
            "business_id": i.business_id,
            "business_name": b_names.get(i.business_id, ""),
            "category": i.category,
            "title": i.title,
            "summary": i.summary,
            "why_it_matters": i.why_it_matters,
            "evidence_summary": i.evidence_summary,
            "source_url": i.source_url,
            "data_class": i.data_class,
            "limitations": i.limitations,
            "suggested_action": i.suggested_action,
            "freshness_date": i.freshness_date,
            "status": i.status,
            "linked_task_id": i.linked_task_id,
            "created_at": _iso(i.created_at),
        }
        for i in rows
    ]


@router.post("/insights", status_code=201)
def create_insight(data: InsightCreateIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    import hashlib
    b = _owned_business(data.business_id, db, current_user)
    url = _safe_url(data.source_url) if data.source_url else ""
    dkey = "manual:" + hashlib.sha256(data.title.strip().lower().encode()).hexdigest()[:24]
    existing = db.query(BusinessInsight).filter_by(owner_id=current_user.id, business_id=b.id, dedup_key=dkey).first()
    if existing:
        return {"id": existing.id, "duplicate": True, "title": existing.title}
    ins = BusinessInsight(
        owner_id=current_user.id,
        business_id=b.id,
        dedup_key=dkey,
        category=data.category,
        title=data.title.strip(),
        summary=data.summary.strip(),
        why_it_matters=data.why_it_matters.strip(),
        evidence_summary=data.evidence_summary.strip(),
        source_url=url,
        data_class=data.data_class,
        limitations=data.limitations.strip(),
        suggested_action=data.suggested_action.strip(),
        freshness_date=date.today().isoformat(),
        status="new",
    )
    db.add(ins)
    db.commit()
    db.refresh(ins)
    return {"id": ins.id, "duplicate": False, "title": ins.title}


@router.post("/insights/sync/{business_id}", status_code=201)
def sync_insights_for_business(business_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Derive deduplicated, grounded insights from existing analyses, opportunities, and financials."""
    b = _owned_business(business_id, db, current_user)
    added = 0
    existing_keys = {k for (k,) in db.query(BusinessInsight.dedup_key).filter_by(owner_id=current_user.id, business_id=b.id).all()}

    def add_if_new(dkey: str, **kwargs):
        nonlocal added
        if dkey in existing_keys:
            return
        existing_keys.add(dkey)
        db.add(BusinessInsight(owner_id=current_user.id, business_id=b.id, dedup_key=dkey, **kwargs))
        added += 1

    latest_a = (
        db.query(Analysis)
        .filter_by(owner_id=current_user.id, business_id=b.id, status="completed")
        .order_by(Analysis.id.desc())
        .first()
    )
    if latest_a and latest_a.result:
        dec = (latest_a.result or {}).get("decision") or {}
        if dec.get("decision"):
            add_if_new(
                f"analysis_decision:{latest_a.id}",
                category="decision",
                title=f"Latest decision: {dec['decision']}",
                summary=str(dec.get("summary") or (dec.get("rationale") or [""])[0] or "Derived from completed 7-agent evaluation.")[:1000],
                why_it_matters="Consolidated strategic stance across market, competitor, finance, and risk agents.",
                evidence_summary=f"Analysis #{latest_a.id} ({latest_a.mode} mode)",
                data_class="demo" if latest_a.mode == "demo" else "ai_interpretation",
                limitations="Demo mode outputs are illustrative hypotheses." if latest_a.mode == "demo" else "AI synthesis requires human verification before major commitments.",
                suggested_action=str((dec.get("priorities") or ["Review key assumptions and missing inputs."])[0])[:400],
                freshness_date=latest_a.created_at.date().isoformat(),
                status="new",
            )
        fin = ((latest_a.result or {}).get("agents") or {}).get("financial") or {}
        missing = fin.get("missing_inputs") or []
        if missing:
            add_if_new(
                f"analysis_missing_fin:{latest_a.id}",
                category="financial",
                title=f"{len(missing)} missing financial input(s) limit profitability certainty",
                summary="Missing inputs: " + ", ".join(str(m) for m in missing[:8]),
                why_it_matters="Deterministic cash runway and break-even metrics remain incomplete without these fields.",
                evidence_summary=f"Deterministic check on Analysis #{latest_a.id}",
                data_class="calculated",
                limitations="Missing values are never silently converted to zero.",
                suggested_action="Enter unit economics or import actuals via Data Studio.",
                freshness_date=latest_a.created_at.date().isoformat(),
                status="new",
            )

    for opp in db.query(MarketOpportunity).filter_by(owner_id=current_user.id, business_id=b.id).all():
        add_if_new(
            f"market_opp:{opp.id}",
            category="market",
            title=f"Opportunity: {opp.title}",
            summary=opp.rationale or opp.segment,
            why_it_matters=f"Segment: {opp.segment or 'Unspecified'}",
            evidence_summary=opp.evidence_summary or "Market Watch opportunity record.",
            source_url=(opp.source_urls or [""])[0] if opp.source_urls else "",
            data_class=opp.data_class,
            limitations=opp.uncertainty or "Requires customer validation before scaling.",
            suggested_action="Convert into an Action Center validation experiment.",
            freshness_date=opp.created_at.date().isoformat(),
            status="new",
        )

    db.commit()
    return {"added_insights": added, "business_id": b.id}


@router.patch("/insights/{insight_id}")
def update_insight_status(insight_id: int, data: InsightStatusIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    ins = db.get(BusinessInsight, insight_id)
    if not ins or ins.owner_id != current_user.id:
        raise HTTPException(404, "Insight not found")
    ins.status = data.status
    ins.updated_at = now()
    db.commit()
    return {"id": ins.id, "status": ins.status}


@router.delete("/insights/{insight_id}", status_code=204)
def delete_insight(insight_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    ins = db.get(BusinessInsight, insight_id)
    if not ins or ins.owner_id != current_user.id:
        raise HTTPException(404, "Insight not found")
    db.delete(ins)
    db.commit()
    return Response(status_code=204)


@router.post("/insights/{insight_id}/create-task", status_code=201)
def insight_to_task(insight_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    ins = db.get(BusinessInsight, insight_id)
    if not ins or ins.owner_id != current_user.id:
        raise HTTPException(404, "Insight not found")
    if ins.linked_task_id:
        ex = db.get(ExecutionTask, ins.linked_task_id)
        if ex and ex.owner_id == current_user.id:
            return {"task_id": ex.id, "already_existed": True}
    t = ExecutionTask(
        owner_id=current_user.id,
        business_id=ins.business_id,
        analysis_id=None,
        source_type="insight",
        source_id=ins.id,
        phase="immediate",
        title=(ins.suggested_action or f"Act on: {ins.title}")[:300],
        description=ins.summary[:1500],
        milestone_detail=ins.evidence_summary[:500],
        priority="medium",
        status="not_started",
    )
    db.add(t)
    db.flush()
    ins.linked_task_id = t.id
    ins.status = "actioned"
    ins.updated_at = now()
    record_audit_event(db, "insight.to_task", f"Created task from insight '{ins.title}'", current_user, "execution_task", t.id)
    db.commit()
    return {"task_id": t.id, "already_existed": False}


# ---------------- PERFORMANCE ----------------
class KPIIn(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    business_id: int = Field(gt=0)
    name: str = Field(min_length=2, max_length=160)
    unit: str = Field(default="count", max_length=40)
    period_type: str = Field(default="monthly", pattern="^(daily|weekly|monthly|quarterly)$")
    target_value: float | None = Field(default=None)
    direction: str = Field(default="higher_better", pattern="^(higher_better|lower_better)$")
    description: str = Field(default="", max_length=1000)


class KPIEntryIn(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    kpi_id: int = Field(gt=0)
    period_date: str = Field(min_length=10, max_length=10)
    value: float
    data_class: str = Field(default="actual", pattern="^(actual|calculated|projected|demo|imported)$")
    source_note: str = Field(default="", max_length=240)


@router.get("/performance")
def get_performance(business_id: int | None = None, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    kq = db.query(PerformanceKPI).filter(PerformanceKPI.owner_id == current_user.id)
    if business_id is not None:
        _owned_business(business_id, db, current_user)
        kq = kq.filter(PerformanceKPI.business_id == business_id)
    kpis = kq.order_by(PerformanceKPI.name).all()
    out = []
    for k in kpis:
        entries = db.query(PerformanceEntry).filter_by(owner_id=current_user.id, kpi_id=k.id).order_by(PerformanceEntry.period_date.asc()).all()
        latest = entries[-1] if entries else None
        prev = entries[-2] if len(entries) >= 2 else None
        delta = round(latest.value - prev.value, 4) if (latest and prev) else None
        pct_of_target = round((latest.value / k.target_value) * 100, 1) if (latest and k.target_value and k.target_value != 0) else None
        out.append({
            "id": k.id,
            "business_id": k.business_id,
            "name": k.name,
            "unit": k.unit,
            "period_type": k.period_type,
            "target_value": k.target_value,
            "direction": k.direction,
            "description": k.description,
            "latest_value": latest.value if latest else None,
            "latest_date": latest.period_date if latest else None,
            "latest_data_class": latest.data_class if latest else None,
            "period_delta": delta,
            "pct_of_target": pct_of_target,
            "entries": [
                {
                    "id": e.id,
                    "period_date": e.period_date,
                    "value": e.value,
                    "data_class": e.data_class,
                    "source_note": e.source_note,
                }
                for e in entries
            ],
        })
    return {"kpis": out}


@router.post("/performance/kpis", status_code=201)
def create_kpi(data: KPIIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    b = _owned_business(data.business_id, db, current_user)
    k = PerformanceKPI(
        owner_id=current_user.id,
        business_id=b.id,
        name=data.name.strip(),
        unit=data.unit.strip(),
        period_type=data.period_type,
        target_value=data.target_value,
        direction=data.direction,
        description=data.description.strip(),
    )
    db.add(k)
    db.commit()
    db.refresh(k)
    return {"id": k.id, "name": k.name, "unit": k.unit}


@router.post("/performance/entries", status_code=201)
def create_kpi_entry(data: KPIEntryIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    kpi = db.get(PerformanceKPI, data.kpi_id)
    if not kpi or kpi.owner_id != current_user.id:
        raise HTTPException(404, "KPI not found")
    pd = _check_date(data.period_date, required=True)
    e = PerformanceEntry(
        owner_id=current_user.id,
        business_id=kpi.business_id,
        kpi_id=kpi.id,
        period_date=pd,
        value=round(data.value, 4),
        data_class=data.data_class,
        source_note=data.source_note.strip(),
    )
    db.add(e)
    db.commit()
    db.refresh(e)
    return {"id": e.id, "kpi_id": e.kpi_id, "period_date": e.period_date, "value": e.value}


@router.delete("/performance/entries/{entry_id}", status_code=204)
def delete_kpi_entry(entry_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    e = db.get(PerformanceEntry, entry_id)
    if not e or e.owner_id != current_user.id:
        raise HTTPException(404, "KPI entry not found")
    db.delete(e)
    db.commit()
    return Response(status_code=204)


# ---------------- REVENUE ----------------
class RevenueStreamIn(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    business_id: int = Field(gt=0)
    name: str = Field(min_length=2, max_length=160)
    pricing_model: str = Field(default="unit_sale", max_length=64)
    currency: str = Field(default="INR", pattern="^(INR|USD|EUR|GBP|AED|SGD)$")
    unit_price: float | None = Field(default=None, ge=0)
    variable_cost_per_unit: float | None = Field(default=None, ge=0)
    notes: str = Field(default="", max_length=1000)


class RevenueActualIn(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    business_id: int = Field(gt=0)
    stream_id: int | None = Field(default=None, gt=0)
    period_date: str = Field(min_length=10, max_length=10)
    units: float | None = Field(default=None, ge=0)
    gross_revenue: float = Field(ge=0)
    variable_costs: float | None = Field(default=None, ge=0)
    fixed_costs: float | None = Field(default=None, ge=0)
    currency: str = Field(default="INR", pattern="^(INR|USD|EUR|GBP|AED|SGD)$")
    data_class: str = Field(default="actual", pattern="^(actual|estimated|forecast|imported|demo)$")
    source_note: str = Field(default="", max_length=240)


@router.get("/revenue")
def get_revenue(business_id: int | None = None, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    sq = db.query(RevenueStream).filter(RevenueStream.owner_id == current_user.id)
    aq = db.query(RevenueActual).filter(RevenueActual.owner_id == current_user.id)
    deterministic_model = None
    if business_id is not None:
        b = _owned_business(business_id, db, current_user)
        sq = sq.filter(RevenueStream.business_id == b.id)
        aq = aq.filter(RevenueActual.business_id == b.id)
        try:
            deterministic_model = calculate_financials({
                "name": b.name,
                "startup_budget": b.startup_budget,
                "assumptions": b.assumptions or {},
            })
        except Exception:
            deterministic_model = None

    streams = sq.order_by(RevenueStream.name).all()
    actuals = aq.order_by(RevenueActual.period_date.asc(), RevenueActual.id.asc()).all()
    s_names = {s.id: s.name for s in streams}

    total_actual_rev = sum(r.gross_revenue for r in actuals if r.data_class == "actual")
    total_imported_rev = sum(r.gross_revenue for r in actuals if r.data_class == "imported")
    total_var = sum(r.variable_costs for r in actuals if r.variable_costs is not None and r.data_class in {"actual", "imported"})
    total_fix = sum(r.fixed_costs for r in actuals if r.fixed_costs is not None and r.data_class in {"actual", "imported"})
    has_cost_inputs = any(r.variable_costs is not None or r.fixed_costs is not None for r in actuals)

    return {
        "streams": [
            {
                "id": s.id,
                "business_id": s.business_id,
                "name": s.name,
                "pricing_model": s.pricing_model,
                "currency": s.currency,
                "unit_price": s.unit_price,
                "variable_cost_per_unit": s.variable_cost_per_unit,
                "unit_contribution": round(s.unit_price - s.variable_cost_per_unit, 2) if (s.unit_price is not None and s.variable_cost_per_unit is not None) else None,
                "notes": s.notes,
            }
            for s in streams
        ],
        "actuals": [
            {
                "id": r.id,
                "business_id": r.business_id,
                "stream_id": r.stream_id,
                "stream_name": s_names.get(r.stream_id, "General"),
                "period_date": r.period_date,
                "units": r.units,
                "gross_revenue": r.gross_revenue,
                "variable_costs": r.variable_costs,
                "fixed_costs": r.fixed_costs,
                "contribution_margin": round(r.gross_revenue - r.variable_costs, 2) if r.variable_costs is not None else None,
                "operating_result": round(r.gross_revenue - (r.variable_costs or 0) - (r.fixed_costs or 0), 2) if (r.variable_costs is not None or r.fixed_costs is not None) else None,
                "currency": r.currency,
                "data_class": r.data_class,
                "source_note": r.source_note,
            }
            for r in actuals
        ],
        "summary": {
            "actual_gross_revenue": round(total_actual_rev, 2),
            "imported_gross_revenue": round(total_imported_rev, 2),
            "reported_variable_costs": round(total_var, 2) if has_cost_inputs else None,
            "reported_fixed_costs": round(total_fix, 2) if has_cost_inputs else None,
            "has_actual_entries": len(actuals) > 0,
        },
        "deterministic_model": deterministic_model,
    }


@router.post("/revenue/streams", status_code=201)
def create_stream(data: RevenueStreamIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    b = _owned_business(data.business_id, db, current_user)
    s = RevenueStream(
        owner_id=current_user.id,
        business_id=b.id,
        name=data.name.strip(),
        pricing_model=data.pricing_model.strip(),
        currency=data.currency,
        unit_price=data.unit_price,
        variable_cost_per_unit=data.variable_cost_per_unit,
        notes=data.notes.strip(),
    )
    db.add(s)
    db.commit()
    db.refresh(s)
    return {"id": s.id, "name": s.name}


@router.post("/revenue/actuals", status_code=201)
def create_revenue_actual(data: RevenueActualIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    b = _owned_business(data.business_id, db, current_user)
    if data.stream_id:
        st = db.get(RevenueStream, data.stream_id)
        if not st or st.owner_id != current_user.id or st.business_id != b.id:
            raise HTTPException(404, "Revenue stream not found for this business")
    pd = _check_date(data.period_date, required=True)
    r = RevenueActual(
        owner_id=current_user.id,
        business_id=b.id,
        stream_id=data.stream_id,
        period_date=pd,
        units=data.units,
        gross_revenue=round(data.gross_revenue, 2),
        variable_costs=round(data.variable_costs, 2) if data.variable_costs is not None else None,
        fixed_costs=round(data.fixed_costs, 2) if data.fixed_costs is not None else None,
        currency=data.currency,
        data_class=data.data_class,
        source_note=data.source_note.strip(),
    )
    db.add(r)
    db.commit()
    db.refresh(r)
    return {"id": r.id, "period_date": r.period_date, "gross_revenue": r.gross_revenue}


@router.delete("/revenue/actuals/{actual_id}", status_code=204)
def delete_revenue_actual(actual_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    r = db.get(RevenueActual, actual_id)
    if not r or r.owner_id != current_user.id:
        raise HTTPException(404, "Revenue record not found")
    db.delete(r)
    db.commit()
    return Response(status_code=204)
