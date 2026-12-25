from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.auth import reset_rate_limiter
from app.database import Base, get_db
from app.main import app
from app.models import Analysis, Business, Report, Scenario


def _fresh_db(tmp_path, monkeypatch):
    import app.main as main
    db_file = tmp_path / "reports_history_test.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def dep():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = dep
    monkeypatch.setattr(main, "SessionLocal", factory)
    reset_rate_limiter()
    return engine, factory


def test_paged_search_filter_sort_archive_and_safe_delete_with_55_records(tmp_path, monkeypatch):
    engine, factory = _fresh_db(tmp_path, monkeypatch)
    try:
        with TestClient(app) as c, TestClient(app) as other:
            r1 = c.post("/api/auth/register", json={"display_name": "Owner", "email": "rep@example.com", "password": "Password123!", "confirm_password": "Password123!"})
            c.headers["X-CSRF-Token"] = r1.json()["csrf_token"]
            owner_id = r1.json()["user"]["id"]

            r2 = other.post("/api/auth/register", json={"display_name": "Other", "email": "other2@example.com", "password": "Password123!", "confirm_password": "Password123!"})
            other.headers["X-CSRF-Token"] = r2.json()["csrf_token"]

            base_time = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
            with factory() as db:
                for i in range(55):
                    name = "Workflow Venture" if i < 20 else ("Alpha Retail" if i == 54 else f"Venture {i:02d}")
                    industry = "EdTech" if i % 3 == 0 else "Retail"
                    mode = "gemini" if i % 5 == 0 else "demo"
                    dec = "PROCEED" if i % 4 == 0 else ("RECONSIDER" if i % 7 == 0 else "PROCEED WITH CAUTION")
                    b = Business(owner_id=owner_id, name=name, idea=f"Business idea number {i} for testing pagination", industry=industry, location="Pune")
                    db.add(b)
                    db.flush()
                    a = Analysis(
                        owner_id=owner_id,
                        business_id=b.id,
                        status="completed",
                        mode=mode,
                        created_at=base_time + timedelta(days=i),
                        result={
                            "business_snapshot": {"id": b.id, "name": name, "idea": b.idea, "industry": industry, "location": "Pune", "assumptions": {}},
                            "decision": {"decision": dec},
                            "agents": {},
                        },
                    )
                    db.add(a)
                    db.flush()
                    if i == 54:
                        db.add(Scenario(analysis_id=a.id, business_profile=a.result["business_snapshot"], status="completed"))
                        db.add(Report(analysis_id=a.id, format="pdf"))
                db.commit()

            # Pagination across 55 entries
            p1 = c.get("/api/analyses/paged?page=1&page_size=12").json()
            assert p1["total"] == 55 and p1["total_pages"] == 5 and len(p1["items"]) == 12
            assert p1["items"][0]["business"]["name"] == "Alpha Retail"
            assert set(p1["industries"]) == {"EdTech", "Retail"}

            p5 = c.get("/api/analyses/paged?page=5&page_size=12").json()
            assert len(p5["items"]) == 7

            # Search repeated title preserves all 20 records
            wf = c.get("/api/analyses/paged?q=Workflow+Venture&page_size=50").json()
            assert wf["total"] == 20

            # Filter mode + decision + industry + date range + sort
            filtered = c.get("/api/analyses/paged?mode=gemini&decision=PROCEED&industry=EdTech&sort=oldest").json()
            assert all(x["mode"] == "gemini" and x["result"]["decision"]["decision"] == "PROCEED" and x["business"]["industry"] == "EdTech" for x in filtered["items"])

            dated = c.get("/api/analyses/paged?date_from=2027-01-20&date_to=2027-01-25").json()
            assert dated["total"] == 5

            sorted_asc = c.get("/api/analyses/paged?sort=name_asc&page_size=5").json()
            assert sorted_asc["items"][0]["business"]["name"] == "Alpha Retail"

            # Archive and restore preserves record
            alpha_id = p1["items"][0]["id"]
            assert other.post(f"/api/analyses/{alpha_id}/archive").status_code == 404
            assert c.post(f"/api/analyses/{alpha_id}/archive").status_code == 200
            assert c.get("/api/analyses/paged?archived=active").json()["total"] == 54
            assert c.get("/api/analyses/paged?archived=archived").json()["total"] == 1
            assert c.post(f"/api/analyses/{alpha_id}/unarchive").status_code == 200
            assert c.get("/api/analyses/paged?archived=active").json()["total"] == 55

            # Delete safeguards: rejected without confirm=true, allowed with confirm=true
            assert other.delete(f"/api/analyses/{alpha_id}?confirm=true").status_code == 404
            assert c.delete(f"/api/analyses/{alpha_id}").status_code == 409
            assert c.delete(f"/api/analyses/{alpha_id}?confirm=true").status_code == 204
            assert c.get("/api/analyses/paged?archived=all").json()["total"] == 54
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()
