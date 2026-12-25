"""User-triggered intelligence refresh snapshots, execution tracking, and versioned reassessment."""
from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.auth import get_current_user
from app.config import settings
from app.database import get_db
from app.observability import check_ai_rate_limit
from app.models import Analysis, ExecutionTask, IntelligenceSnapshot, Scenario, User, now
from app.schemas import ExecutionTaskCreateIn, ExecutionTaskUpdateIn, ReassessIn, RefreshIntelligenceIn
from app.services.agent_service import AGENTS, run_analysis
from app.services.intelligence_refresh import (
    compare_source_lists,
    execution_summary,
    seed_tasks_from_roadmap,
    summarize_refresh_impact,
)
from app.services.research_provider import TavilyResearchProvider
from app.services.scenario_analysis import changed_assumptions, compare_results

router = APIRouter(prefix="/api/analyses", tags=["tracking"])


def _get_owned_analysis(analysis_id: int, db: Session, current_user: User) -> Analysis:
    a = db.get(Analysis, analysis_id)
    if not a or a.owner_id != current_user.id:
        raise HTTPException(404, "Analysis not found")
    return a


def _validate_due_date(raw: str | None) -> str | None:
    if raw is None or not raw.strip():
        return None
    val = raw.strip()
    try:
        date.fromisoformat(val)
    except ValueError:
        raise HTTPException(422, "Due date must use YYYY-MM-DD format.")
    return val


def _serialize_snapshot(s: IntelligenceSnapshot) -> dict:
    return {
        "id": s.id,
        "analysis_id": s.analysis_id,
        "scope": s.scope,
        "status": s.status,
        "market_sources": s.market_sources or [],
        "competitor_sources": s.competitor_sources or [],
        "diff_summary": s.diff_summary or {},
        "impact_summary": s.impact_summary or {},
        "error": s.error,
        "created_at": s.created_at.isoformat(),
    }


def _serialize_task(t: ExecutionTask) -> dict:
    return {
        "id": t.id,
        "analysis_id": t.analysis_id,
        "phase": t.phase,
        "title": t.title,
        "milestone_detail": t.milestone_detail,
        "priority": t.priority,
        "due_date": t.due_date,
        "status": t.status,
        "notes": t.notes,
        "completion_evidence": t.completion_evidence,
        "created_at": t.created_at.isoformat(),
        "updated_at": t.updated_at.isoformat(),
    }


