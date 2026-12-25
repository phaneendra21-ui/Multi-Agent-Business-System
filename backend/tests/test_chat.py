import json
from uuid import uuid4
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.auth import reset_rate_limiter
from app.database import Base, get_db
from app.main import app
from app.services import chat_answers
from app.services.gemini_client import ProviderFailure


def _fresh_db(tmp_path, monkeypatch):
    import app.main as main
    db_file = tmp_path / "chat_test.db"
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


def _register(client: TestClient):
    res = client.post(
        "/api/auth/register",
        json={"display_name": "Chat Founder", "email": "chat@example.com", "password": "Password123!", "confirm_password": "Password123!"},
    )
    assert res.status_code == 201
    client.headers["X-CSRF-Token"] = res.json()["csrf_token"]


def test_general_chat_gemini_mock_and_failure_retry(tmp_path, monkeypatch):
    engine = _fresh_db(tmp_path, monkeypatch)
    try:
        with TestClient(app) as c:
            _register(c)
            conv = c.post("/api/chat/conversations", json={}).json()
            assert conv["context_label"] == "General discussion"
            assert conv["response_mode"] == "gemini"

            # Simulate provider failure (429/503) -> must NOT fall back to demo
            def fail_gen(*args, **kwargs):
                raise ProviderFailure("Provider rate limit exceeded (429).")

            monkeypatch.setattr(chat_answers, "generate_json", fail_gen)
            req_id = str(uuid4())
            failed = c.post(f"/api/chat/conversations/{conv['id']}/messages", json={"content": "How should I evaluate unit economics?", "request_id": req_id})
            assert failed.status_code == 502
            assert "429" in failed.json()["detail"]

            saved = c.get(f"/api/chat/conversations/{conv['id']}").json()
            assert saved["messages"][0]["status"] == "failed"
            assert saved["messages"][0]["request_id"] == req_id

            # Retry with same request_id once provider recovers
            monkeypatch.setattr(chat_answers, "generate_json", lambda instr, payload: {"answer": "## General guidance\nTrack contribution margin per order."})
            retried = c.post(f"/api/chat/conversations/{conv['id']}/messages", json={"content": "How should I evaluate unit economics?", "request_id": req_id})
            assert retried.status_code == 200
            msgs = retried.json()["messages"]
            assert [m["role"] for m in msgs] == ["user", "assistant"]
            assert msgs[0]["status"] == "completed"
            assert "contribution margin" in msgs[1]["content"]

            # Rename & delete conversation
            renamed = c.patch(f"/api/chat/conversations/{conv['id']}", json={"title": "Unit Economics Discussion"})
            assert renamed.status_code == 200 and renamed.json()["title"] == "Unit Economics Discussion"
            assert c.delete(f"/api/chat/conversations/{conv['id']}").status_code == 204
            assert c.get(f"/api/chat/conversations/{conv['id']}").status_code == 404
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def test_report_linked_chat_uses_full_analysis_and_does_not_mutate_original(tmp_path, monkeypatch):
    engine = _fresh_db(tmp_path, monkeypatch)
    try:
        with TestClient(app) as c:
            _register(c)
            biz = {
                "name": "FreshBox",
                "idea": "Subscription seasonal produce boxes for urban households in Pune",
                "industry": "Food",
                "location": "Pune",
                "target_customers": "Urban households",
                "startup_budget": 100000,
                "objectives": "Validate retention",
                "timeline": "6 months",
                "context": "Local farm partners",
                "assumptions": {"price_per_unit": 500, "expected_units_per_month": 300, "downside_units_per_month": 200, "upside_units_per_month": 450, "fixed_monthly_costs": 40000, "variable_cost_per_unit": 250, "marketing_budget_monthly": 10000},
                "market_sizing": {"segment": "Urban families", "geography": "Pune", "population": 20000, "serviceable_percent": 30, "obtainable_percent": 5, "annual_spend_inr": 6000, "methodology": "Local survey"},
            }
            aid = c.post("/api/analyses", json={"mode": "demo", "business": biz}).json()["id"]
            original_before = c.get(f"/api/analyses/{aid}").json()
            c.post(f"/api/analyses/{aid}/scenarios", json={"business": {**biz, "startup_budget": 200000}})
            c.post(f"/api/analyses/{aid}/strategies", json={"label": "Direct B2B", "business": {**biz, "assumptions": {**biz["assumptions"], "sales_channel": "B2B office pantry"}}})
            assert c.get(f"/api/analyses/{aid}/report/pdf").status_code == 200
            rid = c.get("/api/reports").json()[0]["id"]

            # Create conversation attached to report_id
            conv = c.post("/api/chat/conversations", json={"report_id": rid}).json()
            assert conv["analysis_id"] == aid and conv["report_id"] == rid and conv["response_mode"] == "local"

            # Ask multiple grounded questions including hypothetical and follow-up
            for q, expected_sub in [
                ("Why did Stratwise make this recommendation?", "Saved recommendation"),
                ("Which risk has the greatest impact?", "risk assessment"),
                ("Explain the market sizing calculation", "TAM"),
                ("What if I increase my budget to ₹5 lakh?", "500,000.00"),
                ("What should I do first?", "Immediate next steps"),
                ("What about the second option?", "Second saved scenario"),
            ]:
                res = c.post(f"/api/chat/conversations/{conv['id']}/messages", json={"content": q, "request_id": str(uuid4())})
                assert res.status_code == 200, (q, res.text)
                assert expected_sub.lower() in res.json()["messages"][-1]["content"].lower(), (q, res.json()["messages"][-1]["content"])

            # Original analysis remains completely unchanged
            assert c.get(f"/api/analyses/{aid}").json() == original_before
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def test_context_compaction_retains_traceability_on_large_payload():
    big_sources = [{"title": f"Source {i}", "url": f"https://example.com/{i}", "relevant_context": "X" * 15000} for i in range(15)]
    ctx = {
        "kind": "analysis",
        "business": {"name": "BigCo"},
        "result": {"decision": {"decision": "PROCEED"}, "agents": {"market": {"sources": big_sources}, "competitor": {"sources": []}}},
        "scenarios": [],
    }
    compacted = chat_answers.compact_context_payload(ctx, [{"role": "user", "content": f"turn {i}"} for i in range(25)], "Summarise")
    assert len(compacted["conversation"]) <= 10
    assert len(compacted["selected_context"]["result"]["agents"]["market"]["sources"]) <= 10
    assert compacted["selected_context"]["result"]["agents"]["market"]["sources"][0]["url"] == "https://example.com/0"


