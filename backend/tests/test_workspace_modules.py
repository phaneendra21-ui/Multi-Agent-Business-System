"""Comprehensive backend tests for Prompts 03-10 (Portfolio, Market Engine, Data Studio,
Forecasting, Growth Modules, Operations Modules, Security, and Cross-User Isolation)."""
import base64
import io
import zipfile
from fastapi.testclient import TestClient
from app.main import app
from tests.conftest import login_or_register


def _make_user_client(email: str, name: str):
    c = TestClient(app)
    login_or_register(c, email=email, password="StrongPass123!", display_name=name)
    return c


def _build_minimal_xlsx(rows: list[list[str]], sheet_name: str = "Prices") -> bytes:
    """Create a real valid OOXML .xlsx workbook in memory using stdlib zipfile."""
    buf = io.BytesIO()
    def col_letter(i: int) -> str:
        return chr(ord("A") + i)
    sheet_rows_xml = []
    for r_i, row in enumerate(rows, start=1):
        cells = []
        for c_i, val in enumerate(row):
            esc = str(val).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            cells.append(f'<c r="{col_letter(c_i)}{r_i}" t="inlineStr"><is><t>{esc}</t></is></c>')
        sheet_rows_xml.append(f'<row r="{r_i}">{"".join(cells)}</row>')
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
        zf.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        zf.writestr("xl/workbook.xml", f'<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="{sheet_name}" sheetId="1" r:id="rId1"/></sheets></workbook>')
        zf.writestr("xl/_rels/workbook.xml.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
        zf.writestr("xl/worksheets/sheet1.xml", f'<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>{"".join(sheet_rows_xml)}</sheetData></worksheet>')
    return buf.getvalue()


def test_business_portfolio_lifecycle_and_idor():
    owner = _make_user_client("p3_owner@stratwise.local", "Owner A")
    other = _make_user_client("p3_other@stratwise.local", "Owner B")

    res = owner.post("/api/businesses", json={
        "name": "Burger Craft RT Nagar",
        "idea": "Local smash burger shop in RT Nagar Bengaluru with dine-in and pickup.",
        "industry": "Food & Beverage",
        "location": "RT Nagar, Bengaluru",
        "startup_budget": 600000,
    })
    assert res.status_code == 201, res.text
    bid = res.json()["id"]

    # Patch metadata
    p = owner.patch(f"/api/businesses/{bid}/metadata", json={"stage": "pilot", "business_model": "D2C + Local QSR", "notes": "Pilot outlet shortlist"})
    assert p.status_code == 200 and p.json()["stage"] == "pilot"

    # Portfolio search & filter
    port = owner.get("/api/businesses/portfolio", params={"q": "Burger Craft", "stage": "pilot"}).json()
    assert any(x["id"] == bid for x in port["items"])

    # Detail aggregation
    det = owner.get(f"/api/businesses/{bid}/detail")
    assert det.status_code == 200 and det.json()["business"]["id"] == bid

    # Archive & restore
    assert owner.post(f"/api/businesses/{bid}/archive").json()["archived_at"] is not None
    assert owner.get("/api/businesses/portfolio", params={"archived": "active", "q": "Burger Craft"}).json()["total"] == 0
    assert owner.get("/api/businesses/portfolio", params={"archived": "archived", "q": "Burger Craft"}).json()["total"] == 1
    assert owner.post(f"/api/businesses/{bid}/restore").json()["archived_at"] is None

    # Cross-user IDOR denied
    assert other.get(f"/api/businesses/{bid}/detail").status_code == 404
    assert other.patch(f"/api/businesses/{bid}/metadata", json={"stage": "scaling"}).status_code == 404
    assert other.post(f"/api/businesses/{bid}/archive").status_code == 404


def test_market_engine_demo_pilot_and_data_studio_csv_xlsx_rollback():
    c = _make_user_client("p4_user@stratwise.local", "Market Founder")
    other = _make_user_client("p4_other@stratwise.local", "Other Founder")
    bid = c.post("/api/businesses", json={
        "name": "RT Nagar Burger Lab",
        "idea": "Independent burger restaurant serving RT Nagar Bengaluru neighborhood.",
        "industry": "Restaurant / QSR",
        "location": "RT Nagar, Bengaluru",
    }).json()["id"]

    # Explicit demo pilot loader separates Zomato/Swiggy channels from burger restaurants
    load = c.post(f"/api/market/businesses/{bid}/load-demo-pilot")
    assert load.status_code == 201 and load.json()["added_entities"] == 6
    ov = c.get(f"/api/market/businesses/{bid}/overview").json()
    types = {e["name"]: e["entity_type"] for e in ov["entities"]}
    assert types["Zomato"] == "channel" and types["Swiggy"] == "channel"
    assert types["KFC"] == "substitute"
    assert ov["summary"]["has_demo_data"] is True

    # Opportunity -> Action Center task
    opp_id = ov["opportunities"][0]["id"]
    t_res = c.post(f"/api/market/opportunities/{opp_id}/create-task")
    assert t_res.status_code == 201 and t_res.json()["already_existed"] is False
    t_res2 = c.post(f"/api/market/opportunities/{opp_id}/create-task")
    assert t_res2.json()["already_existed"] is True

    # Data Studio CSV preview, validation errors, duplicate detection, commit, rollback
    csv_text = "\n".join([
        "Brand,Product,Channel,Currency,Price,Date,Source URL",
        "McDonald's,McSpicy Paneer,in_store,INR,199,2026-10-05,https://example.com/menu",
        "McDonald's,McSpicy Paneer,zomato,INR,239,2026-10-05,https://example.com/zomato",
        "McDonald's,McSpicy Paneer,in_store,INR,199,2026-10-05,https://example.com/dup",
        "BadBrand,Broken,in_store,INR,-10,bad-date,javascript:alert(1)",
        "=CMD|' /C calc'!A0,Formula Item,in_store,INR,150,2026-10-06,",
    ])
    b64_csv = base64.b64encode(csv_text.encode("utf-8")).decode("ascii")
    prev = c.post("/api/data-studio/preview", json={
        "business_id": bid,
        "target_category": "prices",
        "filename": "../../evil_prices.csv",
        "content_base64": b64_csv,
    })
    assert prev.status_code == 200, prev.text
    pdata = prev.json()
    assert pdata["filename"] == "evil_prices.csv"  # path traversal stripped
    assert pdata["valid_count"] == 3
    assert pdata["duplicate_count"] == 1
    assert pdata["error_count"] >= 1

    # Commit requires explicit confirm=True
    assert c.post("/api/data-studio/commit", json={
        "business_id": bid, "target_category": "prices", "filename": "prices.csv", "content_base64": b64_csv, "confirm": False,
    }).status_code == 422

    commit = c.post("/api/data-studio/commit", json={
        "business_id": bid, "target_category": "prices", "filename": "prices.csv", "content_base64": b64_csv, "confirm": True,
    })
    assert commit.status_code == 201 and commit.json()["imported_count"] == 3
    batch_id = commit.json()["batch_id"]

    # Formula injection neutralized on CSV export
    exp = c.get("/api/data-studio/export/prices-csv", params={"business_id": bid})
    assert exp.status_code == 200 and "'=CMD|" in exp.text

    # Cross-user download & rollback blocked
    assert other.get(f"/api/data-studio/batches/{batch_id}/download").status_code == 404
    assert other.post(f"/api/data-studio/batches/{batch_id}/rollback").status_code == 404

    # Real XLSX workbook import
    xlsx_bytes = _build_minimal_xlsx([
        ["Entity", "Date", "Interest", "Geography"],
        ["Burger King", "2026-01-01", "55", "Bengaluru"],
        ["Burger King", "2026-02-01", "62", "Bengaluru"],
        ["Burger King", "2026-03-01", "68", "Bengaluru"],
    ], sheet_name="Trends")
    x_prev = c.post("/api/data-studio/preview", json={
        "business_id": bid,
        "target_category": "search_interest",
        "filename": "trends.xlsx",
        "content_base64": base64.b64encode(xlsx_bytes).decode("ascii"),
    })
    assert x_prev.status_code == 200 and x_prev.json()["sheets"] == ["Trends"] and x_prev.json()["valid_count"] == 3

    # Unsupported extension & bad magic bytes rejected
    assert c.post("/api/data-studio/preview", json={
        "business_id": bid, "target_category": "prices", "filename": "malware.exe", "content_base64": b64_csv,
    }).status_code == 422
    assert c.post("/api/data-studio/preview", json={
        "business_id": bid, "target_category": "prices", "filename": "fake.xlsx", "content_base64": b64_csv,
    }).status_code == 422

    # Rollback removes imported rows cleanly
    rb = c.post(f"/api/data-studio/batches/{batch_id}/rollback")
    assert rb.status_code == 200 and rb.json()["deleted_count"] == 3


def test_forecasting_guardrails_and_chronological_validation():
    c = _make_user_client("p7_user@stratwise.local", "Forecast Founder")
    bid = c.post("/api/businesses", json={
        "name": "Forecast Cafe",
        "idea": "Specialty coffee cafe tracking monthly sales for forecasting.",
        "industry": "Food & Beverage",
    }).json()["id"]

    # Sparse data (< 6 points) MUST return insufficient_data
    for dt, val in [("2026-01-01", 100000), ("2026-02-01", 110000), ("2026-03-01", 120000)]:
        assert c.post("/api/growth/revenue/actuals", json={
            "business_id": bid, "period_date": dt, "gross_revenue": val, "data_class": "actual",
        }).status_code == 201
    sparse = c.post("/api/market/forecasts/run", json={"business_id": bid, "source_type": "revenue", "horizon": 3}).json()
    assert sparse["status"] == "insufficient_data" and sparse["forecast"] == []

    # Add enough monthly points (total 10) for chronological validation
    for dt, val in [
        ("2026-04-01", 128000), ("2026-05-01", 136000), ("2026-06-01", 145000),
        ("2026-07-01", 155000), ("2026-08-01", 162000), ("2026-09-01", 171000), ("2026-10-01", 180000),
    ]:
        c.post("/api/growth/revenue/actuals", json={"business_id": bid, "period_date": dt, "gross_revenue": val, "data_class": "actual"})
    fc = c.post("/api/market/forecasts/run", json={"business_id": bid, "source_type": "revenue", "horizon": 3}).json()
    assert fc["status"] == "completed"
    assert len(fc["forecast"]) == 3
    assert len(fc["baseline_comparison"]) >= 4
    assert fc["training_period"] < fc["validation_period"]  # strict chronological split
    assert all(pt["lower_90"] <= pt["value"] <= pt["upper_90"] for pt in fc["forecast"])


def test_growth_and_operations_modules_and_security():
    c = _make_user_client("p89_user@stratwise.local", "Ops Founder")
    other = _make_user_client("p89_other@stratwise.local", "Intruder")
    bid = c.post("/api/businesses", json={
        "name": "TerraForm Pack Pilot",
        "idea": "Sustainable molded-fiber packaging supplier for Bengaluru foodservice.",
        "industry": "Packaging",
        "location": "Bengaluru",
        "startup_budget": 1000000,
    }).json()["id"]

    # Network relationship
    rel = c.post("/api/growth/network", json={
        "business_id": bid, "entity_name": "FiberMill Karnataka", "relationship_type": "supplier",
        "location": "Mysuru", "tags": ["raw-material"], "source_url": "https://example.com/mill",
    })
    assert rel.status_code == 201
    assert other.delete(f"/api/growth/network/{rel.json()['id']}").status_code == 404

    # Insights dedup & task conversion
    ins = c.post("/api/growth/insights", json={
        "business_id": bid, "title": "MOQ risk with regional mill", "summary": "High initial batch size ties up working capital.",
        "data_class": "user_supplied", "suggested_action": "Request smaller trial batch quote",
    })
    assert ins.status_code == 201 and ins.json()["duplicate"] is False
    ins2 = c.post("/api/growth/insights", json={
        "business_id": bid, "title": "MOQ risk with regional mill", "summary": "Dup", "data_class": "user_supplied",
    })
    assert ins2.json()["duplicate"] is True
    assert c.post(f"/api/growth/insights/{ins.json()['id']}/create-task").status_code == 201

    # Performance KPI & entry
    kpi = c.post("/api/growth/performance/kpis", json={"business_id": bid, "name": "Pilot Kitchens Signed", "unit": "accounts", "target_value": 10}).json()
    c.post("/api/growth/performance/entries", json={"kpi_id": kpi["id"], "period_date": "2026-09-01", "value": 3, "data_class": "actual"})
    c.post("/api/growth/performance/entries", json={"kpi_id": kpi["id"], "period_date": "2026-10-01", "value": 6, "data_class": "actual"})
    perf = c.get("/api/growth/performance", params={"business_id": bid}).json()["kpis"][0]
    assert perf["latest_value"] == 6 and perf["period_delta"] == 3 and perf["pct_of_target"] == 60.0

    # Pipeline stage history
    pipe = c.post("/api/ops/pipeline", json={"business_id": bid, "opportunity_type": "customer", "name": "GreenBite QSR", "estimated_value": 180000}).json()
    assert c.patch(f"/api/ops/pipeline/{pipe['id']}", json={"stage": "negotiating", "stage_note": "Sent sample quote"}).status_code == 200
    plist = c.get("/api/ops/pipeline", params={"business_id": bid}).json()
    assert plist[0]["stage"] == "negotiating" and len(plist[0]["history"]) == 2

    # Assets safe upload + malicious filename/ext rejected
    assert c.post("/api/ops/assets", json={
        "business_id": bid, "title": "Bad script", "filename": "shell.sh",
        "content_base64": base64.b64encode(b"echo hi").decode(),
    }).status_code == 422
    pdf_b64 = base64.b64encode(b"%PDF-1.4\n%test").decode()
    ast = c.post("/api/ops/assets", json={"business_id": bid, "title": "Sample Quote", "filename": "../quote.pdf", "content_base64": pdf_b64})
    assert ast.status_code == 201
    aid = ast.json()["id"]
    assert other.get(f"/api/ops/assets/{aid}/download").status_code == 404
    dl = c.get(f"/api/ops/assets/{aid}/download")
    assert dl.status_code == 200 and dl.content.startswith(b"%PDF")

    # Security overview never leaks secrets & lists active session
    sec = c.get("/api/ops/security/overview").json()
    assert len(sec["active_sessions"]) >= 1
    assert any(s["is_current"] for s in sec["active_sessions"])
    cur_sid = next(s["id"] for s in sec["active_sessions"] if s["is_current"])
    assert c.post(f"/api/ops/security/sessions/{cur_sid}/revoke").status_code == 409

    # Overview aggregator works cleanly
    ov = c.get("/api/workspace/overview").json()
    assert ov["counts"]["businesses"] >= 1
    assert ov["counts"]["tasks_total"] >= 1
    assert ov["counts"]["assets"] >= 1


def test_new_routers_enforce_auth_and_csrf():
    anon = TestClient(app)
    for path in (
        "/api/businesses/portfolio",
        "/api/market/businesses/1/overview",
        "/api/data-studio/batches",
        "/api/growth/network",
        "/api/growth/insights",
        "/api/growth/performance",
        "/api/growth/revenue",
        "/api/ops/pipeline",
        "/api/ops/assets",
        "/api/ops/security/overview",
        "/api/ops/tasks",
        "/api/workspace/overview",
    ):
        assert anon.get(path).status_code == 401, f"Expected 401 for anon GET {path}"

    # Authenticated client missing X-CSRF-Token must receive 403 on mutations
    no_csrf = _make_user_client("csrf_check@stratwise.local", "CSRF User")
    no_csrf.headers.pop("X-CSRF-Token", None)
    for path, body in (
        ("/api/businesses/1/archive", {}),
        ("/api/market/entities", {"business_id": 1, "name": "Test Entity"}),
        ("/api/data-studio/batches/1/rollback", {}),
        ("/api/growth/network", {"business_id": 1, "entity_name": "Test", "relationship_type": "partner"}),
        ("/api/ops/pipeline", {"name": "Test Deal"}),
        ("/api/ops/tasks", {"title": "Test Task"}),
    ):
        assert no_csrf.post(path, json=body).status_code == 403, f"Expected 403 for missing CSRF POST {path}"

