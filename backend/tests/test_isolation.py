from uuid import uuid4
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.auth import reset_rate_limiter
from app.database import Base, get_db
from app.main import app
from app.models import Analysis, Business, ChatConversation, Report


def _fresh_db(tmp_path, monkeypatch):
    import app.main as main
    db_file = tmp_path / "isolation_test.db"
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
    return engine, factory


def _register(client: TestClient, email: str, name: str):
    res = client.post(
        "/api/auth/register",
        json={"display_name": name, "email": email, "password": "Password123!", "confirm_password": "Password123!"},
    )
    assert res.status_code == 201
    client.headers["X-CSRF-Token"] = res.json()["csrf_token"]
    return res.json()["user"]


def test_full_cross_user_data_isolation_and_idor_prevention(tmp_path, monkeypatch):
    engine, _ = _fresh_db(tmp_path, monkeypatch)
    try:
        with TestClient(app) as ca, TestClient(app) as cb:
            _register(ca, "owner@example.com", "Owner User")
            _register(cb, "other@example.com", "Other User")

            # User A creates business, analysis, report, scenario, followup, and chat conversation
            req_id = str(uuid4())
            biz_payload = {
                "name": "Alpha Grocery",
                "idea": "Hyperlocal organic grocery delivery for apartment complexes",
                "industry": "Retail",
                "location": "Pune",
                "target_customers": "Apartment families",
                "startup_budget": 100000,
                "objectives": "Pilot in one zone",
                "timeline": "6 months",
                "context": "Local farmers",
                "assumptions": {},
            }
            created = ca.post("/api/analyses", json={"mode": "demo", "request_id": req_id, "business": biz_payload})
            assert created.status_code == 202
            aid = created.json()["id"]
            a_data = ca.get(f"/api/analyses/{aid}").json()
            assert a_data["status"] == "completed"
            bid = a_data["business_id"]

            # Generate PDF & DOCX reports for User A
            assert ca.get(f"/api/analyses/{aid}/report/pdf").content.startswith(b"%PDF")
            assert ca.get(f"/api/analyses/{aid}/report/docx").content.startswith(b"PK")
            reports_a = ca.get("/api/reports").json()
            assert len(reports_a) == 2
            rid = reports_a[0]["id"]

            # Scenario & followup for User A
            sc = ca.post(f"/api/analyses/{aid}/scenarios", json={"business": {**biz_payload, "startup_budget": 150000}})
            assert sc.status_code == 202
            sid = sc.json()["id"]
            assert ca.post(f"/api/analyses/{aid}/followups", json={"question": "What is the biggest risk?"}).status_code == 201

            # Chat conversation linked to User A's analysis & report
            chat = ca.post("/api/chat/conversations", json={"analysis_id": aid, "report_id": rid})
            assert chat.status_code == 201
            cid = chat.json()["id"]
            msg = ca.post(f"/api/chat/conversations/{cid}/messages", json={"content": "Summarise this report", "request_id": str(uuid4())})
            assert msg.status_code == 200

            # User B creates one separate business so we verify delete isolation too
            b_other = cb.post("/api/businesses", json={"name": "Beta Services", "idea": "Independent accounting automation for freelancers"})
            assert b_other.status_code == 201
            b_other_id = b_other.json()["id"]

            # User B lists must NOT include any of User A's resources
            assert [b["id"] for b in cb.get("/api/businesses").json()] == [b_other_id]
            assert cb.get("/api/analyses").json() == []
            assert cb.get("/api/reports").json() == []
            assert cb.get("/api/chat/contexts").json()["analyses"] == []
            assert cb.get("/api/chat/conversations").json() == []

            # User B direct IDOR attempts on every resource must return 404 (or 409 for request_id conflict)
            assert cb.get(f"/api/businesses/{bid}").status_code == 404
            assert cb.put(f"/api/businesses/{bid}", json=biz_payload).status_code == 404
            assert cb.delete(f"/api/businesses/{bid}").status_code == 404
            assert cb.post("/api/analyses", json={"mode": "demo", "business_id": bid}).status_code == 404
            assert cb.post("/api/analyses", json={"mode": "demo", "request_id": req_id, "business": biz_payload}).status_code == 409

            for path in (
                f"/api/analyses/{aid}",
                f"/api/analyses/{aid}/status",
                f"/api/analyses/{aid}/agents",
                f"/api/analyses/{aid}/executions",
                f"/api/analyses/{aid}/scenarios",
                f"/api/analyses/{aid}/strategies",
                f"/api/analyses/{aid}/history",
                f"/api/analyses/{aid}/followups",
                f"/api/analyses/{aid}/report",
                f"/api/analyses/{aid}/report/pdf",
                f"/api/analyses/{aid}/report/docx",
                f"/api/scenarios/{sid}",
            ):
                assert cb.get(path).status_code == 404, path

            assert cb.post(f"/api/analyses/{aid}/scenarios", json={"business": {**biz_payload, "startup_budget": 120000}}).status_code == 404
            assert cb.post(f"/api/analyses/{aid}/strategies", json={"label": "Hack", "business": {**biz_payload, "startup_budget": 120000}}).status_code == 404
            assert cb.post(f"/api/analyses/{aid}/followups", json={"question": "Can I read this?"}).status_code == 404

            # Chat IDOR attempts by User B
            assert cb.post("/api/chat/conversations", json={"analysis_id": aid}).status_code == 404
            assert cb.post("/api/chat/conversations", json={"report_id": rid}).status_code == 404
            assert cb.get(f"/api/chat/conversations/{cid}").status_code == 404
            assert cb.patch(f"/api/chat/conversations/{cid}", json={"title": "Hijacked"}).status_code == 404
            assert cb.delete(f"/api/chat/conversations/{cid}").status_code == 404
            assert cb.post(f"/api/chat/conversations/{cid}/messages", json={"content": "Leak it", "request_id": str(uuid4())}).status_code == 404

            # Safe deletion policy: User A's business has linked records -> 409, zero silent data loss
            assert ca.delete(f"/api/businesses/{bid}").status_code == 409
            assert ca.get(f"/api/businesses/{bid}").status_code == 200
            assert ca.get(f"/api/analyses/{aid}").status_code == 200
            # User B's empty business CAN be safely deleted -> 204
            assert cb.delete(f"/api/businesses/{b_other_id}").status_code == 204
            assert cb.get(f"/api/businesses/{b_other_id}").status_code == 404
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def test_legacy_records_hidden_until_deliberate_owner_claim_and_reversible(tmp_path, monkeypatch):
    engine, factory = _fresh_db(tmp_path, monkeypatch)
    try:
        # Seed pre-auth legacy records (owner_id=None)
        with factory() as db:
            b = Business(name="Legacy Cafe", idea="Specialty coffee kiosk near transit hub")
            db.add(b)
            db.flush()
            a = Analysis(business_id=b.id, mode="demo", status="completed", result={"business_snapshot": {"id": b.id, "name": b.name, "idea": b.idea, "assumptions": {}}, "decision": {"decision": "PROCEED"}, "agents": {}})
            db.add(a)
            db.flush()
            r = Report(analysis_id=a.id, format="pdf")
            c = ChatConversation(title="Legacy chat", analysis_id=a.id, response_mode="local")
            db.add_all([r, c])
            db.commit()
            legacy_bid, legacy_aid, legacy_cid = b.id, a.id, c.id

        with TestClient(app) as owner_client, TestClient(app) as member_client:
            _register(owner_client, "owner@example.com", "Owner User")
            _register(member_client, "member@example.com", "Member User")

            # Neither user can read unclaimed legacy records
            assert owner_client.get("/api/analyses").json() == []
            assert member_client.get("/api/analyses").json() == []
            assert owner_client.get(f"/api/analyses/{legacy_aid}").status_code == 404
            assert member_client.get(f"/api/businesses/{legacy_bid}").status_code == 404
            assert owner_client.get(f"/api/chat/conversations/{legacy_cid}").status_code == 404

            # Member cannot claim legacy records
            assert member_client.get("/api/account/legacy-records").json()["eligible"] is False
            assert member_client.post("/api/account/legacy-records/claim").status_code == 403

            # Owner sees unclaimed count and claims deliberately
            status_before = owner_client.get("/api/account/legacy-records").json()
            assert status_before["eligible"] is True and status_before["unclaimed"]["analyses"] == 1
            claimed = owner_client.post("/api/account/legacy-records/claim").json()
            assert claimed["claimed"] == {"businesses": 1, "analyses": 1, "conversations": 1}

            # Owner now sees claimed records; Member still blocked (404)
            assert len(owner_client.get("/api/analyses").json()) == 1
            assert owner_client.get(f"/api/analyses/{legacy_aid}").status_code == 200
            assert member_client.get(f"/api/analyses/{legacy_aid}").status_code == 404
            assert member_client.get(f"/api/chat/conversations/{legacy_cid}").status_code == 404

            # Claim is reversible
            reverted = owner_client.post("/api/account/legacy-records/unclaim").json()
            assert reverted["reverted"] == {"businesses": 1, "analyses": 1, "conversations": 1}
            assert owner_client.get("/api/analyses").json() == []
            assert owner_client.get(f"/api/analyses/{legacy_aid}").status_code == 404
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()