def test_chat_streaming_regenerate_retry_and_csrf_ownership(tmp_path, monkeypatch):
    engine = _fresh_db(tmp_path, monkeypatch)
    try:
        with TestClient(app) as c:
            _register(c)
            conv = c.post("/api/chat/conversations", json={}).json()
            cid = conv["id"]

            # CSRF enforced on /stream and /regenerate
            csrf = c.headers.pop("X-CSRF-Token")
            assert c.post(f"/api/chat/conversations/{cid}/stream", json={"content": "hi", "request_id": str(uuid4())}).status_code == 403
            assert c.post(f"/api/chat/conversations/{cid}/regenerate").status_code == 403
            c.headers["X-CSRF-Token"] = csrf

            # Successful chunked stream
            monkeypatch.setattr(chat_answers, "stream_text", lambda instr, payload: iter(["Hi ", "there! ", "How can I help?"]))
            req_id = str(uuid4())
            res = c.post(f"/api/chat/conversations/{cid}/stream", json={"content": "Hi, how are you?", "request_id": req_id})
            assert res.status_code == 200
            events = [json.loads(line) for line in res.text.strip().splitlines() if line.strip()]
            assert [e["type"] for e in events if e["type"] == "chunk"] == ["chunk", "chunk", "chunk"]
            assert events[-1]["type"] == "done"
            assert events[-1]["conversation"]["messages"][-1]["content"] == "Hi there! How can I help?"

            # Duplicate request_id replay returns done without duplicating turns
            replay = c.post(f"/api/chat/conversations/{cid}/stream", json={"content": "Hi, how are you?", "request_id": req_id})
            replay_events = [json.loads(line) for line in replay.text.strip().splitlines() if line.strip()]
            assert len(replay_events) == 1 and replay_events[0]["type"] == "done"
            assert len(replay_events[0]["conversation"]["messages"]) == 2

            # Regenerate replaces trailing assistant message without duplicating user prompt
            monkeypatch.setattr(chat_answers, "generate_json", lambda instr, payload: {"answer": "Hello! Tell me about the business you're exploring."})
            regen = c.post(f"/api/chat/conversations/{cid}/regenerate")
            assert regen.status_code == 200
            msgs = regen.json()["messages"]
            assert [m["role"] for m in msgs] == ["user", "assistant"]
            assert "Tell me about the business" in msgs[-1]["content"]

            # Stream failure preserves user input & never falls back to demo answer
            def fail_stream(*args, **kwargs):
                raise ProviderFailure("Gemini is temporarily unavailable (503).")

            monkeypatch.setattr(chat_answers, "stream_text", fail_stream)
            fail_id = str(uuid4())
            fail_res = c.post(f"/api/chat/conversations/{cid}/stream", json={"content": "I want to open a burger shop", "request_id": fail_id})
            fail_events = [json.loads(line) for line in fail_res.text.strip().splitlines() if line.strip()]
            assert fail_events[-1]["type"] == "error"
            assert "503" in fail_events[-1]["detail"]
            assert fail_events[-1]["conversation"]["messages"][-1]["role"] == "user"
            assert fail_events[-1]["conversation"]["messages"][-1]["status"] == "failed"

        # Another user cannot stream or regenerate into cid
        with TestClient(app) as other:
            r2 = other.post(
                "/api/auth/register",
                json={"display_name": "Other User", "email": "otherchat@example.com", "password": "Password123!", "confirm_password": "Password123!"},
            )
            assert r2.status_code == 201
            other.headers["X-CSRF-Token"] = r2.json()["csrf_token"]
            assert other.post(f"/api/chat/conversations/{cid}/stream", json={"content": "hijack", "request_id": str(uuid4())}).status_code == 404
            assert other.post(f"/api/chat/conversations/{cid}/regenerate").status_code == 404
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()
