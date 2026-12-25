"""Phase 14 tests for source provenance/recency and decision driver traceability."""
from datetime import datetime, timedelta, timezone
from app.agents import _decision_drivers, run_analysis
from app.services.research_provider import TavilyResearchProvider
from app.services.sample_analyses import get_sample, list_samples


def test_research_source_provenance_and_recency_classifications():
    provider = TavilyResearchProvider()
    recent_date = (datetime.now(timezone.utc).date() - timedelta(days=30)).isoformat()
    old_date = (datetime.now(timezone.utc).date() - timedelta(days=900)).isoformat()
    raw = [
        {
            "title": "Recent Report",
            "url": "https://Example.COM/market-report?utm_source=test",
            "content": "Recent urban delivery demand trends across tier-1 campuses.",
            "score": 0.82,
            "published_date": recent_date,
        },
        {
            "title": "Dated Study",
            "url": "https://archive.example.org/2021-brief",
            "content": "Older retail study with historical pricing estimates.",
            "score": 0.65,
            "published_date": old_date,
        },
        {
            "title": "Undated Directory",
            "url": "https://directory.example.net/vendors",
            "content": "Directory listing of packaging manufacturers without date.",
            "score": 0.55,
            "published_date": None,
        },
    ]
    sources, duplicates, skipped = provider._process_results(raw, "2026-12-18T12:00:00+00:00")
    assert duplicates == 0
    assert skipped == 0
    assert len(sources) == 3

    by_title = {src["title"]: src for src in sources}
    assert by_title["Recent Report"]["source_domain"] == "example.com"
    assert by_title["Recent Report"]["recency_status"] == "recent_within_730_days"
    assert by_title["Recent Report"]["claim_provenance"] == "Retrieved web snippet (unverified third-party source)"

    assert by_title["Dated Study"]["source_domain"] == "archive.example.org"
    assert by_title["Dated Study"]["recency_status"] == "dated_over_730_days"

    # Undated source must stay explicitly publication_date_unavailable, never marked outdated.
    assert by_title["Undated Directory"]["source_domain"] == "directory.example.net"
    assert by_title["Undated Directory"]["published_date"] is None
    assert by_title["Undated Directory"]["recency_status"] == "publication_date_unavailable"


def test_decision_drivers_three_distinct_businesses_and_incomplete_inputs():
    food = {
        "name": "CampusCart",
        "industry": "Online grocery delivery",
        "location": "Bengaluru",
        "target_customers": "Hostel students",
        "revenue_model": "Subscription plus per-order fee",
        "idea": "20-minute late-night campus grocery delivery from dark stores.",
        "startup_budget": 450000,
        "assumptions": {
            "fixed_monthly_costs": 85000,
            "price_per_unit": 260,
            "variable_cost_per_unit": 195,
            "expected_units_per_month": 2100,
            "downside_units_per_month": 1300,
            "upside_units_per_month": 2800,
            "marketing_budget_monthly": 20000,
        },
    }
    edtech = {
        "name": "LearnLoop AI",
        "industry": "AI-powered education platform",
        "location": "Pune",
        "target_customers": "Engineering undergraduates",
        "revenue_model": "Semester SaaS license",
        "idea": "Adaptive coding lab feedback and mock viva tutor for colleges.",
        "startup_budget": 600000,
        "assumptions": {
            "fixed_monthly_costs": 120000,
            "price_per_unit": 900,
            "variable_cost_per_unit": 180,
            "expected_units_per_month": 300,
            "downside_units_per_month": 180,
            "upside_units_per_month": 450,
            "marketing_budget_monthly": 30000,
        },
    }
    packaging = {
        "name": "TerraForm Pack",
        "industry": "Eco-friendly packaging",
        "location": "Coimbatore",
        "target_customers": "D2C cloud kitchens",
        "revenue_model": "B2B wholesale supply",
        "idea": "Bagasse molded takeaway containers replacing single-use plastic.",
        "startup_budget": 1200000,
        "assumptions": {
            "fixed_monthly_costs": 190000,
            "price_per_unit": 18,
            "variable_cost_per_unit": 12,
            "expected_units_per_month": 45000,
            "downside_units_per_month": 30000,
            "upside_units_per_month": 60000,
            "marketing_budget_monthly": 25000,
        },
    }

    results = [run_analysis(biz, "demo") for biz in (food, edtech, packaging)]
    for res in results:
        drivers = (res.get("decision") or {}).get("decision_drivers") or {}
        assert "Deterministic expected net profit" in drivers["financial_basis"]
        assert "INR" in drivers["most_sensitive_lever"]
        assert "identified risks" in drivers["risk_basis"]
        assert "Demo mode illustrative data" in drivers["evidence_basis"]

    # Distinct recommendations/rationale across industries, not identical boilerplate.
    rationales = {" | ".join((r.get("decision") or {}).get("rationale") or []) for r in results}
    assert len(rationales) == 3

    incomplete_drivers = _decision_drivers(
        {
            "finance": {"calculation": {"status": "incomplete", "missing_inputs": ["selling_price_per_unit_inr"]}},
            "risk": {"risks": []},
            "market": {"sources": [{"url": "https://example.org/a"}], "evidence_assessment": {"quality": "Limited"}},
            "competitor": {"sources": []},
        },
        mode="gemini",
    )
    assert "Incomplete financial inputs" in incomplete_drivers["financial_basis"]
    assert "selling_price_per_unit_inr" in incomplete_drivers["financial_basis"]
    assert incomplete_drivers["most_sensitive_lever"] == "Unavailable until complete financial inputs are provided."
    assert incomplete_drivers["risk_basis"] == "No structured risk items saved."
    assert "1 market and 0 competitor Tavily source(s)" in incomplete_drivers["evidence_basis"]


def test_offline_sample_snapshots_include_decision_drivers():
    samples = list_samples()
    assert len(samples) == 3
    for item in samples:
        sample = get_sample(item["slug"])
        drivers = (sample["result"].get("decision") or {}).get("decision_drivers") or {}
        assert drivers.get("financial_basis")
        assert drivers.get("most_sensitive_lever")
        assert drivers.get("risk_basis")
        assert drivers.get("evidence_basis")
