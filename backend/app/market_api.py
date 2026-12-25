"""Prompts 04, 06, 07: Market Intelligence Data Engine, Market Watch, and Forecasting APIs."""
from datetime import date, datetime, timezone
from urllib.parse import urlsplit
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session
from app.auth import get_current_user
from app.config import settings
from app.database import get_db
from app.models import (
    Business,
    ExecutionTask,
    ForecastRun,
    MarketEntity,
    MarketOpportunity,
    MarketProduct,
    MarketSignal,
    PerformanceEntry,
    PerformanceKPI,
    PriceObservation,
    RevenueActual,
    SearchInterestObservation,
    User,
    now,
)
from app.observability import check_ai_rate_limit
from app.services.audit import record_audit_event
from app.services.forecast_service import run_time_series_forecast
from app.services.research_provider import TavilyResearchProvider

router = APIRouter(prefix="/api/market", tags=["market-watch"])


def _owned_business(business_id: int, db: Session, user: User) -> Business:
    b = db.get(Business, business_id)
    if not b or b.owner_id != user.id:
        raise HTTPException(404, "Business not found")
    return b


def _iso(dt: datetime | None) -> str | None:
    if not dt:
        return None
    return (dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt).isoformat()


def _safe_url(raw: str) -> str:
    s = (raw or "").strip()
    if not s:
        return ""
    p = urlsplit(s)
    if p.scheme.lower() not in {"http", "https"} or not p.hostname:
        raise HTTPException(422, "URL must start with http:// or https://")
    return s[:1000]


def _validate_iso_date(raw: str | None, required: bool = False) -> str:
    val = (raw or "").strip()
    if not val:
        if required:
            raise HTTPException(422, "Date is required (YYYY-MM-DD).")
        return ""
    try:
        date.fromisoformat(val[:10])
    except ValueError:
        raise HTTPException(422, "Date must use YYYY-MM-DD format.")
    return val[:10]


class MarketEntityIn(BaseModel):
    business_id: int = Field(gt=0)
    name: str = Field(min_length=2, max_length=180)
    entity_type: str = Field(default="direct", pattern="^(direct|indirect|substitute|benchmark|channel|platform|supplier|partner)$")
    brand_key: str = Field(default="", max_length=64)
    industry: str = Field(default="", max_length=120)
    location: str = Field(default="", max_length=180)
    description: str = Field(default="", max_length=1500)
    website_url: str = Field(default="", max_length=1000)
    data_class: str = Field(default="user_supplied", pattern="^(observed|user_supplied|demo)$")
    observed_at: str = Field(default="", max_length=32)


class MarketProductIn(BaseModel):
    business_id: int = Field(gt=0)
    entity_id: int | None = Field(default=None, gt=0)
    name: str = Field(min_length=1, max_length=200)
    category: str = Field(default="", max_length=120)
    sku_code: str = Field(default="", max_length=80)
    description: str = Field(default="", max_length=1000)
    source_ref: str = Field(default="", max_length=1000)
    data_class: str = Field(default="user_supplied", pattern="^(observed|user_supplied|demo)$")


