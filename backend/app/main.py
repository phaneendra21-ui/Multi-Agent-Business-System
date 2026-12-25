from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time as dt_time, timezone
from fastapi import FastAPI, Depends, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from app.config import settings
from app.database import Base, engine, get_db, is_sqlite, SessionLocal
from app.models import (
    Business, Analysis, AgentExecution, Report, Scenario, FollowupTurn, ChatConversation, User, now,
    ExecutionTask, DataImportBatch, MarketEntity, MarketProduct, PriceObservation, MarketSignal,
    SearchInterestObservation, MarketOpportunity, NetworkRelationship, BusinessInsight,
    PerformanceKPI, PerformanceEntry, RevenueStream, RevenueActual, PipelineItem, BusinessAsset, ForecastRun,
)
from app.services.audit import record_audit_event
from app.schemas import BusinessIn, BusinessOut, AnalysisIn, ScenarioIn, StrategyComparisonIn, FollowupIn, SampleScenarioIn, SampleFollowupIn, SampleReportIn
from app.auth import router as auth_router, account_router, get_current_user
from app.observability import check_ai_rate_limit, log_startup_posture, redact_secrets, request_context_middleware
from app.services.agent_service import run_analysis, run_agent_independently, AGENTS
from app.services.gemini_client import generate_json
from app.reports import pdf_report, docx_report
from app.services.scenario_analysis import compare_results, changed_assumptions
from app.services.contextual_answers import grounded_demo_answer
from app.services.sample_analyses import get_sample, list_samples, simulate_sample

