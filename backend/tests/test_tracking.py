from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.auth import reset_rate_limiter
from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.services import research_provider


def _fresh_db(tmp_path, monkeypatch):
    import app.main as main
    db_file = tmp_path / "tracking_test.db"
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
    return engine


def test_intelligence_refresh_snapshots_failure_preservation_and_reassessment(tmp_path, monkeypatch):
    engine = _fresh_db(tmp_path, monkeypatch)
    try:
        with TestClient(app) as c, TestClient(app) as other:
            r1 = c.post("/api/auth/register", json={"display_name": "Track", "email": "track@example.com", "password": "Password123!", "confirm_password": "Password123!"})
            c.headers["X-CSRF-Token"] = r1.json()["csrf_token"]
            r2 = other.post("/api/auth/register", json={"display_name": "Other", "email": "other3@example.com", "password": "Password123!", "confirm_password": "Password123!"})
            other.headers["X-CSRF-Token"] = r2.json()["csrf_token"]

            biz = {"name": "TrackCo", "idea": "B2B cold-chain logistics for regional farms", "industry": "Logistics", "location": "Pune", "target_customers": "Farms", "startup_budget": 400000}
            aid = c.post("/api/analyses", json={"mode": "demo", "business": biz}).json()["id"]
            original = c.get(f"/api/analyses/{aid}").json()

            # Refresh rejected when TAVILY_API_KEY is not configured
            monkeypatch.setattr(settings, "tavily_api_key", "")
            assert c.post(f"/api/analyses/{aid}/refresh-intelligence", json={"scope": "both"}).status_code == 400

            # Refresh #1 succeeds with mocked Tavily
            monkeypatch.setattr(settings, "tavily_api_key", "tavily-test")
            monkeypatch.setattr(
                research_provider.TavilyResearchProvider,
                "market_context",
                lambda self, b: {"sources": [{"title": "Agri Report", "url": "https://example.org/agri", "relevant_context": "Cold-chain demand rising", "retrieved_at": "2026-12-18T10:00:00Z", "published_date": None}]},
            )
            monkeypatch.setattr(
                research_provider.TavilyResearchProvider,
                "competitor_context",
                lambda self, b: {"sources": [{"title": "Competitor A", "url": "https://example.org/comp-a", "relevant_context": "Regional cold-chain", "retrieved_at": "2026-12-18T10:00:00Z", "published_date": "2026-10-01"}]},
            )
            snap1 = c.post(f"/api/analyses/{aid}/refresh-intelligence", json={"scope": "both"})
            assert snap1.status_code == 201
            s1 = snap1.json()
            assert s1["diff_summary"]["market"]["added_count"] == 1
            assert s1["impact_summary"]["missing_publication_dates"] == 1

            # Refresh #2 fails -> 502, failed snapshot saved, prior snapshot & original analysis preserved
            def fail_tavily(self, b):
                raise RuntimeError("Tavily timeout")

            monkeypatch.setattr(research_provider.TavilyResearchProvider, "market_context", fail_tavily)
            failed = c.post(f"/api/analyses/{aid}/refresh-intelligence", json={"scope": "both"})
            assert failed.status_code == 502
            snaps = c.get(f"/api/analyses/{aid}/intelligence-snapshots").json()
            assert len(snaps) == 2 and snaps[0]["status"] == "failed" and snaps[1]["status"] == "completed"
            assert c.get(f"/api/analyses/{aid}").json() == original

            # Execution tracking: auto-seeded from roadmap, update status/overdue/blocked, add task
            exec_data = c.get(f"/api/analyses/{aid}/execution").json()
            assert exec_data["summary"]["total"] >= 3
            first_task_id = exec_data["tasks"][0]["id"]
            upd = c.patch(
                f"/api/analyses/{aid}/execution/{first_task_id}",
                json={"status": "completed", "priority": "high", "due_date": "2026-12-20", "notes": "Done", "completion_evidence": "3 farm interviews"},
            )
            assert upd.status_code == 200 and upd.json()["summary"]["completed"] == 1

            added = c.post(f"/api/analyses/{aid}/execution", json={"phase": "short_term", "title": "Check cold truck lease", "priority": "high", "due_date": "2020-01-01"})
            assert added.status_code == 201 and added.json()["summary"]["overdue"] == 1

            # Ownership isolation
            assert other.get(f"/api/analyses/{aid}/intelligence-snapshots").status_code == 404
            assert other.get(f"/api/analyses/{aid}/execution").status_code == 404
            assert other.patch(f"/api/analyses/{aid}/execution/{first_task_id}", json={"status": "blocked"}).status_code == 404
            assert other.post(f"/api/analyses/{aid}/reassess", json={"reason": "Hack"}).status_code == 404

            # Deliberate versioned reassessment preserves original analysis
            reassess = c.post(
                f"/api/analyses/{aid}/reassess",
                json={"reason": "New market or competitor evidence", "notes": "Agri report reviewed", "snapshot_id": s1["id"]},
            )
            assert reassess.status_code == 202
            sc = c.get(f"/api/scenarios/{reassess.json()['id']}").json()
            assert sc["status"] == "completed" and sc["kind"] == "reassessment"
            assert sc["result"]["reassessment_context"]["snapshot_id"] == s1["id"]
            assert c.get(f"/api/analyses/{aid}").json() == original
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()
