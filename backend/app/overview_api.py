"""Prompt 10: Unified Workspace Overview endpoint returning real owner-scoped counts & signals."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.auth import get_current_user
from app.database import get_db
from app.models import (
    Analysis,
    Business,
    BusinessAsset,
    BusinessInsight,
    ChatConversation,
    DataImportBatch,
    ExecutionTask,
    MarketEntity,
    MarketOpportunity,
    MarketSignal,
    NetworkRelationship,
    PerformanceKPI,
    PipelineItem,
    PriceObservation,
    Report,
    RevenueActual,
    User,
)

router = APIRouter(prefix="/api/workspace", tags=["workspace-overview"])


@router.get("/overview")
def workspace_overview(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    uid = current_user.id
    businesses = db.query(Business).filter(Business.owner_id == uid, Business.archived_at.is_(None)).order_by(Business.created_at.desc()).all()
    analyses = db.query(Analysis).filter(Analysis.owner_id == uid).order_by(Analysis.created_at.desc()).all()
    completed = [a for a in analyses if a.status == "completed"]
    a_ids = [a.id for a in analyses]
    report_count = db.query(Report.id).filter(Report.analysis_id.in_(a_ids)).count() if a_ids else 0
    rev_actuals = db.query(RevenueActual).filter(RevenueActual.owner_id == uid).all()
    actual_rev_sum = sum(r.gross_revenue for r in rev_actuals if r.data_class == "actual")
    imported_rev_sum = sum(r.gross_revenue for r in rev_actuals if r.data_class == "imported")

    tasks = db.query(ExecutionTask).filter(ExecutionTask.owner_id == uid).all()
    open_tasks = [t for t in tasks if t.status != "completed"]
    pipeline = db.query(PipelineItem).filter(PipelineItem.owner_id == uid).all()
    active_pipe = [p for p in pipeline if p.stage not in {"won", "lost"}]

    return {
        "counts": {
            "businesses": len(businesses),
            "analyses": len(analyses),
            "completed_analyses": len(completed),
            "reports": report_count,
            "conversations": db.query(ChatConversation.id).filter(ChatConversation.owner_id == uid).count(),
            "market_entities": db.query(MarketEntity.id).filter(MarketEntity.owner_id == uid).count(),
            "price_observations": db.query(PriceObservation.id).filter(PriceObservation.owner_id == uid).count(),
            "market_signals": db.query(MarketSignal.id).filter(MarketSignal.owner_id == uid).count(),
            "opportunities": db.query(MarketOpportunity.id).filter(MarketOpportunity.owner_id == uid).count(),
            "insights": db.query(BusinessInsight.id).filter(BusinessInsight.owner_id == uid).count(),
            "relationships": db.query(NetworkRelationship.id).filter(NetworkRelationship.owner_id == uid).count(),
            "kpis": db.query(PerformanceKPI.id).filter(PerformanceKPI.owner_id == uid).count(),
            "revenue_entries": len(rev_actuals),
            "pipeline_open": len(active_pipe),
            "tasks_open": len(open_tasks),
            "tasks_total": len(tasks),
            "assets": db.query(BusinessAsset.id).filter(BusinessAsset.owner_id == uid).count(),
            "imports": db.query(DataImportBatch.id).filter(DataImportBatch.owner_id == uid, DataImportBatch.status == "committed").count(),
        },
        "revenue_summary": {
            "has_entries": len(rev_actuals) > 0,
            "actual_gross_revenue": round(actual_rev_sum, 2),
            "imported_gross_revenue": round(imported_rev_sum, 2),
            "currency": rev_actuals[0].currency if rev_actuals else "INR",
        },
        "recent_businesses": [
            {
                "id": b.id,
                "name": b.name,
                "industry": b.industry,
                "location": b.location,
                "stage": b.stage or "idea",
            }
            for b in businesses[:6]
        ],
        "recent_signals": [
            {
                "id": s.id,
                "title": s.title,
                "source_domain": s.source_domain,
                "data_class": s.data_class,
                "observed_date": s.observed_date,
                "source_url": s.source_url,
            }
            for s in db.query(MarketSignal).filter(MarketSignal.owner_id == uid).order_by(MarketSignal.id.desc()).limit(5).all()
        ],
        "recent_insights": [
            {
                "id": i.id,
                "title": i.title,
                "category": i.category,
                "data_class": i.data_class,
                "status": i.status,
            }
            for i in db.query(BusinessInsight).filter(BusinessInsight.owner_id == uid).order_by(BusinessInsight.id.desc()).limit(5).all()
        ],
        "open_actions": [
            {
                "id": t.id,
                "title": t.title,
                "priority": t.priority,
                "status": t.status,
                "source_type": t.source_type or "roadmap",
                "due_date": t.due_date,
            }
            for t in open_tasks[:6]
        ],
    }