Base.metadata.create_all(bind=engine)
# Additive SQLite migrations keep existing local records intact.
# Fresh PostgreSQL deployments create the complete current schema via Base.metadata.create_all().
if is_sqlite:
  with engine.begin() as connection:
    existing_business_columns = {column["name"] for column in inspect(engine).get_columns("businesses")}
    if "assumptions" not in existing_business_columns:
        connection.exec_driver_sql("ALTER TABLE businesses ADD COLUMN assumptions JSON NOT NULL DEFAULT '{}'" )
    if "market_sizing" not in existing_business_columns:
        connection.exec_driver_sql("ALTER TABLE businesses ADD COLUMN market_sizing JSON")
    if "owner_id" not in existing_business_columns:
        connection.exec_driver_sql("ALTER TABLE businesses ADD COLUMN owner_id INTEGER REFERENCES users(id)")
    if "stage" not in existing_business_columns:
        connection.exec_driver_sql("ALTER TABLE businesses ADD COLUMN stage VARCHAR(40) NOT NULL DEFAULT 'idea'")
    if "business_model" not in existing_business_columns:
        connection.exec_driver_sql("ALTER TABLE businesses ADD COLUMN business_model VARCHAR(80) NOT NULL DEFAULT ''")
    if "notes" not in existing_business_columns:
        connection.exec_driver_sql("ALTER TABLE businesses ADD COLUMN notes TEXT NOT NULL DEFAULT ''")
    if "archived_at" not in existing_business_columns:
        connection.exec_driver_sql("ALTER TABLE businesses ADD COLUMN archived_at DATETIME")
    if "updated_at" not in existing_business_columns:
        connection.exec_driver_sql("ALTER TABLE businesses ADD COLUMN updated_at DATETIME")
    connection.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_businesses_owner_id ON businesses(owner_id)")
    existing_task_columns = {col["name"]: col for col in inspect(connection).get_columns("execution_tasks")}
    if "business_id" not in existing_task_columns or existing_task_columns["analysis_id"].get("nullable") is False:
        # Preserve every existing execution_tasks row intact while making analysis_id nullable & adding Action Center columns.
        connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
        connection.exec_driver_sql("""
            CREATE TABLE IF NOT EXISTS execution_tasks_v2 (
                id INTEGER PRIMARY KEY,
                analysis_id INTEGER REFERENCES analyses(id),
                business_id INTEGER REFERENCES businesses(id),
                owner_id INTEGER REFERENCES users(id),
                source_type VARCHAR(32) NOT NULL DEFAULT 'roadmap',
                source_id INTEGER,
                phase VARCHAR(24) NOT NULL DEFAULT 'immediate',
                title VARCHAR(300) NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                milestone_detail TEXT NOT NULL DEFAULT '',
                priority VARCHAR(16) NOT NULL DEFAULT 'medium',
                due_date VARCHAR(10),
                status VARCHAR(24) NOT NULL DEFAULT 'not_started',
                notes TEXT NOT NULL DEFAULT '',
                completion_evidence TEXT NOT NULL DEFAULT '',
                completed_at DATETIME,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL
            )
        """)
        existing_cols = list(existing_task_columns.keys())
        copy_cols = [c for c in ("id", "analysis_id", "business_id", "owner_id", "source_type", "source_id", "phase", "title", "description", "milestone_detail", "priority", "due_date", "status", "notes", "completion_evidence", "completed_at", "created_at", "updated_at") if c in existing_cols]
        col_list = ", ".join(copy_cols)
        connection.exec_driver_sql(f"INSERT INTO execution_tasks_v2 ({col_list}) SELECT {col_list} FROM execution_tasks")
        connection.exec_driver_sql("DROP TABLE execution_tasks")
        connection.exec_driver_sql("ALTER TABLE execution_tasks_v2 RENAME TO execution_tasks")
        connection.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_execution_tasks_analysis_id ON execution_tasks(analysis_id)")
        connection.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_execution_tasks_business_id ON execution_tasks(business_id)")
        connection.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_execution_tasks_owner_id ON execution_tasks(owner_id)")
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")
    existing_analysis_columns = {column["name"] for column in inspect(engine).get_columns("analyses")}
    if "request_id" not in existing_analysis_columns:
        connection.exec_driver_sql("ALTER TABLE analyses ADD COLUMN request_id VARCHAR(36)")
    if "owner_id" not in existing_analysis_columns:
        connection.exec_driver_sql("ALTER TABLE analyses ADD COLUMN owner_id INTEGER REFERENCES users(id)")
    if "archived_at" not in existing_analysis_columns:
        connection.exec_driver_sql("ALTER TABLE analyses ADD COLUMN archived_at DATETIME")
    connection.exec_driver_sql("CREATE UNIQUE INDEX IF NOT EXISTS ix_analyses_request_id ON analyses(request_id)")
    connection.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_analyses_owner_id ON analyses(owner_id)")
    existing_scenario_columns = {column["name"] for column in inspect(engine).get_columns("analysis_scenarios")}
    if "kind" not in existing_scenario_columns:
        connection.exec_driver_sql("ALTER TABLE analysis_scenarios ADD COLUMN kind VARCHAR(24) NOT NULL DEFAULT 'what_if'")
    if "label" not in existing_scenario_columns:
        connection.exec_driver_sql("ALTER TABLE analysis_scenarios ADD COLUMN label VARCHAR(120) NOT NULL DEFAULT ''")
    existing_chat_columns = {column["name"] for column in inspect(engine).get_columns("chat_conversations")}
    if "owner_id" not in existing_chat_columns:
        connection.exec_driver_sql("ALTER TABLE chat_conversations ADD COLUMN owner_id INTEGER REFERENCES users(id)")
    connection.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_chat_conversations_owner_id ON chat_conversations(owner_id)")
    existing_user_columns = {column["name"] for column in inspect(engine).get_columns("users")}
    if "preferences" not in existing_user_columns:
        connection.exec_driver_sql("ALTER TABLE users ADD COLUMN preferences JSON NOT NULL DEFAULT '{}'")
    existing_network_columns = {column["name"] for column in inspect(connection).get_columns("network_relationships")}
    network_additions = [
        ("description", "TEXT NOT NULL DEFAULT ''"),
        ("business_relevance", "TEXT NOT NULL DEFAULT ''"),
        ("contact_person", "VARCHAR(160) NOT NULL DEFAULT ''"),
        ("contact_email", "VARCHAR(254) NOT NULL DEFAULT ''"),
        ("contact_phone", "VARCHAR(60) NOT NULL DEFAULT ''"),
        ("website", "VARCHAR(1000) NOT NULL DEFAULT ''"),
        ("relationship_owner", "VARCHAR(120) NOT NULL DEFAULT ''"),
        ("follow_up_date", "VARCHAR(10) NOT NULL DEFAULT ''"),
        ("verification_notes", "TEXT NOT NULL DEFAULT ''"),
        ("verification_source", "VARCHAR(500) NOT NULL DEFAULT ''"),
        ("verified_at", "DATETIME"),
        ("linked_analysis_id", "INTEGER REFERENCES analyses(id)"),
        ("linked_recommendation", "TEXT NOT NULL DEFAULT ''"),
        ("linked_market_signal_id", "INTEGER REFERENCES market_signals(id)"),
        ("archived_at", "DATETIME"),
    ]
    for col_name, col_def in network_additions:
        if col_name not in existing_network_columns:
            connection.exec_driver_sql(f"ALTER TABLE network_relationships ADD COLUMN {col_name} {col_def}")

app = FastAPI(title="Intelligent Business Strategy and Decision Support Platform", version="1.0.0")
app.middleware("http")(request_context_middleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
)
log_startup_posture()
pool = ThreadPoolExecutor(max_workers=4)

def _safe_error(exc: Exception) -> str:
    message = redact_secrets(str(exc))
    return message[:1000] or type(exc).__name__

def _business(b: Business):
    return {"id": b.id, "name": b.name, "idea": b.idea, "industry": b.industry, "location": b.location, "target_customers": b.target_customers, "startup_budget": b.startup_budget, "objectives": b.objectives, "timeline": b.timeline, "context": b.context, "assumptions": b.assumptions or {}, "market_sizing": b.market_sizing}

def _profile(a: Analysis):
    return (a.result or {}).get("business_snapshot") or _business(a.business)

