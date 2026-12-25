from io import BytesIO
from uuid import uuid4
from docx import Document
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import app.agents as agents
from app.auth import reset_rate_limiter
from app.database import Base, get_db
from app.main import app
from app.services import research_provider


def test_tavily_competitor_dedup_missing_dates_and_stale_sources(monkeypatch):
    class FakeResp:
        def __init__(self, results):
            self._results = results
        def raise_for_status(self): pass
        def json(self): return {"results": self._results}

    calls = []
    def fake_post(url, json=None, timeout=15):
        calls.append(json["query"])
        if len(calls) == 1:
            return FakeResp([
                {"url": "https://comp-a.example/pricing?fbclid=123", "title": "Comp A Pricing", "content": "Comp A charges INR 499 per month for schools.", "score": 0.85},
                {"url": "https://comp-a.example/pricing/?utm_source=x", "title": "Comp A Pricing", "content": "Duplicate URL", "score": 0.9},
                {"url": "https://mirror.example/copy", "title": "Comp A Pricing", "content": "Comp A charges INR 499 per month for schools.", "score": 0.7},
            ])
        return FakeResp([
            {"url": "https://old-report.example/sector", "title": "Old Market Note", "content": "Legacy industry report from years ago.", "score": 0.65, "published_date": "2015-05-01"},
            {"url": "invalid-url", "title": "Bad", "content": "skip"},
        ])

    monkeypatch.setattr(research_provider.settings, "tavily_api_key", "test-tavily")
    monkeypatch.setattr(research_provider.httpx, "post", fake_post)

    ctx = research_provider.TavilyResearchProvider().competitor_context({
        "industry": "EdTech", "location": "Bengaluru", "target_customers": "Schools", "idea": "Adaptive practice platform"
    })
    assert len(calls) == 2
    assert len(ctx["sources"]) == 2
    assert ctx["evidence_assessment"]["duplicate_count"] == 2
    assert ctx["evidence_assessment"]["skipped_result_count"] == 1
    assert ctx["sources"][0]["published_date"] is None  # Never invented
    assert ctx["sources"][0]["retrieved_at"]  # Retrieval date kept separate


def test_competitor_inconclusive_discovery_and_three_industries(monkeypatch):
    monkeypatch.setattr(agents.settings, "tavily_api_key", "")
    # Inconclusive Gemini response when no sources exist
    monkeypatch.setattr(
        agents,
        "generate_json",
        lambda instr, payload: {
            "discovery_status": "inconclusive",
            "competitors": [],
            "differentiation": ["Conduct customer interviews to identify current alternatives"],
            "underserved_needs": ["Unverified without local research"],
            "intense_competition_areas": [],
            "positioning_options": ["Test narrow pilot positioning"],
            "strategic_implications": "Insufficient competitor evidence; do not assume a clear gap.",
            "positioning": "Validate local alternatives before committing spend.",
        },
    )
    out = agents.run_agent_independently("competitor", {"name": "NicheCo", "idea": "Hyperlocal service for apartment maintenance"}, "gemini")
    assert out["discovery_status"] == "inconclusive"
    assert out["competitors"] == []
    assert not out["sources"]

    # Three distinct industries in demo mode retain structured comparative fields
    for biz in [
        {"name": "Fresh", "industry": "Grocery retail", "location": "Pune", "target_customers": "Students", "idea": "Campus grocery baskets"},
        {"name": "Edu", "industry": "Education technology", "location": "Bengaluru", "target_customers": "Schools", "idea": "Adaptive school practice"},
        {"name": "Pack", "industry": "Sustainable manufacturing", "location": "Mumbai", "target_customers": "Restaurants", "idea": "Molded fiber containers"},
    ]:
        demo_comp = agents.run_agent_independently("competitor", biz, "demo")
        assert demo_comp["discovery_status"] == "demo_hypotheses"
        assert len(demo_comp["competitors"]) == 2
        assert all("category" in c and "pricing" in c for c in demo_comp["competitors"])
        assert demo_comp["positioning_options"] and demo_comp["strategic_implications"]


def test_competitor_findings_flow_to_exports_chat_and_scenarios(tmp_path, monkeypatch):
    import app.main as main
    db_file = tmp_path / "comp_test.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def dep():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = dep
    monkeypatch.setattr(main, "SessionLocal", factory)
    monkeypatch.setattr(main.pool, "submit", lambda fn, *args: fn(*args))
    reset_rate_limiter()
    try:
        with TestClient(app) as c:
            r = c.post("/api/auth/register", json={"display_name": "Comp", "email": "comp@example.com", "password": "Password123!", "confirm_password": "Password123!"})
            c.headers["X-CSRF-Token"] = r.json()["csrf_token"]
            biz = {"name": "PackCo", "industry": "Sustainable manufacturing", "location": "Pune", "target_customers": "Restaurants", "idea": "Compostable food containers for takeaway"}
            aid = c.post("/api/analyses", json={"mode": "demo", "business": biz}).json()["id"]
            docx_bytes = c.get(f"/api/analyses/{aid}/report/docx").content
            text = " ".join(p.text for p in Document(BytesIO(docx_bytes)).paragraphs)
            assert "positioning_options" in text and "strategic_implications" in text

            conv_id = c.post("/api/chat/conversations", json={"analysis_id": aid}).json()["id"]
            chat_res = c.post(f"/api/chat/conversations/{conv_id}/messages", json={"content": "What are the competitor positioning options?", "request_id": str(uuid4())})
            assert chat_res.status_code == 200
            assert "positioning options" in chat_res.json()["messages"][-1]["content"].lower()

            sc = c.post(f"/api/analyses/{aid}/scenarios", json={"business": {**biz, "location": "Bengaluru"}}).json()
            assert "competitor" in sc["affected_agents"]
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()
