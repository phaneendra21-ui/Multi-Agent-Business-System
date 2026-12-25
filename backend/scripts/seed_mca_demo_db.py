"""Repeatable, isolated MCA demonstration database builder for CampusCart (Pune, India).

SAFETY:
- NEVER modifies backend/business_strategy.db (explicitly refuses if target matches production DB).
- Runs the real 7-agent LangGraph workflow (app.agents.run_analysis), real deterministic financial &
  market-sizing calculators, and real persisted Scenario reassessments.
- Optionally performs ONE controlled live Tavily search (--with-tavily) to enrich Market & Competitor
  evidence with genuine retrieved source URLs (never fabricates URLs, dates, or statistics).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROD_DB = (BACKEND_DIR / "business_strategy.db").resolve()
sys.path.insert(0, str(BACKEND_DIR))

DEMO_EMAIL = "mca.demo@stratwise.local"
# Local-only synthetic credential for isolated MCA demo DB generation (NOT a real user password).
# Override with STRATWISE_DEMO_PASSWORD if needed.
DEMO_PASS = os.environ.get("STRATWISE_DEMO_PASSWORD", "DemoPass123!")
DEMO_NAME = "Stratwise MCA Reviewer"

CAMPUSCART_PROFILE = {
    "name": "CampusCart (MCA Demo)",
    "idea": (
        "Hyperlocal scheduled grocery, dairy, and study-essentials delivery serving two adjacent "
        "university hostel clusters in Pune, India. Operates with a compact micro-hub, fixed morning "
        "and evening batch deliveries to reduce last-mile cost, and prepaid weekly student bundles."
    ),
    "industry": "Grocery and retail",
    "location": "Pune, India",
    "target_customers": "Hostel and off-campus university students (18–24) in two Pune clusters",
    "startup_budget": 850000.0,
    "objectives": (
        "Validate repeat weekly order demand, maintain positive contribution margin after packaging "
        "and delivery costs, and reach monthly break-even within the first 6 months of launch."
    ),
    "timeline": "6-month pilot validation phase",
    "context": (
        "MCA Demonstration Case — Illustrative assumptions only. No external financial statements "
        "or verified sales records are implied. Founder-led pilot with 2 part-time delivery runners."
    ),
    "assumptions": {
        "operating_model": "asset_light_micro_hub",
        "sales_channel": "direct_web_app_and_whatsapp",
        "price_per_unit": 650.0,
        "variable_cost_per_unit": 470.0,
        "fixed_monthly_costs": 110000.0,
        "marketing_budget_monthly": 20000.0,
        "downside_units_per_month": 700.0,
        "expected_units_per_month": 1000.0,
        "upside_units_per_month": 1300.0,
        # Complete capital & runway structure (INR)
        "available_starting_cash": 950000.0,
        "setup_capex": 180000.0,
        "equipment_inventory": 320000.0,
        "deposits_prelaunch": 150000.0,
        "working_capital_reserve": 140000.0,
        "contingency_buffer": 60000.0,
    },
    "market_sizing": {
        "segment": "Hostel and PG university students purchasing weekly groceries & essentials",
        "geography": "Two adjacent university hostel clusters, Pune, India",
        "population": 40000,
        "serviceable_percent": 35,
        "obtainable_percent": 8,
        "annual_spend_inr": 3600,
        "methodology": (
            "Illustrative bottom-up assumption: 40,000 target students × INR 3,600 annual spend "
            "(INR 300/month share shifted to CampusCart bundles) = TAM; 35% serviceable within "
            "launch delivery radius = SAM; 8% obtainable share in year 1 = SOM."
        ),
        "demand_evidence": "Illustrative assumption — validate via 50 student interviews and 4-week paid preorder pilot.",
        "entry_constraints": "Campus gate delivery access, hostel curfew windows, quick-commerce price competition, and perishable spoilage.",
        "references": [],
    },
}


def build_demo_db(db_path: Path, with_tavily: bool = False) -> dict:
    resolved = db_path.resolve()
    if resolved == PROD_DB:
        raise SystemExit(f"REFUSING to write to production database: {resolved}")

    resolved.parent.mkdir(parents=True, exist_ok=True)
    os.environ["DATABASE_URL"] = f"sqlite:///{resolved.as_posix()}"

    # Import AFTER setting DATABASE_URL so SQLAlchemy binds strictly to the isolated demo DB
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app import database, models
    from app.auth import hash_password
    from app.agents import AGENTS, run_analysis
    from app.config import settings
    from app.services.market_sizing import calculate_market_size
    from app.services.research_provider import TavilyResearchProvider
    from app.services.scenario_analysis import changed_assumptions, compare_results

    engine = create_engine(f"sqlite:///{resolved.as_posix()}", connect_args={"check_same_thread": False})
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    models.Base.metadata.create_all(bind=engine)

    with Session() as db:
        user = db.query(models.User).filter_by(email=DEMO_EMAIL).first()
        if not user:
            user = models.User(
                email=DEMO_EMAIL,
                display_name=DEMO_NAME,
                password_hash=hash_password(DEMO_PASS),
                is_active=True,
            )
            db.add(user)
            db.flush()

        # Idempotent: reuse existing CampusCart demo business if already built
        biz = db.query(models.Business).filter_by(owner_id=user.id, name=CAMPUSCART_PROFILE["name"]).first()
        if biz:
            analysis = db.query(models.Analysis).filter_by(business_id=biz.id).order_by(models.Analysis.id.desc()).first()
            scenarios = db.query(models.Scenario).filter_by(analysis_id=analysis.id).all() if analysis else []
            return {
                "status": "already_exists",
                "db_path": str(resolved),
                "business_id": biz.id,
                "analysis_id": analysis.id if analysis else None,
                "scenario_count": len(scenarios),
            }

        biz = models.Business(
            owner_id=user.id,
            name=CAMPUSCART_PROFILE["name"],
            idea=CAMPUSCART_PROFILE["idea"],
            industry=CAMPUSCART_PROFILE["industry"],
            location=CAMPUSCART_PROFILE["location"],
            target_customers=CAMPUSCART_PROFILE["target_customers"],
            startup_budget=CAMPUSCART_PROFILE["startup_budget"],
            objectives=CAMPUSCART_PROFILE["objectives"],
            timeline=CAMPUSCART_PROFILE["timeline"],
            context=CAMPUSCART_PROFILE["context"],
            assumptions=CAMPUSCART_PROFILE["assumptions"],
            market_sizing=CAMPUSCART_PROFILE["market_sizing"],
            stage="validating",
            business_model="B2C Scheduled Hyperlocal Delivery",
        )
        db.add(biz)
        db.flush()

        # Execute the REAL 7-agent LangGraph workflow
        result = run_analysis(CAMPUSCART_PROFILE, "demo")
        result["business_snapshot"] = CAMPUSCART_PROFILE

        tavily_status = "skipped"
        tavily_counts = {"market": 0, "competitor": 0}
        if with_tavily and settings.tavily_api_key:
            try:
                provider = TavilyResearchProvider()
                mkt_ctx = provider.market_context(CAMPUSCART_PROFILE)
                comp_ctx = provider.competitor_context(CAMPUSCART_PROFILE)
                if mkt_ctx.get("sources"):
                    result["agents"]["market"]["sources"] = mkt_ctx["sources"]
                    result["agents"]["market"]["evidence_classification"] = mkt_ctx.get("evidence_classification", "Retrieved via Tavily web search")
                    result["agents"]["market"]["evidence_assessment"] = mkt_ctx.get("evidence_assessment", {"quality": "Moderate", "basis": "Live Tavily web snippets"})
                    result["agents"]["market"]["market_sizing"] = calculate_market_size(CAMPUSCART_PROFILE, mkt_ctx["sources"])
                    tavily_counts["market"] = len(mkt_ctx["sources"])
                if comp_ctx.get("sources"):
                    result["agents"]["competitor"]["sources"] = comp_ctx["sources"]
                    result["agents"]["competitor"]["evidence_classification"] = comp_ctx.get("evidence_classification", "Retrieved via Tavily web search")
                    result["agents"]["competitor"]["evidence_assessment"] = comp_ctx.get("evidence_assessment", {"quality": "Moderate", "basis": "Live Tavily web snippets"})
                    tavily_counts["competitor"] = len(comp_ctx["sources"])
                result["decision"]["decision_drivers"]["evidence_basis"] = (
                    f"Demo 7-agent synthesis enriched with {tavily_counts['market']} market and "
                    f"{tavily_counts['competitor']} competitor live Tavily source(s)."
                )
                tavily_status = "ok"
            except Exception as exc:
                tavily_status = f"error:{type(exc).__name__}"

        analysis = models.Analysis(
            owner_id=user.id,
            business_id=biz.id,
            mode="demo",
            status="completed",
            result=result,
        )
        db.add(analysis)
        db.flush()

        # Two REAL persisted Scenario Reassessments via changed_assumptions + run_analysis + compare_results
        scenario_specs = [
            (
                "Upside Bundle Pricing (+10.8% price, +15% demand)",
                {
                    **CAMPUSCART_PROFILE,
                    "assumptions": {
                        **CAMPUSCART_PROFILE["assumptions"],
                        "price_per_unit": 720.0,
                        "expected_units_per_month": 1150.0,
                        "marketing_budget_monthly": 28000.0,
                    },
                },
            ),
            (
                "Cost Shock & Lower Demand (+14.9% var cost, -28% demand)",
                {
                    **CAMPUSCART_PROFILE,
                    "assumptions": {
                        **CAMPUSCART_PROFILE["assumptions"],
                        "variable_cost_per_unit": 540.0,
                        "expected_units_per_month": 720.0,
                        "fixed_monthly_costs": 125000.0,
                    },
                },
            ),
        ]

        saved_scenarios = []
        for label, revised_profile in scenario_specs:
            changed, affected = changed_assumptions(revised_profile, CAMPUSCART_PROFILE, AGENTS)
            revised_res = run_analysis(revised_profile, "demo", baseline_result=result, agents_to_run=affected)
            compare_results(result, revised_res, changed)
            sc = models.Scenario(
                analysis_id=analysis.id,
                kind="what_if",
                label=label,
                status="completed",
                business_profile=revised_profile,
                changed_fields=changed,
                affected_agents=affected,
                result=revised_res,
            )
            db.add(sc)
            db.flush()
            exp_rev = (revised_res["agents"]["finance"]["calculation"].get("expected_case") or {})
            rw_rev = ((revised_res["agents"]["finance"]["calculation"].get("runway") or {}).get("expected") or {})
            saved_scenarios.append({
                "id": sc.id,
                "label": label,
                "changed_fields": changed,
                "affected_agents": affected,
                "decision": revised_res["decision"]["decision"],
                "expected_monthly_net_profit": exp_rev.get("monthly_net_profit"),
                "break_even_units": exp_rev.get("break_even_units_per_month"),
                "runway_status": rw_rev.get("status"),
                "runway_months": rw_rev.get("runway_months"),
            })

        db.commit()
        exp_base = result["agents"]["finance"]["calculation"].get("expected_case") or {}
        rw_base = ((result["agents"]["finance"]["calculation"].get("runway") or {}).get("expected") or {})
        cap_base = result["agents"]["finance"]["calculation"].get("capital_requirement") or {}
        return {
            "status": "created",
            "db_path": str(resolved),
            "demo_email": DEMO_EMAIL,
            "business_id": biz.id,
            "analysis_id": analysis.id,
            "decision": result["decision"]["decision"],
            "agent_status": result["agent_status"],
            "tavily_status": tavily_status,
            "tavily_counts": tavily_counts,
            "baseline_financials": {
                "monthly_revenue": exp_base.get("monthly_revenue"),
                "monthly_net_profit": exp_base.get("monthly_net_profit"),
                "break_even_units": exp_base.get("break_even_units_per_month"),
                "annual_roi_percent": exp_base.get("annual_roi_percent"),
                "payback_months": exp_base.get("payback_months"),
                "runway_status": rw_base.get("status"),
                "total_initial_capital": cap_base.get("total_initial_capital_inr"),
                "prelaunch_outflow": cap_base.get("prelaunch_outflow_inr"),
                "launch_cash": cap_base.get("launch_cash_inr"),
            },
            "market_sizing": result["agents"]["market"]["market_sizing"].get("values"),
            "scenarios": saved_scenarios,
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--db-path",
        default=str(BACKEND_DIR / "demo_data" / "stratwise_mca_demo.db"),
    )
    parser.add_argument("--with-tavily", action="store_true")
    args = parser.parse_args()
    summary = build_demo_db(Path(args.db_path), with_tavily=args.with_tavily)
    print(json.dumps(summary, indent=2))