def _analysis(a: Analysis):
    return {
        "id": a.id,
        "business_id": a.business_id,
        "business": _profile(a),
        "status": a.status,
        "mode": a.mode,
        "result": a.result,
        "error": a.error,
        "archived_at": a.archived_at.isoformat() if a.archived_at else None,
        "created_at": a.created_at.isoformat(),
    }

@app.get("/api/health")
def health():
    return {"status": "ok", "demo_mode": settings.demo_mode, "gemini_configured": bool(settings.gemini_api_key), "tavily_configured": bool(settings.tavily_api_key), "model": settings.gemini_model}

def _sample(slug: str):
    try:
        return get_sample(slug)
    except KeyError:
        raise HTTPException(404, "Sample not found")

def _sample_scenario(sample: dict, data: SampleScenarioIn):
    try:
        return simulate_sample(sample, data.business.model_dump(), data.kind, data.label)
    except ValueError as exc:
        raise HTTPException(422, str(exc))

@app.get("/api/samples")
def sample_catalog(_user: User = Depends(get_current_user)):
    return list_samples()

@app.get("/api/samples/{slug}")
def sample_analysis(slug: str, _user: User = Depends(get_current_user)):
    return _sample(slug)

@app.post("/api/samples/{slug}/scenarios")
def sample_scenario(slug: str, data: SampleScenarioIn, _user: User = Depends(get_current_user)):
    return _sample_scenario(_sample(slug), data)

@app.post("/api/samples/{slug}/followups")
def sample_followup(slug: str, data: SampleFollowupIn, _user: User = Depends(get_current_user)):
    sample = _sample(slug)
    business = sample["business"]
    result = sample["result"]
    if data.business:
        business = data.business.model_dump()
        result = _sample_scenario(sample, SampleScenarioIn(business=data.business))["result"]
    return {"question": data.question, "answer": grounded_demo_answer(data.question, business, result)}

@app.post("/api/samples/{slug}/report/{fmt}")
def sample_report(slug: str, fmt: str, data: SampleReportIn, _user: User = Depends(get_current_user)):
    if fmt not in {"pdf", "docx"}:
        raise HTTPException(404, "Report format not found")
    sample = _sample(slug)
    scenarios = [_sample_scenario(sample, s) for s in data.scenarios] if data.scenarios else sample["scenarios"]
    content = pdf_report(sample["business"], sample["result"], scenarios) if fmt == "pdf" else docx_report(sample["business"], sample["result"], scenarios)
    mime = "application/pdf" if fmt == "pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return Response(content=content, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{slug}-demo.{fmt}"'})

@app.post("/api/agents/{agent_name}/run")
def run_agent(agent_name: str, data: BusinessIn, mode: str = "demo", _user: User = Depends(get_current_user)):
    if agent_name not in AGENTS:
        raise HTTPException(404, "Agent not found")
    if mode not in {"demo", "gemini"}:
        raise HTTPException(422, "Mode must be demo or gemini")
    if mode == "gemini" and not settings.gemini_api_key:
        raise HTTPException(400, "GEMINI_API_KEY is not configured on the server")
    try:
        return {"agent": agent_name, "status": "completed", "output": run_agent_independently(agent_name, data.model_dump(), mode)}
    except Exception as exc:
        raise HTTPException(502, f"Agent execution failed: {_safe_error(exc)}")