@router.get("/{analysis_id}/intelligence-snapshots")
def list_snapshots(
    analysis_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    a = _get_owned_analysis(analysis_id, db, current_user)
    rows = (
        db.query(IntelligenceSnapshot)
        .filter_by(analysis_id=a.id, owner_id=current_user.id)
        .order_by(IntelligenceSnapshot.id.desc())
        .all()
    )
    return [_serialize_snapshot(s) for s in rows]


@router.post("/{analysis_id}/refresh-intelligence", status_code=201)
def refresh_intelligence(
    analysis_id: int,
    data: RefreshIntelligenceIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    a = _get_owned_analysis(analysis_id, db, current_user)
    if a.status != "completed":
        raise HTTPException(409, "Intelligence refresh requires a completed analysis.")
    if not settings.tavily_api_key:
        raise HTTPException(400, "TAVILY_API_KEY is not configured on the server. Live refresh requires Tavily.")
    check_ai_rate_limit("refresh", current_user.id)

    business = (a.result or {}).get("business_snapshot") or {
        "name": a.business.name,
        "idea": a.business.idea,
        "industry": a.business.industry,
        "location": a.business.location,
        "target_customers": a.business.target_customers,
    }
    prev_snap = (
        db.query(IntelligenceSnapshot)
        .filter_by(analysis_id=a.id, owner_id=current_user.id, status="completed")
        .order_by(IntelligenceSnapshot.id.desc())
        .first()
    )
    agents_out = (a.result or {}).get("agents") or {}
    prev_market = (prev_snap.market_sources if prev_snap else None) or (agents_out.get("market") or {}).get("sources") or []
    prev_comp = (prev_snap.competitor_sources if prev_snap else None) or (agents_out.get("competitor") or {}).get("sources") or []

    provider = TavilyResearchProvider()
    try:
        market_sources = provider.market_context(business).get("sources", []) if data.scope in {"market", "both"} else prev_market
        comp_sources = provider.competitor_context(business).get("sources", []) if data.scope in {"competitor", "both"} else prev_comp
    except Exception as exc:
        err_msg = f"Live intelligence refresh failed ({type(exc).__name__}); previous snapshots and original analysis were preserved."
        failed = IntelligenceSnapshot(
            analysis_id=a.id,
            owner_id=current_user.id,
            scope=data.scope,
            status="failed",
            market_sources=[],
            competitor_sources=[],
            diff_summary={},
            impact_summary={},
            error=err_msg,
        )
        db.add(failed)
        db.commit()
        raise HTTPException(502, err_msg) from None

    market_diff = compare_source_lists(prev_market, market_sources) if data.scope in {"market", "both"} else None
    comp_diff = compare_source_lists(prev_comp, comp_sources) if data.scope in {"competitor", "both"} else None
    combined_sources = [*(market_sources if data.scope in {"market", "both"} else []), *(comp_sources if data.scope in {"competitor", "both"} else [])]
    impact = summarize_refresh_impact(market_diff, comp_diff, combined_sources)

    snap = IntelligenceSnapshot(
        analysis_id=a.id,
        owner_id=current_user.id,
        scope=data.scope,
        status="completed",
        market_sources=market_sources,
        competitor_sources=comp_sources,
        diff_summary={"market": market_diff, "competitor": comp_diff},
        impact_summary=impact,
        error="",
    )
    db.add(snap)
    db.commit()
    db.refresh(snap)
    return _serialize_snapshot(snap)


def _ensure_seeded_tasks(db: Session, a: Analysis, current_user: User) -> list[ExecutionTask]:
    tasks = (
        db.query(ExecutionTask)
        .filter_by(analysis_id=a.id, owner_id=current_user.id)
        .order_by(ExecutionTask.id)
        .all()
    )
    if not tasks and a.status == "completed":
        roadmap = ((a.result or {}).get("decision") or {}).get("roadmap") or {}
        for item in seed_tasks_from_roadmap(roadmap):
            db.add(ExecutionTask(analysis_id=a.id, owner_id=current_user.id, **item))
        db.commit()
        tasks = (
            db.query(ExecutionTask)
            .filter_by(analysis_id=a.id, owner_id=current_user.id)
            .order_by(ExecutionTask.id)
            .all()
        )
    return tasks


@router.get("/{analysis_id}/execution")
def get_execution_plan(
    analysis_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    a = _get_owned_analysis(analysis_id, db, current_user)
    tasks = _ensure_seeded_tasks(db, a, current_user)
    return {"summary": execution_summary(tasks), "tasks": [_serialize_task(t) for t in tasks]}


@router.post("/{analysis_id}/execution", status_code=201)
def add_execution_task(
    analysis_id: int,
    data: ExecutionTaskCreateIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    a = _get_owned_analysis(analysis_id, db, current_user)
    due = _validate_due_date(data.due_date)
    task = ExecutionTask(
        analysis_id=a.id,
        owner_id=current_user.id,
        phase=data.phase,
        title=data.title.strip(),
        milestone_detail=data.milestone_detail.strip(),
        priority=data.priority,
        due_date=due,
        status="not_started",
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    tasks = (
        db.query(ExecutionTask)
        .filter_by(analysis_id=a.id, owner_id=current_user.id)
        .order_by(ExecutionTask.id)
        .all()
    )
    return {"summary": execution_summary(tasks), "task": _serialize_task(task)}


@router.patch("/{analysis_id}/execution/{task_id}")
def update_execution_task(
    analysis_id: int,
    task_id: int,
    data: ExecutionTaskUpdateIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    a = _get_owned_analysis(analysis_id, db, current_user)
    task = db.get(ExecutionTask, task_id)
    if not task or task.analysis_id != a.id or task.owner_id != current_user.id:
        raise HTTPException(404, "Execution task not found")
    if data.status is not None:
        task.status = data.status
    if data.priority is not None:
        task.priority = data.priority
    if data.due_date is not None:
        task.due_date = _validate_due_date(data.due_date)
    if data.notes is not None:
        task.notes = data.notes.strip()
    if data.completion_evidence is not None:
        task.completion_evidence = data.completion_evidence.strip()
    task.updated_at = now()
    db.commit()
    db.refresh(task)
    tasks = (
        db.query(ExecutionTask)
        .filter_by(analysis_id=a.id, owner_id=current_user.id)
        .order_by(ExecutionTask.id)
        .all()
    )
    return {"summary": execution_summary(tasks), "task": _serialize_task(task)}


def _execute_reassessment(scenario_id: int, meta: dict):
    import app.main as main
    db = main.SessionLocal()
    try:
        scenario = db.get(Scenario, scenario_id)
        if not scenario:
            return
        scenario.status = "running"
        db.commit()
        original = db.get(Analysis, scenario.analysis_id)
        result = run_analysis(
            scenario.business_profile,
            scenario.mode,
            baseline_result=original.result if original else None,
            agents_to_run=scenario.affected_agents,
        )
        compare_results(original.result if original else {}, result, scenario.changed_fields)
        result["reassessment_context"] = meta
        scenario.result = result
        scenario.status = (
            "completed"
            if all(result.get("agent_status", {}).get(name) in {"completed", "reused"} for name in AGENTS)
            else "failed"
        )
        scenario.error = "; ".join(result.get("errors", []))
        db.commit()
    except Exception as exc:
        scenario = db.get(Scenario, scenario_id)
        if scenario:
            scenario.status = "failed"
            scenario.error = str(exc)[:1000]
            db.commit()
    finally:
        db.close()


@router.post("/{analysis_id}/reassess", status_code=202)
def create_reassessment(
    analysis_id: int,
    data: ReassessIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from app.main import pool, _profile

    analysis = _get_owned_analysis(analysis_id, db, current_user)
    if analysis.status != "completed":
        raise HTTPException(409, "Reassessment requires a completed analysis.")
    if analysis.mode == "gemini" and not settings.gemini_api_key:
        raise HTTPException(400, "GEMINI_API_KEY is not configured on the server.")

    if data.snapshot_id is not None:
        snap = db.get(IntelligenceSnapshot, data.snapshot_id)
        if not snap or snap.analysis_id != analysis.id or snap.owner_id != current_user.id:
            raise HTTPException(404, "Intelligence snapshot not found for this analysis.")

    original_profile = _profile(analysis)
    profile = data.business.model_dump() if data.business else original_profile
    changed, affected = changed_assumptions(profile, original_profile, AGENTS)
    if not changed:
        changed = ["reassessment:" + data.reason.strip()]
        affected = ["strategy"]
    if data.snapshot_id is not None:
        for ag in ("market", "competitor", "strategy"):
            if ag not in affected:
                affected.append(ag)

    tasks = (
        db.query(ExecutionTask)
        .filter_by(analysis_id=analysis.id, owner_id=current_user.id)
        .order_by(ExecutionTask.id)
        .all()
    )
    meta = {
        "reason": data.reason.strip(),
        "notes": data.notes.strip(),
        "snapshot_id": data.snapshot_id,
        "execution_summary": execution_summary(tasks) if tasks else None,
    }
    scenario = Scenario(
        analysis_id=analysis.id,
        business_profile=profile,
        changed_fields=changed,
        affected_agents=affected,
        mode=analysis.mode,
        status="queued",
        kind="reassessment",
        label=data.reason.strip()[:120],
    )
    db.add(scenario)
    db.commit()
    db.refresh(scenario)
    pool.submit(_execute_reassessment, scenario.id, meta)
    return {
        "id": scenario.id,
        "analysis_id": analysis.id,
        "status": scenario.status,
        "kind": scenario.kind,
        "label": scenario.label,
        "changed_fields": changed,
        "affected_agents": affected,
    }