class PriceObservationIn(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    business_id: int = Field(gt=0)
    entity_id: int | None = Field(default=None, gt=0)
    entity_name: str = Field(default="", max_length=180)
    product_name: str = Field(min_length=1, max_length=200)
    category: str = Field(default="", max_length=120)
    channel: str = Field(default="in_store", pattern="^(in_store|first_party_app|zomato|swiggy|amazon|flipkart|wholesale|other)$")
    currency: str = Field(default="INR", pattern="^(INR|USD|EUR|GBP|AED|SGD)$")
    price_value: float = Field(gt=0)
    price_type: str = Field(default="listed", max_length=24)
    geography: str = Field(default="", max_length=160)
    observed_date: str = Field(min_length=10, max_length=10)
    source_title: str = Field(default="", max_length=300)
    source_url: str = Field(default="", max_length=1000)
    data_class: str = Field(default="user_supplied", pattern="^(observed|user_supplied|demo)$")
    notes: str = Field(default="", max_length=1000)


class MarketOpportunityIn(BaseModel):
    business_id: int = Field(gt=0)
    title: str = Field(min_length=3, max_length=240)
    segment: str = Field(default="", max_length=160)
    rationale: str = Field(default="", max_length=2000)
    evidence_summary: str = Field(default="", max_length=2000)
    source_urls: list[str] = Field(default_factory=list, max_length=10)
    uncertainty: str = Field(default="", max_length=1000)
    data_class: str = Field(default="estimated", pattern="^(observed|user_supplied|estimated|demo)$")


class OpportunityStatusIn(BaseModel):
    status: str = Field(pattern="^(open|saved|dismissed|actioned)$")


class ForecastRequestIn(BaseModel):
    business_id: int = Field(gt=0)
    source_type: str = Field(pattern="^(revenue|kpi|price|search_interest)$")
    source_ref: str = Field(default="", max_length=200)
    horizon: int = Field(default=3, ge=1, le=12)


@router.get("/businesses/{business_id}/overview")
def market_overview(
    business_id: int,
    channel: str = "",
    entity_type: str = "",
    data_class: str = "",
    q: str = "",
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    b = _owned_business(business_id, db, current_user)
    entities = db.query(MarketEntity).filter_by(owner_id=current_user.id, business_id=b.id).order_by(MarketEntity.name).all()
    products = db.query(MarketProduct).filter_by(owner_id=current_user.id, business_id=b.id).order_by(MarketProduct.category, MarketProduct.name).all()
    prices = db.query(PriceObservation).filter_by(owner_id=current_user.id, business_id=b.id).order_by(PriceObservation.observed_date.desc(), PriceObservation.id.desc()).all()
    signals = db.query(MarketSignal).filter_by(owner_id=current_user.id, business_id=b.id).order_by(MarketSignal.id.desc()).all()
    search_rows = db.query(SearchInterestObservation).filter_by(owner_id=current_user.id, business_id=b.id).order_by(SearchInterestObservation.period_date.asc()).all()
    opportunities = db.query(MarketOpportunity).filter_by(owner_id=current_user.id, business_id=b.id).order_by(MarketOpportunity.created_at.desc()).all()

    q_low = q.strip().lower()
    if entity_type:
        entities = [e for e in entities if e.entity_type == entity_type]
    if data_class:
        entities = [e for e in entities if e.data_class == data_class]
        prices = [p for p in prices if p.data_class == data_class]
        signals = [s for s in signals if s.data_class == data_class]
        search_rows = [r for r in search_rows if r.data_class == data_class]
        opportunities = [o for o in opportunities if o.data_class == data_class]
    if channel:
        prices = [p for p in prices if p.channel == channel]
    if q_low:
        entities = [e for e in entities if q_low in f"{e.name} {e.location} {e.description}".lower()]
        products = [p for p in products if q_low in f"{p.name} {p.category}".lower()]
        prices = [p for p in prices if q_low in f"{p.entity_name} {p.product_name} {p.category}".lower()]
        signals = [s for s in signals if q_low in f"{s.title} {s.summary} {s.source_domain}".lower()]

    entity_by_id = {e.id: e for e in entities}

    # Build distinct SKU/menu breadth counts (never called bestsellers!)
    breadth_map: dict[str, dict] = {}
    for p in products:
        en = entity_by_id.get(p.entity_id) if p.entity_id else None
        key = en.name if en else (f"Entity #{p.entity_id}" if p.entity_id else "Unassigned")
        entry = breadth_map.setdefault(key, {
            "entity_name": key,
            "brand_key": en.brand_key if en else "",
            "entity_type": en.entity_type if en else "direct",
            "total_items": 0,
            "categories": {},
            "data_class": p.data_class,
        })
        entry["total_items"] += 1
        cat = p.category or "Uncategorized"
        entry["categories"][cat] = entry["categories"].get(cat, 0) + 1

    # Distinct price comparison matrix keeping in_store, first_party_app, zomato, swiggy, amazon, flipkart separate
    matrix_map: dict[tuple[str, str, str], dict] = {}
    for pr in prices:
        key = (pr.product_name, pr.entity_name or "Unnamed", pr.currency)
        row = matrix_map.setdefault(key, {
            "product_name": pr.product_name,
            "entity_name": pr.entity_name or "Unnamed",
            "category": pr.category,
            "currency": pr.currency,
            "data_class": pr.data_class,
            "channels": {},
            "latest_date": pr.observed_date,
        })
        existing = row["channels"].get(pr.channel)
        if not existing or pr.observed_date >= existing["observed_date"]:
            row["channels"][pr.channel] = {
                "price_value": pr.price_value,
                "observed_date": pr.observed_date,
                "price_type": pr.price_type,
                "source_url": pr.source_url,
                "data_class": pr.data_class,
            }
        if pr.observed_date > row["latest_date"]:
            row["latest_date"] = pr.observed_date

    # Check if there is multi-date history for price trend charts
    distinct_price_dates = sorted({p.observed_date for p in prices})

    return {
        "business": {"id": b.id, "name": b.name, "industry": b.industry, "location": b.location},
        "summary": {
            "entity_count": len(entities),
            "product_count": len(products),
            "price_observation_count": len(prices),
            "signal_count": len(signals),
            "search_interest_count": len(search_rows),
            "opportunity_count": len(opportunities),
            "distinct_price_dates": len(distinct_price_dates),
            "has_demo_data": any(
                x.data_class == "demo"
                for seq in (entities, products, prices, signals, search_rows, opportunities)
                for x in seq
            ),
            "has_tavily": bool(settings.tavily_api_key),
        },
        "entities": [
            {
                "id": e.id,
                "name": e.name,
                "entity_type": e.entity_type,
                "brand_key": e.brand_key,
                "industry": e.industry,
                "location": e.location,
                "description": e.description,
                "website_url": e.website_url,
                "origin": e.origin,
                "verification_status": e.verification_status,
                "data_class": e.data_class,
                "observed_at": e.observed_at,
                "created_at": _iso(e.created_at),
            }
            for e in entities
        ],
        "products": [
            {
                "id": p.id,
                "entity_id": p.entity_id,
                "entity_name": entity_by_id[p.entity_id].name if p.entity_id in entity_by_id else "",
                "name": p.name,
                "category": p.category,
                "sku_code": p.sku_code,
                "description": p.description,
                "source_ref": p.source_ref,
                "data_class": p.data_class,
            }
            for p in products
        ],
        "menu_breadth": sorted(breadth_map.values(), key=lambda x: x["total_items"], reverse=True),
        "price_observations": [
            {
                "id": p.id,
                "entity_id": p.entity_id,
                "entity_name": p.entity_name,
                "product_name": p.product_name,
                "category": p.category,
                "channel": p.channel,
                "currency": p.currency,
                "price_value": p.price_value,
                "price_type": p.price_type,
                "geography": p.geography,
                "observed_date": p.observed_date,
                "retrieved_at": _iso(p.retrieved_at),
                "source_type": p.source_type,
                "source_title": p.source_title,
                "source_url": p.source_url,
                "verification_status": p.verification_status,
                "data_class": p.data_class,
                "notes": p.notes,
            }
            for p in prices
        ],
        "price_matrix": list(matrix_map.values()),
        "signals": [
            {
                "id": s.id,
                "signal_type": s.signal_type,
                "title": s.title,
                "summary": s.summary,
                "geography": s.geography,
                "observed_date": s.observed_date,
                "published_date": s.published_date,
                "retrieved_at": _iso(s.retrieved_at),
                "source_title": s.source_title,
                "source_url": s.source_url,
                "source_domain": s.source_domain,
                "freshness_status": s.freshness_status,
                "verification_status": s.verification_status,
                "data_class": s.data_class,
            }
            for s in signals
        ],
        "search_interest": [
            {
                "id": r.id,
                "entity_name": r.entity_name,
                "provider": r.provider,
                "query": r.query,
                "geography": r.geography,
                "period_date": r.period_date,
                "interest_index": r.interest_index,
                "scale_note": r.scale_note,
                "source_ref": r.source_ref,
                "data_class": r.data_class,
            }
            for r in search_rows
        ],
        "opportunities": [
            {
                "id": o.id,
                "title": o.title,
                "segment": o.segment,
                "rationale": o.rationale,
                "evidence_summary": o.evidence_summary,
                "source_urls": o.source_urls or [],
                "uncertainty": o.uncertainty,
                "score_rubric": o.score_rubric or {},
                "status": o.status,
                "data_class": o.data_class,
                "linked_task_id": o.linked_task_id,
                "created_at": _iso(o.created_at),
            }
            for o in opportunities
        ],
    }


@router.post("/entities", status_code=201)
def create_entity(data: MarketEntityIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    b = _owned_business(data.business_id, db, current_user)
    url = _safe_url(data.website_url) if data.website_url else ""
    ent = MarketEntity(
        owner_id=current_user.id,
        business_id=b.id,
        name=data.name.strip(),
        entity_type=data.entity_type,
        brand_key=data.brand_key.strip().lower(),
        industry=data.industry.strip() or b.industry,
        location=data.location.strip() or b.location,
        description=data.description.strip(),
        website_url=url,
        origin="demo" if data.data_class == "demo" else "user_supplied",
        verification_status="demo_illustrative" if data.data_class == "demo" else ("source_linked" if url else "unverified"),
        data_class=data.data_class,
        observed_at=_validate_iso_date(data.observed_at) if data.observed_at else "",
    )
    db.add(ent)
    db.commit()
    db.refresh(ent)
    return {"id": ent.id, "name": ent.name, "entity_type": ent.entity_type, "brand_key": ent.brand_key, "data_class": ent.data_class}


@router.delete("/entities/{entity_id}", status_code=204)
def delete_entity(entity_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    ent = db.get(MarketEntity, entity_id)
    if not ent or ent.owner_id != current_user.id:
        raise HTTPException(404, "Market entity not found")
    db.query(MarketProduct).filter_by(entity_id=ent.id, owner_id=current_user.id).update({"entity_id": None}, synchronize_session=False)
    db.query(PriceObservation).filter_by(entity_id=ent.id, owner_id=current_user.id).update({"entity_id": None}, synchronize_session=False)
    db.delete(ent)
    db.commit()
    return Response(status_code=204)


@router.post("/products", status_code=201)
def create_product(data: MarketProductIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    b = _owned_business(data.business_id, db, current_user)
    if data.entity_id:
        ent = db.get(MarketEntity, data.entity_id)
        if not ent or ent.owner_id != current_user.id or ent.business_id != b.id:
            raise HTTPException(404, "Entity not found for this business")
    p = MarketProduct(
        owner_id=current_user.id,
        business_id=b.id,
        entity_id=data.entity_id,
        name=data.name.strip(),
        category=data.category.strip(),
        sku_code=data.sku_code.strip(),
        description=data.description.strip(),
        origin="demo" if data.data_class == "demo" else "user_supplied",
        source_ref=data.source_ref.strip(),
        data_class=data.data_class,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return {"id": p.id, "name": p.name, "category": p.category}


@router.delete("/products/{product_id}", status_code=204)
def delete_product(product_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    p = db.get(MarketProduct, product_id)
    if not p or p.owner_id != current_user.id:
        raise HTTPException(404, "Product not found")
    db.query(PriceObservation).filter_by(product_id=p.id, owner_id=current_user.id).update({"product_id": None}, synchronize_session=False)
    db.delete(p)
    db.commit()
    return Response(status_code=204)


@router.post("/prices", status_code=201)
def create_price(data: PriceObservationIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    b = _owned_business(data.business_id, db, current_user)
    obs_date = _validate_iso_date(data.observed_date, required=True)
    url = _safe_url(data.source_url) if data.source_url else ""
    ent_name = data.entity_name.strip()
    if data.entity_id:
        ent = db.get(MarketEntity, data.entity_id)
        if not ent or ent.owner_id != current_user.id or ent.business_id != b.id:
            raise HTTPException(404, "Entity not found for this business")
        if not ent_name:
            ent_name = ent.name
    pr = PriceObservation(
        owner_id=current_user.id,
        business_id=b.id,
        entity_id=data.entity_id,
        entity_name=ent_name,
        product_name=data.product_name.strip(),
        category=data.category.strip(),
        channel=data.channel,
        currency=data.currency,
        price_value=round(data.price_value, 4),
        price_type=data.price_type,
        geography=data.geography.strip() or b.location,
        observed_date=obs_date,
        source_type="demo" if data.data_class == "demo" else "user_supplied",
        source_title=data.source_title.strip(),
        source_url=url,
        verification_status="demo_illustrative" if data.data_class == "demo" else ("source_linked" if url else "unverified"),
        data_class=data.data_class,
        notes=data.notes.strip(),
    )
    db.add(pr)
    db.commit()
    db.refresh(pr)
    return {"id": pr.id, "product_name": pr.product_name, "channel": pr.channel, "price_value": pr.price_value, "observed_date": pr.observed_date}


@router.delete("/prices/{price_id}", status_code=204)
def delete_price(price_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    pr = db.get(PriceObservation, price_id)
    if not pr or pr.owner_id != current_user.id:
        raise HTTPException(404, "Price observation not found")
    db.delete(pr)
    db.commit()
    return Response(status_code=204)


@router.delete("/signals/{signal_id}", status_code=204)
def delete_signal(signal_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    sig = db.get(MarketSignal, signal_id)
    if not sig or sig.owner_id != current_user.id:
        raise HTTPException(404, "Market signal not found")
    db.delete(sig)
    db.commit()
    return Response(status_code=204)


@router.post("/opportunities", status_code=201)
def create_opportunity(data: MarketOpportunityIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    b = _owned_business(data.business_id, db, current_user)
    clean_urls = [_safe_url(u) for u in data.source_urls if u.strip()]
    opp = MarketOpportunity(
        owner_id=current_user.id,
        business_id=b.id,
        title=data.title.strip(),
        segment=data.segment.strip(),
        rationale=data.rationale.strip(),
        evidence_summary=data.evidence_summary.strip(),
        source_urls=clean_urls,
        uncertainty=data.uncertainty.strip(),
        score_rubric={
            "method": "qualitative_evidence_check",
            "has_source_urls": len(clean_urls) > 0,
            "source_count": len(clean_urls),
            "note": "No statistical certainty claimed; verify demand via local pilot or customer interviews.",
        },
        status="open",
        data_class=data.data_class,
    )
    db.add(opp)
    db.commit()
    db.refresh(opp)
    return {"id": opp.id, "title": opp.title, "status": opp.status}


@router.patch("/opportunities/{opp_id}")
def update_opportunity_status(opp_id: int, data: OpportunityStatusIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    opp = db.get(MarketOpportunity, opp_id)
    if not opp or opp.owner_id != current_user.id:
        raise HTTPException(404, "Opportunity not found")
    opp.status = data.status
    opp.updated_at = now()
    db.commit()
    return {"id": opp.id, "status": opp.status}


@router.delete("/opportunities/{opp_id}", status_code=204)
def delete_opportunity(opp_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    opp = db.get(MarketOpportunity, opp_id)
    if not opp or opp.owner_id != current_user.id:
        raise HTTPException(404, "Opportunity not found")
    db.delete(opp)
    db.commit()
    return Response(status_code=204)


@router.post("/opportunities/{opp_id}/create-task", status_code=201)
def opportunity_to_task(opp_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    opp = db.get(MarketOpportunity, opp_id)
    if not opp or opp.owner_id != current_user.id:
        raise HTTPException(404, "Opportunity not found")
    if opp.linked_task_id:
        existing = db.get(ExecutionTask, opp.linked_task_id)
        if existing and existing.owner_id == current_user.id:
            return {"task_id": existing.id, "already_existed": True, "title": existing.title}
    task = ExecutionTask(
        owner_id=current_user.id,
        business_id=opp.business_id,
        analysis_id=None,
        source_type="opportunity",
        source_id=opp.id,
        phase="immediate",
        title=f"Validate opportunity: {opp.title}"[:300],
        description=opp.rationale[:1500],
        milestone_detail=opp.evidence_summary[:500],
        priority="medium",
        status="not_started",
    )
    db.add(task)
    db.flush()
    opp.linked_task_id = task.id
    opp.status = "actioned"
    opp.updated_at = now()
    record_audit_event(db, "opportunity.to_task", f"Created task from opportunity '{opp.title}'", current_user, "execution_task", task.id)
    db.commit()
    return {"task_id": task.id, "already_existed": False, "title": task.title}


@router.post("/businesses/{business_id}/refresh-tavily", status_code=201)
def refresh_market_via_tavily(
    business_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Collect permitted live Tavily web signals without inventing prices or publication dates."""
    b = _owned_business(business_id, db, current_user)
    if not settings.tavily_api_key:
        raise HTTPException(400, "TAVILY_API_KEY is not configured on the server. Live web discovery requires Tavily.")
    check_ai_rate_limit("market_tavily", current_user.id)
    provider = TavilyResearchProvider()
    profile = {
        "name": b.name,
        "idea": b.idea,
        "industry": b.industry,
        "location": b.location,
        "target_customers": b.target_customers,
    }
    try:
        m_ctx = provider.market_context(profile)
        c_ctx = provider.competitor_context(profile)
    except Exception as exc:
        raise HTTPException(502, f"Live Tavily discovery failed: {type(exc).__name__}")

    existing_urls = {
        (s.source_url or "").rstrip("/").lower()
        for s in db.query(MarketSignal.source_url).filter_by(owner_id=current_user.id, business_id=b.id).all()
        if s.source_url
    }
    added = 0
    duplicates = 0
    for sig_type, sources in (("trend", m_ctx.get("sources") or []), ("news", c_ctx.get("sources") or [])):
        for src in sources:
            url = (src.get("url") or "").strip()
            norm = url.rstrip("/").lower()
            if norm and norm in existing_urls:
                duplicates += 1
                continue
            existing_urls.add(norm)
            db.add(MarketSignal(
                owner_id=current_user.id,
                business_id=b.id,
                signal_type=sig_type,
                title=str(src.get("title") or "Untitled source")[:300],
                summary=str(src.get("description") or "")[:2000],
                geography=b.location,
                observed_date=date.today().isoformat(),
                published_date=src.get("published_date"),  # Strictly None if not supplied by source
                source_title=str(src.get("title") or "")[:300],
                source_url=url[:1000],
                source_domain=str(src.get("source_domain") or "")[:180],
                freshness_status=str(src.get("recency_status") or "publication_date_unavailable"),
                verification_status="source_linked",
                data_class="observed",
            ))
            added += 1

    record_audit_event(db, "market.tavily_refresh", f"Refreshed market signals for '{b.name}' ({added} added, {duplicates} deduplicated)", current_user, "business", b.id)
    db.commit()
    return {
        "added_signals": added,
        "deduplicated": duplicates,
        "note": "Web snippets retrieved via Tavily are stored as observed, unverified third-party signals. Prices, rankings, and missing publication dates are never fabricated.",
    }


@router.post("/businesses/{business_id}/load-demo-pilot", status_code=201)
def load_burger_shop_demo_pilot(
    business_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Explicit user-triggered illustrative pilot dataset (strictly labelled data_class='demo')."""
    b = _owned_business(business_id, db, current_user)
    existing_demo = db.query(MarketEntity).filter_by(owner_id=current_user.id, business_id=b.id, data_class="demo").count()
    if existing_demo > 0:
        return {"already_loaded": True, "added_entities": 0, "message": "Illustrative demo pilot is already loaded for this business."}

    # Ensure accurate classification: national chains = benchmark/indirect, KFC = substitute, Zomato/Swiggy = channel
    ind_low = f"{b.industry} {b.idea} {b.name}".lower()
    if "edu" in ind_low or "learn" in ind_low:
        seed_entities = [
            ("Udemy", "benchmark", "udemy", "Online learning benchmark platform", "demo"),
            ("Coursera", "benchmark", "coursera", "Structured certification & degree platform", "demo"),
            ("HackerRank", "substitute", "hackerrank", "Technical assessment & practice platform", "demo"),
        ]
        seed_products = []
        seed_prices = []
        seed_opps = [
            ("Curriculum-aligned school cohort pilots", "Secondary schools", "Illustrative gap: adaptive dashboards paired with regional exam boards.", "Requires direct school interviews to validate."),
        ]
    elif "pack" in ind_low or "sustain" in ind_low:
        seed_entities = [
            ("Regional Molded-Fiber Supplier (Illustrative)", "direct", "packaging", "Illustrative B2B molded-fiber packaging peer", "demo"),
            ("Traditional Plastic Packaging Vendor (Illustrative)", "substitute", "packaging", "Lower unit-cost incumbent substitute", "demo"),
            ("Amazon Business", "channel", "amazon", "B2B discovery & bulk order marketplace channel", "demo"),
        ]
        seed_products = []
        seed_prices = []
        seed_opps = [
            ("QSR moisture-resistant takeaway containers", "Foodservice B2B", "Illustrative opportunity to test leak resistance with 5 local kitchens.", "Certification and sample testing required before scaling."),
        ]
    elif "grocery" in ind_low or "campus" in ind_low or "cart" in ind_low or "commerce" in ind_low:
        seed_entities = [
            ("Amazon", "platform", "amazon", "Horizontal e-commerce & grocery marketplace", "demo"),
            ("Flipkart", "platform", "flipkart", "Horizontal e-commerce marketplace", "demo"),
            ("Local Campus Kirana (Illustrative)", "direct", "store", "Neighborhood convenience store peer", "demo"),
        ]
        seed_products = []
        seed_prices = []
        seed_opps = [
            ("Scheduled hostel-gate weekly bundles", "Student cohorts", "Illustrative gap: batch delivery lowers last-mile cost vs instant apps.", "Validate repeat weekly basket size with one campus pilot."),
        ]
    else:
        # Default Burger Shop — RT Nagar pilot
        seed_entities = [
            ("McDonald's", "benchmark", "mcdonalds", "National QSR benchmark chain (verify nearest RT Nagar outlet distance before claiming direct overlap)", "demo"),
            ("Burger King", "benchmark", "burgerking", "National burger QSR benchmark chain", "demo"),
            ("KFC", "substitute", "kfc", "Adjacent fried-chicken QSR substitute (not a direct burger specialist)", "demo"),
            ("Local Smash Grill (Illustrative)", "direct", "burger", "Illustrative placeholder representing a verified independent RT Nagar burger peer", "demo"),
            ("Zomato", "channel", "zomato", "Food discovery & delivery channel (not a competing restaurant)", "demo"),
            ("Swiggy", "channel", "swiggy", "Food discovery & delivery channel (not a competing restaurant)", "demo"),
        ]
        seed_products = [
            ("McDonald's", "McAloo Tikki Burger", "Veg Burger"),
            ("McDonald's", "McCrispy Chicken Burger", "Chicken Burger"),
            ("McDonald's", "Peri Peri Fries (M)", "Sides"),
            ("Burger King", "Crispy Veg Burger", "Veg Burger"),
            ("Burger King", "Whopper Chicken", "Chicken Burger"),
            ("Burger King", "King Fries (M)", "Sides"),
            ("KFC", "Classic Zinger Burger", "Chicken Burger"),
            ("KFC", "Hot Wings (6 pc)", "Sides"),
            ("Local Smash Grill (Illustrative)", "Classic Smash Burger", "Chicken Burger"),
            ("Local Smash Grill (Illustrative)", "Paneer Crunch Burger", "Veg Burger"),
        ]
        seed_prices = [
            ("McDonald's", "McCrispy Chicken Burger", "Chicken Burger", "in_store", 189, "2026-10-01"),
            ("McDonald's", "McCrispy Chicken Burger", "Chicken Burger", "zomato", 229, "2026-10-01"),
            ("McDonald's", "McCrispy Chicken Burger", "Chicken Burger", "swiggy", 235, "2026-10-01"),
            ("Burger King", "Crispy Veg Burger", "Veg Burger", "in_store", 70, "2026-10-01"),
            ("Burger King", "Crispy Veg Burger", "Veg Burger", "zomato", 89, "2026-10-01"),
            ("Burger King", "Crispy Veg Burger", "Veg Burger", "swiggy", 92, "2026-10-01"),
            ("Burger King", "Whopper Chicken", "Chicken Burger", "in_store", 209, "2026-10-01"),
            ("Burger King", "Whopper Chicken", "Chicken Burger", "zomato", 249, "2026-10-01"),
            ("Burger King", "Whopper Chicken", "Chicken Burger", "swiggy", 249, "2026-10-01"),
            ("KFC", "Classic Zinger Burger", "Chicken Burger", "in_store", 209, "2026-10-01"),
            ("KFC", "Classic Zinger Burger", "Chicken Burger", "zomato", 249, "2026-10-01"),
            ("KFC", "Classic Zinger Burger", "Chicken Burger", "swiggy", 245, "2026-10-01"),
            ("Local Smash Grill (Illustrative)", "Classic Smash Burger", "Chicken Burger", "in_store", 179, "2026-10-01"),
            ("Local Smash Grill (Illustrative)", "Classic Smash Burger", "Chicken Burger", "zomato", 219, "2026-10-01"),
            ("Local Smash Grill (Illustrative)", "Classic Smash Burger", "Chicken Burger", "swiggy", 219, "2026-10-01"),
        ]
        seed_opps = [
            ("Late-evening combo under ₹249 for direct walk-in orders", "Students & young professionals", "Illustrative gap: aggregator markups raise delivered burger meals 18-25% above counter prices.", "DEMO ONLY — verify local RT Nagar counter prices and packaging cost before launching."),
            ("First-party WhatsApp/pickup pre-order to preserve margin", "Repeat neighborhood customers", "Illustrative channel opportunity keeping commission-free direct pickup separate from Zomato/Swiggy.", "DEMO ONLY — validate order volume before building app tooling."),
        ]

    ent_map = {}
    for name, etype, bkey, desc, dclass in seed_entities:
        ent = MarketEntity(
            owner_id=current_user.id,
            business_id=b.id,
            name=name,
            entity_type=etype,
            brand_key=bkey,
            industry=b.industry,
            location=b.location or "RT Nagar, Bengaluru",
            description=desc,
            origin="demo",
            verification_status="demo_illustrative",
            data_class=dclass,
            observed_at="2026-10-01",
        )
        db.add(ent)
        db.flush()
        ent_map[name] = ent

    for ename, pname, cat in seed_products:
        ent = ent_map.get(ename)
        db.add(MarketProduct(
            owner_id=current_user.id,
            business_id=b.id,
            entity_id=ent.id if ent else None,
            name=pname,
            category=cat,
            origin="demo",
            source_ref="Illustrative pilot dataset — verify against current menus",
            data_class="demo",
        ))

    for ename, pname, cat, chan, price, obs_date in seed_prices:
        ent = ent_map.get(ename)
        db.add(PriceObservation(
            owner_id=current_user.id,
            business_id=b.id,
            entity_id=ent.id if ent else None,
            entity_name=ename,
            product_name=pname,
            category=cat,
            channel=chan,
            currency="INR",
            price_value=price,
            price_type="illustrative",
            geography=b.location or "RT Nagar, Bengaluru",
            observed_date=obs_date,
            source_type="demo",
            source_title="DEMO DATA — Illustrative pilot observation (not verified live pricing)",
            verification_status="demo_illustrative",
            data_class="demo",
            notes="Replace with real observed counter/app prices or Data Studio CSV import.",
        ))

    for title, seg, rat, unc in seed_opps:
        db.add(MarketOpportunity(
            owner_id=current_user.id,
            business_id=b.id,
            title=title,
            segment=seg,
            rationale=rat,
            evidence_summary="Illustrative pilot hypothesis — zero live verified sources attached.",
            source_urls=[],
            uncertainty=unc,
            score_rubric={"method": "demo_illustrative", "source_count": 0},
            status="open",
            data_class="demo",
        ))

    db.commit()
    return {
        "already_loaded": False,
        "added_entities": len(seed_entities),
        "added_products": len(seed_products),
        "added_prices": len(seed_prices),
        "added_opportunities": len(seed_opps),
        "message": "Loaded clearly labelled DEMO illustrative pilot records. Import real CSV/XLSX data or run Tavily discovery to replace with observed evidence.",
    }


@router.get("/businesses/{business_id}/forecast-sources")
def list_forecast_sources(business_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    b = _owned_business(business_id, db, current_user)
    rev_count = db.query(RevenueActual).filter_by(owner_id=current_user.id, business_id=b.id).count()
    kpis = db.query(PerformanceKPI).filter_by(owner_id=current_user.id, business_id=b.id).all()
    kpi_sources = [
        {"ref": str(k.id), "label": f"{k.name} ({k.unit})", "count": db.query(PerformanceEntry).filter_by(owner_id=current_user.id, kpi_id=k.id).count()}
        for k in kpis
    ]
    price_prods = {}
    for p in db.query(PriceObservation).filter_by(owner_id=current_user.id, business_id=b.id).all():
        key = f"{p.entity_name}|{p.product_name}|{p.channel}"
        price_prods[key] = price_prods.get(key, 0) + 1
    search_ents = {}
    for s in db.query(SearchInterestObservation).filter_by(owner_id=current_user.id, business_id=b.id).all():
        search_ents[s.entity_name] = search_ents.get(s.entity_name, 0) + 1
    return {
        "revenue": [{"ref": "all", "label": "Total gross revenue", "count": rev_count}],
        "kpi": kpi_sources,
        "price": [{"ref": k, "label": k.replace("|", " · "), "count": v} for k, v in sorted(price_prods.items())],
        "search_interest": [{"ref": k, "label": f"Relative index: {k}", "count": v} for k, v in sorted(search_ents.items())],
    }


@router.post("/forecasts/run")
def run_forecast(data: ForecastRequestIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    b = _owned_business(data.business_id, db, current_user)
    observations: list[dict] = []
    metric_label = ""
    unit = "INR"

    if data.source_type == "revenue":
        rows = db.query(RevenueActual).filter_by(owner_id=current_user.id, business_id=b.id).order_by(RevenueActual.period_date.asc()).all()
        by_date: dict[str, float] = {}
        for r in rows:
            by_date[r.period_date] = by_date.get(r.period_date, 0.0) + float(r.gross_revenue)
        observations = [{"date": d, "value": v} for d, v in sorted(by_date.items())]
        metric_label = "Gross Revenue"
        unit = rows[0].currency if rows else "INR"
    elif data.source_type == "kpi":
        try:
            kpi_id = int(data.source_ref)
        except ValueError:
            raise HTTPException(422, "Select a valid KPI.")
        kpi = db.get(PerformanceKPI, kpi_id)
        if not kpi or kpi.owner_id != current_user.id or kpi.business_id != b.id:
            raise HTTPException(404, "KPI not found")
        rows = db.query(PerformanceEntry).filter_by(owner_id=current_user.id, kpi_id=kpi.id).order_by(PerformanceEntry.period_date.asc()).all()
        observations = [{"date": r.period_date, "value": r.value} for r in rows]
        metric_label = kpi.name
        unit = kpi.unit
    elif data.source_type == "price":
        parts = data.source_ref.split("|")
        if len(parts) != 3:
            raise HTTPException(422, "Select a valid product & channel series.")
        ename, pname, chan = parts
        rows = (
            db.query(PriceObservation)
            .filter_by(owner_id=current_user.id, business_id=b.id, entity_name=ename, product_name=pname, channel=chan)
            .order_by(PriceObservation.observed_date.asc())
            .all()
        )
        observations = [{"date": r.observed_date, "value": r.price_value} for r in rows]
        metric_label = f"{pname} ({ename}, {chan})"
        unit = rows[0].currency if rows else "INR"
    else:
        rows = (
            db.query(SearchInterestObservation)
            .filter_by(owner_id=current_user.id, business_id=b.id, entity_name=data.source_ref)
            .order_by(SearchInterestObservation.period_date.asc())
            .all()
        )
        observations = [{"date": r.period_date, "value": r.interest_index} for r in rows]
        metric_label = f"Relative Search Interest: {data.source_ref}"
        unit = "index (0-100)"

    result = run_time_series_forecast(observations, metric_label=metric_label, unit=unit, horizon=data.horizon)
    if result.get("status") == "completed":
        fr = ForecastRun(
            owner_id=current_user.id,
            business_id=b.id,
            source_type=data.source_type,
            source_ref=data.source_ref,
            metric_label=metric_label[:240],
            unit=unit[:40],
            engine_version=str(result.get("engine_version") or "1.0.0-stats"),
            horizon=data.horizon,
            selected_model=str(result.get("selected_model") or ""),
            mae=result.get("mae"),
            rmse=result.get("rmse"),
            row_count=int(result.get("row_count") or 0),
            result_json=result,
        )
        db.add(fr)
        db.commit()
        db.refresh(fr)
        result["saved_run_id"] = fr.id
    return result


@router.get("/businesses/{business_id}/forecasts")
def list_forecast_runs(business_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    b = _owned_business(business_id, db, current_user)
    rows = db.query(ForecastRun).filter_by(owner_id=current_user.id, business_id=b.id).order_by(ForecastRun.id.desc()).limit(20).all()
    return [
        {
            "id": r.id,
            "source_type": r.source_type,
            "source_ref": r.source_ref,
            "metric_label": r.metric_label,
            "unit": r.unit,
            "engine_version": r.engine_version,
            "horizon": r.horizon,
            "selected_model": r.selected_model,
            "mae": r.mae,
            "rmse": r.rmse,
            "row_count": r.row_count,
            "created_at": _iso(r.created_at),
            "result": r.result_json,
        }
        for r in rows
    ]


@router.delete("/forecasts/{run_id}", status_code=204)
def delete_forecast_run(run_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    fr = db.get(ForecastRun, run_id)
    if not fr or fr.owner_id != current_user.id:
        raise HTTPException(404, "Forecast run not found")
    db.delete(fr)
    db.commit()
    return Response(status_code=204)