@app.post("/api/businesses", response_model=BusinessOut, status_code=201)
def create_business(data: BusinessIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    business = Business(**data.model_dump(), owner_id=current_user.id)
    db.add(business)
    db.commit()
    db.refresh(business)
    return business

@app.get("/api/businesses")
def list_businesses(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return [_business(b) for b in db.query(Business).filter(Business.owner_id == current_user.id).order_by(Business.created_at.desc()).all()]

def _get_business(business_id: int, db: Session, current_user: User) -> Business:
    b = db.get(Business, business_id)
    if not b or b.owner_id != current_user.id:
        raise HTTPException(404, "Business not found")
    return b

from app.businesses_api import router as businesses_portfolio_router
app.include_router(businesses_portfolio_router)

@app.get("/api/businesses/{business_id}")
def get_business(business_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return _business(_get_business(business_id, db, current_user))

@app.put("/api/businesses/{business_id}")
def update_business(business_id: int, data: BusinessIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    b = _get_business(business_id, db, current_user)
    for key, value in data.model_dump().items():
        setattr(b, key, value)
    db.commit()
    db.refresh(b)
    return _business(b)

@app.delete("/api/businesses/{business_id}", status_code=204)
def delete_business(business_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    b = _get_business(business_id, db, current_user)
    linked_checks = [
        ("analyses", db.query(Analysis.id).filter_by(business_id=b.id).count()),
        ("tasks", db.query(ExecutionTask.id).filter_by(business_id=b.id).count()),
        ("import batches", db.query(DataImportBatch.id).filter_by(business_id=b.id).count()),
        ("market entities", db.query(MarketEntity.id).filter_by(business_id=b.id).count()),
        ("market products", db.query(MarketProduct.id).filter_by(business_id=b.id).count()),
        ("price observations", db.query(PriceObservation.id).filter_by(business_id=b.id).count()),
        ("market signals", db.query(MarketSignal.id).filter_by(business_id=b.id).count()),
        ("search interest records", db.query(SearchInterestObservation.id).filter_by(business_id=b.id).count()),
        ("market opportunities", db.query(MarketOpportunity.id).filter_by(business_id=b.id).count()),
        ("network relationships", db.query(NetworkRelationship.id).filter_by(business_id=b.id).count()),
        ("insights", db.query(BusinessInsight.id).filter_by(business_id=b.id).count()),
        ("performance KPIs", db.query(PerformanceKPI.id).filter_by(business_id=b.id).count()),
        ("performance entries", db.query(PerformanceEntry.id).filter_by(business_id=b.id).count()),
        ("revenue streams", db.query(RevenueStream.id).filter_by(business_id=b.id).count()),
        ("revenue records", db.query(RevenueActual.id).filter_by(business_id=b.id).count()),
        ("pipeline items", db.query(PipelineItem.id).filter_by(business_id=b.id).count()),
        ("assets", db.query(BusinessAsset.id).filter_by(business_id=b.id).count()),
        ("forecast runs", db.query(ForecastRun.id).filter_by(business_id=b.id).count()),
    ]
    non_empty = [f"{cnt} {label}" for label, cnt in linked_checks if cnt > 0]
    if non_empty:
        summary = ", ".join(non_empty)
        raise HTTPException(
            409,
            f"Cannot permanently delete '{b.name}' because it has linked records ({summary}). "
            "Archive this business instead, or remove/reassign its linked records first.",
        )
    bid, bname = b.id, b.name
    record_audit_event(db, "business.deleted", f"Deleted empty business '{bname}'", current_user, "business", bid)
    db.delete(b)
    db.commit()
    return Response(status_code=204)

def _execute(analysis_id: int, business: dict, mode: str):
    db = SessionLocal()
    try:
        a = db.get(Analysis, analysis_id)
        a.status = "running"
        db.commit()
        result = run_analysis(business, mode)
        result["business_snapshot"] = business
        result["errors"] = [_safe_error(RuntimeError(message)) for message in result.get("errors", [])]
        a.result = result
        a.status = "completed" if all(result.get("agent_status", {}).get(name) == "completed" for name in AGENTS) else "failed"
        a.error = _safe_error(RuntimeError("; ".join(result.get("errors", [])))) if result.get("errors") else ""
        for name in AGENTS:
            status = result["agent_status"].get(name, "failed")
            output = result["agents"].get(name, {})
            db.add(AgentExecution(analysis_id=analysis_id, agent_name=name, status=status, output=output, error="" if status == "completed" else next((e for e in result.get("errors", []) if e.startswith(name + ":")), "Agent did not complete")))
        db.commit()
    except Exception as exc:
        a = db.get(Analysis, analysis_id)
        if a:
            a.status = "failed"
            a.error = _safe_error(exc)
            db.commit()
    finally:
        db.close()

def _execute_scenario(scenario_id: int):
    db = SessionLocal()
    try:
        scenario = db.get(Scenario, scenario_id)
        if not scenario:
            return
        scenario.status = "running"
        db.commit()
        original = db.get(Analysis, scenario.analysis_id)
        result = run_analysis(scenario.business_profile, scenario.mode, baseline_result=original.result if original else None, agents_to_run=scenario.affected_agents)
        result["errors"] = [_safe_error(RuntimeError(message)) for message in result.get("errors", [])]
        compare_results(original.result if original else {}, result, scenario.changed_fields)
        scenario.result = result
        scenario.status = "completed" if all(result.get("agent_status", {}).get(name) in {"completed", "reused"} for name in AGENTS) else "failed"
        scenario.error = "; ".join(result.get("errors", []))
        db.commit()
    except Exception as exc:
        scenario = db.get(Scenario, scenario_id)
        if scenario:
            scenario.status = "failed"
            scenario.error = _safe_error(exc)
            db.commit()
    finally:
        db.close()

@app.post("/api/analyses", status_code=202)
def create_analysis(data: AnalysisIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    mode = data.mode or ("demo" if settings.demo_mode else "gemini")
    if mode == "gemini" and not settings.gemini_api_key:
        raise HTTPException(400, "Gemini mode is not configured on the server")
    request_id = str(data.request_id) if data.request_id else None
    def existing_request():
        if not request_id:
            return None
        previous = db.query(Analysis).filter_by(request_id=request_id).first()
        if not previous:
            return None
        if previous.owner_id != current_user.id:
            raise HTTPException(409, "Request ID conflict")
        previous_profile = _profile(previous)
        same_business = (BusinessIn.model_validate(previous_profile).model_dump() == data.business.model_dump()
                       if data.business else data.business_id == previous.business_id)
        if previous.mode != mode or not same_business:
            raise HTTPException(409, "This request ID was already used for different inputs")
        return {"id": previous.id, "status": previous.status, "mode": previous.mode}
    previous = existing_request()
    if previous:
        return previous
    if mode == "gemini":
        check_ai_rate_limit("analysis", current_user.id)
    if data.business:
        business = Business(**data.business.model_dump(), owner_id=current_user.id)
        db.add(business)
        db.flush()
    elif data.business_id:
        business = db.get(Business, data.business_id)
        if not business or business.owner_id != current_user.id:
            raise HTTPException(404, "Business not found")
    else:
        raise HTTPException(422, "Provide business details or an existing business_id")
    analysis = Analysis(business_id=business.id, owner_id=current_user.id, mode=mode, status="queued", request_id=request_id)
    db.add(analysis)
    try:
        db.commit()
        db.refresh(analysis)
    except IntegrityError:
        db.rollback()
        previous = existing_request()
        if previous:
            return previous
        raise
    pool.submit(_execute, analysis.id, _business(business), mode)
    return {"id": analysis.id, "status": analysis.status, "mode": mode}

@app.get("/api/analyses")
def list_analyses(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return [_analysis(a) for a in db.query(Analysis).filter(Analysis.owner_id == current_user.id).order_by(Analysis.created_at.desc()).all()]

@app.get("/api/analyses/paged")
def list_analyses_paged(
    q: str = "",
    mode: str = "",
    decision: str = "",
    status: str = "",
    industry: str = "",
    date_from: str = "",
    date_to: str = "",
    archived: str = "active",
    sort: str = "newest",
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if archived not in {"active", "archived", "all"}:
        raise HTTPException(422, "archived must be active, archived, or all")
    if sort not in {"newest", "oldest", "name_asc", "name_desc"}:
        raise HTTPException(422, "Invalid sort option")

    all_rows = db.query(Analysis).filter(Analysis.owner_id == current_user.id).order_by(Analysis.created_at.desc(), Analysis.id.desc()).all()
    industries = sorted({(_profile(a).get("industry") or "").strip() for a in all_rows if (_profile(a).get("industry") or "").strip()}, key=str.lower)
    counts = {
        "total": len(all_rows),
        "active": sum(1 for a in all_rows if a.archived_at is None),
        "archived": sum(1 for a in all_rows if a.archived_at is not None),
        "demo": sum(1 for a in all_rows if a.mode == "demo"),
        "gemini": sum(1 for a in all_rows if a.mode == "gemini"),
    }

    dt_start = None
    dt_end = None
    if date_from:
        try:
            dt_start = datetime.combine(datetime.fromisoformat(date_from).date(), dt_time.min, tzinfo=timezone.utc)
        except ValueError:
            raise HTTPException(422, "date_from must use YYYY-MM-DD")
    if date_to:
        try:
            dt_end = datetime.combine(datetime.fromisoformat(date_to).date(), dt_time.max, tzinfo=timezone.utc)
        except ValueError:
            raise HTTPException(422, "date_to must use YYYY-MM-DD")

    q_lower = q.strip().lower()
    ind_lower = industry.strip().lower()

    def matches(a: Analysis) -> bool:
        if archived == "active" and a.archived_at is not None:
            return False
        if archived == "archived" and a.archived_at is None:
            return False
        if mode and a.mode != mode:
            return False
        if status and a.status != status:
            return False
        prof = _profile(a)
        dec = (a.result or {}).get("decision", {}).get("decision") or ""
        if decision and dec != decision:
            return False
        if ind_lower and (prof.get("industry") or "").strip().lower() != ind_lower:
            return False
        created = a.created_at if a.created_at.tzinfo else a.created_at.replace(tzinfo=timezone.utc)
        if dt_start and created < dt_start:
            return False
        if dt_end and created > dt_end:
            return False
        if q_lower:
            hay = " ".join([
                str(prof.get("name") or ""),
                str(prof.get("industry") or ""),
                str(prof.get("location") or ""),
                str(prof.get("idea") or ""),
            ]).lower()
            if q_lower not in hay:
                return False
        return True

    filtered = [a for a in all_rows if matches(a)]
    if sort == "oldest":
        filtered.sort(key=lambda a: (a.created_at, a.id))
    elif sort == "name_asc":
        filtered.sort(key=lambda a: ((_profile(a).get("name") or "").lower(), -a.id))
    elif sort == "name_desc":
        filtered.sort(key=lambda a: ((_profile(a).get("name") or "").lower(), a.id), reverse=True)

    total = len(filtered)
    total_pages = max(1, (total + page_size - 1) // page_size)
    safe_page = min(page, total_pages)
    start = (safe_page - 1) * page_size
    page_rows = filtered[start : start + page_size]

    a_ids = [a.id for a in page_rows]
    rep_counts: dict[int, int] = {}
    scen_counts: dict[int, int] = {}
    fup_counts: dict[int, int] = {}
    chat_counts: dict[int, int] = {}
    if a_ids:
        for r in db.query(Report.analysis_id).filter(Report.analysis_id.in_(a_ids)).all():
            rep_counts[r[0]] = rep_counts.get(r[0], 0) + 1
        for s in db.query(Scenario.analysis_id).filter(Scenario.analysis_id.in_(a_ids)).all():
            scen_counts[s[0]] = scen_counts.get(s[0], 0) + 1
        for f in db.query(FollowupTurn.analysis_id).filter(FollowupTurn.analysis_id.in_(a_ids)).all():
            fup_counts[f[0]] = fup_counts.get(f[0], 0) + 1
        for c in db.query(ChatConversation.analysis_id).filter(ChatConversation.analysis_id.in_(a_ids)).all():
            chat_counts[c[0]] = chat_counts.get(c[0], 0) + 1

    items = []
    for a in page_rows:
        item = _analysis(a)
        item["export_available"] = a.status == "completed"
        item["report_count"] = rep_counts.get(a.id, 0)
        item["scenario_count"] = scen_counts.get(a.id, 0)
        item["followup_count"] = fup_counts.get(a.id, 0)
        item["chat_count"] = chat_counts.get(a.id, 0)
        items.append(item)

    return {
        "items": items,
        "total": total,
        "page": safe_page,
        "page_size": page_size,
        "total_pages": total_pages,
        "industries": industries,
        "counts": counts,
    }

@app.post("/api/analyses/{analysis_id}/archive")
def archive_analysis(analysis_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    a = _get_analysis(analysis_id, db, current_user)
    if a.archived_at is None:
        a.archived_at = now()
        db.commit()
        db.refresh(a)
    return _analysis(a)

@app.post("/api/analyses/{analysis_id}/unarchive")
def unarchive_analysis(analysis_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    a = _get_analysis(analysis_id, db, current_user)
    if a.archived_at is not None:
        a.archived_at = None
        db.commit()
        db.refresh(a)
    return _analysis(a)

@app.delete("/api/analyses/{analysis_id}")
def delete_analysis(
    analysis_id: int,
    confirm: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    a = _get_analysis(analysis_id, db, current_user)
    scen_count = db.query(Scenario.id).filter_by(analysis_id=a.id).count()
    fup_count = db.query(FollowupTurn.id).filter_by(analysis_id=a.id).count()
    rep_count = db.query(Report.id).filter_by(analysis_id=a.id).count()
    chat_count = db.query(ChatConversation.id).filter_by(analysis_id=a.id).count()
    if not confirm and (scen_count or fup_count or rep_count or chat_count):
        raise HTTPException(
            409,
            f"This analysis has linked records ({scen_count} scenarios, {fup_count} follow-ups, {rep_count} reports, {chat_count} chats). Archive it or confirm permanent deletion.",
        )
    if not confirm:
        raise HTTPException(409, "Permanent deletion requires explicit confirmation (confirm=true).")
    report_ids = [r.id for r in db.query(Report).filter_by(analysis_id=a.id).all()]
    if report_ids:
        db.query(ChatConversation).filter(ChatConversation.report_id.in_(report_ids)).update({"report_id": None}, synchronize_session=False)
    db.query(ChatConversation).filter_by(analysis_id=a.id).update({"analysis_id": None}, synchronize_session=False)
    db.delete(a)
    db.commit()
    return Response(status_code=204)

def _get_analysis(analysis_id: int, db: Session, current_user: User):
    a = db.get(Analysis, analysis_id)
    if not a or a.owner_id != current_user.id:
        raise HTTPException(404, "Analysis not found")
    return a

@app.get("/api/reports")
def list_reports(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rows = (
        db.query(Report, Analysis, Business)
        .join(Analysis, Report.analysis_id == Analysis.id)
        .join(Business, Analysis.business_id == Business.id)
        .filter(Analysis.owner_id == current_user.id)
        .order_by(Report.created_at.desc())
        .all()
    )
    return [{"id": r.id, "analysis_id": r.analysis_id, "format": r.format, "created_at": r.created_at.isoformat(), "business_name": b.name} for r, a, b in rows]

@app.get("/api/analyses/{analysis_id}")
def get_analysis(analysis_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return _analysis(_get_analysis(analysis_id, db, current_user))

@app.get("/api/analyses/{analysis_id}/status")
def analysis_status(analysis_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    a = _get_analysis(analysis_id, db, current_user)
    return {"id": a.id, "status": a.status, "agent_status": a.result.get("agent_status", {}), "error": a.error}

@app.get("/api/analyses/{analysis_id}/agents")
def analysis_agents(analysis_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    a = _get_analysis(analysis_id, db, current_user)
    return a.result.get("agents", {})

@app.get("/api/analyses/{analysis_id}/executions")
def analysis_executions(analysis_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    a = _get_analysis(analysis_id, db, current_user)
    return [{"agent_name": x.agent_name, "status": x.status, "output": x.output, "error": x.error, "updated_at": x.updated_at.isoformat()} for x in db.query(AgentExecution).filter_by(analysis_id=a.id).order_by(AgentExecution.id).all()]

def _create_scenario(analysis_id: int, business_data: BusinessIn, db: Session, current_user: User, kind: str = "what_if", label: str = ""):
    analysis = _get_analysis(analysis_id, db, current_user)
    if analysis.status != "completed":
        raise HTTPException(409, "Scenarios require a completed base analysis")
    if analysis.mode == "gemini" and not settings.gemini_api_key:
        raise HTTPException(400, "GEMINI_API_KEY is not configured on the server")
    profile = business_data.model_dump()
    original = _profile(analysis)
    changed, affected = changed_assumptions(profile, original, AGENTS)
    if not changed:
        raise HTTPException(422, "Change at least one business assumption to create a scenario")
    scenario = Scenario(analysis_id=analysis.id, business_profile=profile, changed_fields=changed, affected_agents=affected, mode=analysis.mode, status="queued", kind=kind, label=label)
    db.add(scenario)
    db.commit()
    db.refresh(scenario)
    pool.submit(_execute_scenario, scenario.id)
    return {"id": scenario.id, "analysis_id": analysis.id, "status": scenario.status, "kind": kind, "label": label, "changed_fields": changed, "affected_agents": affected}

@app.post("/api/analyses/{analysis_id}/scenarios", status_code=202)
def create_scenario(analysis_id: int, data: ScenarioIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return _create_scenario(analysis_id, data.business, db, current_user)

@app.post("/api/analyses/{analysis_id}/strategies", status_code=202)
def create_strategy_comparison(analysis_id: int, data: StrategyComparisonIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return _create_scenario(analysis_id, data.business, db, current_user, "strategy", data.label)

@app.get("/api/analyses/{analysis_id}/scenarios")
def list_scenarios(analysis_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    a = _get_analysis(analysis_id, db, current_user)
    rows = db.query(Scenario).filter_by(analysis_id=a.id).order_by(Scenario.created_at.desc()).all()
    return [{"id": s.id, "analysis_id": s.analysis_id, "status": s.status, "kind": s.kind, "label": s.label, "business_profile": s.business_profile, "changed_fields": s.changed_fields, "affected_agents": s.affected_agents, "mode": s.mode, "result": s.result, "error": s.error, "created_at": s.created_at.isoformat()} for s in rows]

@app.get("/api/analyses/{analysis_id}/strategies")
def list_strategy_comparisons(analysis_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    analysis = _get_analysis(analysis_id, db, current_user)
    rows = db.query(Scenario).filter_by(analysis_id=analysis.id, kind="strategy").order_by(Scenario.created_at.desc()).all()
    return [{"id": s.id, "analysis_id": s.analysis_id, "status": s.status, "kind": s.kind, "label": s.label, "business_profile": s.business_profile, "changed_fields": s.changed_fields, "affected_agents": s.affected_agents, "mode": s.mode, "result": s.result, "error": s.error, "created_at": s.created_at.isoformat()} for s in rows]

@app.get("/api/analyses/{analysis_id}/history")
def analysis_history(analysis_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    analysis = _get_analysis(analysis_id, db, current_user)
    scenarios = db.query(Scenario).filter_by(analysis_id=analysis.id).order_by(Scenario.created_at).all()
    followups = db.query(FollowupTurn).filter_by(analysis_id=analysis.id).order_by(FollowupTurn.created_at).all()
    reports = db.query(Report).filter_by(analysis_id=analysis.id).order_by(Report.created_at).all()
    executions = db.query(AgentExecution).filter_by(analysis_id=analysis.id).order_by(AgentExecution.id).all()
    return {
        "analysis_id": analysis.id, "original_profile": _profile(analysis), "original_status": analysis.status,
        "original_decision": (analysis.result or {}).get("decision", {}).get("decision"), "created_at": analysis.created_at.isoformat(),
        "agent_executions": [{"agent_name": x.agent_name, "status": x.status, "output": x.output, "error": x.error} for x in executions],
        "scenarios": [{"id": s.id, "kind": s.kind, "label": s.label, "status": s.status, "changed_fields": s.changed_fields, "affected_agents": s.affected_agents, "decision": (s.result or {}).get("decision", {}).get("decision"), "comparison": (s.result or {}).get("comparison"), "created_at": s.created_at.isoformat()} for s in scenarios],
        "followups": [{"id": t.id, "scenario_id": t.scenario_id, "question": t.question, "answer": t.answer, "created_at": t.created_at.isoformat()} for t in followups],
        "reports": [{"id": r.id, "format": r.format, "created_at": r.created_at.isoformat()} for r in reports],
    }

@app.get("/api/scenarios/{scenario_id}")
def get_scenario(scenario_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    s = db.get(Scenario, scenario_id)
    if not s:
        raise HTTPException(404, "Scenario not found")
    analysis = db.get(Analysis, s.analysis_id)
    if not analysis or analysis.owner_id != current_user.id:
        raise HTTPException(404, "Scenario not found")
    return {"id": s.id, "analysis_id": s.analysis_id, "status": s.status, "kind": s.kind, "label": s.label, "business_profile": s.business_profile, "changed_fields": s.changed_fields, "affected_agents": s.affected_agents, "mode": s.mode, "result": s.result, "error": s.error, "created_at": s.created_at.isoformat()}

@app.post("/api/analyses/{analysis_id}/followups", status_code=201)
def create_followup(analysis_id: int, data: FollowupIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    analysis = _get_analysis(analysis_id, db, current_user)
    if analysis.status != "completed":
        raise HTTPException(409, "Follow-up questions require a completed analysis")
    result = analysis.result
    business = _profile(analysis)
    scenario = None
    mode = analysis.mode
    if data.scenario_id is not None:
        scenario = db.get(Scenario, data.scenario_id)
        if not scenario or scenario.analysis_id != analysis.id:
            raise HTTPException(404, "Scenario not found for this analysis")
        if scenario.status != "completed":
            raise HTTPException(409, "Wait for the scenario analysis to complete")
        result = scenario.result
        business = scenario.business_profile
        mode = scenario.mode
    if mode == "gemini":
        if not settings.gemini_api_key:
            raise HTTPException(400, "GEMINI_API_KEY is not configured on the server")
        check_ai_rate_limit("followup", current_user.id)
        try:
            answer = generate_json("Answer using only this saved business profile, agent outputs, deterministic financial results, evidence and roadmap. Explain individual agent findings when asked. For alternatives, refer only to an included saved comparison; otherwise say none is saved and suggest the comparison control. Identify missing inputs. Do not invent data, sources, calculations, research, or claim an agent was rerun. State which saved finding supports the answer. Return JSON with one string field: answer.", {"business": business, "analysis": result, "question": data.question}).get("answer")
            if not isinstance(answer, str) or not answer.strip():
                raise ValueError("Gemini follow-up response was empty or invalid.")
        except Exception as exc:
            raise HTTPException(502, f"Follow-up could not be generated ({type(exc).__name__}).")
    else:
        answer = grounded_demo_answer(data.question, business, result)
    turn = FollowupTurn(analysis_id=analysis.id, scenario_id=scenario.id if scenario else None, question=data.question, answer=answer)
    db.add(turn)
    db.commit()
    db.refresh(turn)
    return {"id": turn.id, "analysis_id": analysis.id, "scenario_id": turn.scenario_id, "question": turn.question, "answer": turn.answer, "created_at": turn.created_at.isoformat()}

@app.get("/api/analyses/{analysis_id}/followups")
def list_followups(analysis_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    a = _get_analysis(analysis_id, db, current_user)
    return [{"id": t.id, "analysis_id": t.analysis_id, "scenario_id": t.scenario_id, "question": t.question, "answer": t.answer, "created_at": t.created_at.isoformat()} for t in db.query(FollowupTurn).filter_by(analysis_id=a.id).order_by(FollowupTurn.created_at).all()]

@app.get("/api/analyses/{analysis_id}/report")
def analysis_report(analysis_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    a = _get_analysis(analysis_id, db, current_user)
    if a.status != "completed":
        raise HTTPException(409, "Report is available after analysis completes")
    return {"business": _profile(a), "result": a.result}

def _download(analysis_id: int, fmt: str, db: Session, current_user: User):
    a = _get_analysis(analysis_id, db, current_user)
    if a.status != "completed":
        raise HTTPException(409, "Report is available after analysis completes")
    scenarios = db.query(Scenario).filter_by(analysis_id=a.id).order_by(Scenario.created_at).all()
    scenario_summaries = [{"label": s.label or f"Scenario #{s.id}", "kind": s.kind, "status": s.status, "changed_fields": s.changed_fields, "affected_agents": s.affected_agents, "result": s.result} for s in scenarios]
    content = pdf_report(_profile(a), a.result, scenario_summaries) if fmt == "pdf" else docx_report(_profile(a), a.result, scenario_summaries)
    db.add(Report(analysis_id=analysis_id, format=fmt))
    db.commit()
    mime = "application/pdf" if fmt == "pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return Response(content, media_type=mime, headers={"Content-Disposition": f'attachment; filename="business-analysis-{analysis_id}.{fmt}"'})

@app.get("/api/analyses/{analysis_id}/report/pdf")
def download_pdf(analysis_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return _download(analysis_id, "pdf", db, current_user)

@app.get("/api/analyses/{analysis_id}/report/docx")
def download_docx(analysis_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return _download(analysis_id, "docx", db, current_user)

app.include_router(auth_router)
app.include_router(account_router)
from app.chat_api import router as chat_router
from app.tracking_api import router as tracking_router
from app.market_api import router as market_router
from app.data_studio_api import router as data_studio_router
from app.growth_api import router as growth_router
from app.operations_api import router as operations_router
from app.overview_api import router as overview_router
app.include_router(chat_router)
app.include_router(tracking_router)
app.include_router(market_router)
app.include_router(data_studio_router)
app.include_router(growth_router)
app.include_router(operations_router)
app.include_router(overview_router)
