"""Targeted regression & security tests for audit-confirmed fixes."""
import base64
import io
import math
import zipfile
from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app.models import AuditEvent
from app.services.data_import_service import decode_and_check_file, parse_tabular_file
from app.services.forecast_service import _mae, _rmse, run_time_series_forecast
from tests.conftest import login_or_register


def _user_client(email: str, name: str = "Audit Tester") -> TestClient:
    c = TestClient(app)
    login_or_register(c, email=email, password="StrongPass123!", display_name=name)
    return c


def _build_xlsx(sheet_xml: str, extra_files: dict[str, bytes] | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>',
        )
        zf.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        )
        zf.writestr(
            "xl/workbook.xml",
            '<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="S1" sheetId="1" r:id="rId1"/></sheets></workbook>',
        )
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
        )
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)
        for name, data in (extra_files or {}).items():
            zf.writestr(name, data)
    return buf.getvalue()


def test_safe_business_deletion_blocks_linked_and_allows_empty():
    c = _user_client("safedel@stratwise.local")

    # 1. Empty business CAN be hard-deleted -> 204
    empty_id = c.post("/api/businesses", json={
        "name": "Temp Empty Venture",
        "idea": "Temporary business with zero linked workspace records.",
    }).json()["id"]
    assert c.delete(f"/api/businesses/{empty_id}").status_code == 204
    assert c.get(f"/api/businesses/{empty_id}").status_code == 404

    # 2. Business with linked records across new modules MUST return 409 (no 500, no data loss)
    bid = c.post("/api/businesses", json={
        "name": "Protected Venture",
        "idea": "Business carrying market entities, revenue actuals, tasks and pipeline items.",
    }).json()["id"]
    assert c.post("/api/market/entities", json={"business_id": bid, "name": "Peer A", "entity_type": "direct"}).status_code == 201
    assert c.post("/api/growth/revenue/actuals", json={"business_id": bid, "period_date": "2026-10-01", "gross_revenue": 50000, "data_class": "actual"}).status_code == 201
    assert c.post("/api/ops/tasks", json={"business_id": bid, "title": "Keep this task"}).status_code == 201

    resp = c.delete(f"/api/businesses/{bid}")
    assert resp.status_code == 409, resp.text
    detail = resp.json()["detail"]
    assert "market entities" in detail and "revenue records" in detail and "tasks" in detail
    assert "Archive" in detail

    # Confirm business and linked records remain completely intact
    assert c.get(f"/api/businesses/{bid}").status_code == 200
    assert c.get(f"/api/market/businesses/{bid}/overview").json()["summary"]["entity_count"] == 1
    assert len(c.get("/api/ops/tasks", params={"business_id": bid}).json()["tasks"]) == 1

    # Archive & restore still work cleanly
    assert c.post(f"/api/businesses/{bid}/archive").json()["archived_at"] is not None
    assert c.post(f"/api/businesses/{bid}/restore").json()["archived_at"] is None


def test_auth_and_asset_audit_events_never_leak_secrets():
    email = "auditlog@stratwise.local"
    pw = "MySecretPass999!"
    new_pw = "NewSecretPass888!"

    c = TestClient(app)
    reg = c.post("/api/auth/register", json={"display_name": "Audit User", "email": email, "password": pw, "confirm_password": pw})
    assert reg.status_code == 201
    csrf = reg.json()["csrf_token"]
    c.headers["X-CSRF-Token"] = csrf

    # Create asset -> audit event must populate real integer resource_id
    ast = c.post("/api/ops/assets", json={"title": "Audit Doc Note", "content_text": "Notes"})
    assert ast.status_code == 201
    aid = ast.json()["id"]

    # Password change
    pc = c.post("/api/account/password", json={"current_password": pw, "new_password": new_pw, "confirm_password": new_pw})
    assert pc.status_code == 200

    # Logout
    lo = c.post("/api/auth/logout")
    assert lo.status_code == 200

    # Failed login
    bad = c.post("/api/auth/login", json={"email": email, "password": "WrongPassword!"})
    assert bad.status_code == 401

    # Successful login
    ok = c.post("/api/auth/login", json={"email": email, "password": new_pw})
    assert ok.status_code == 200
    c.headers["X-CSRF-Token"] = ok.json()["csrf_token"]

    sec = c.get("/api/ops/security/overview").json()
    event_types = {e["event_type"] for e in sec["audit_events"]}
    for expected in ("auth.register", "asset.created", "account.password_changed", "auth.logout", "auth.login.failed", "auth.login.succeeded"):
        assert expected in event_types, f"Missing audit event {expected} in {event_types}"

    # Verify asset.created carries real resource_id and NO secrets appear anywhere
    db = SessionLocal()
    try:
        rows = db.query(AuditEvent).filter_by(actor_email=email).all()
        asset_ev = next(r for r in rows if r.event_type == "asset.created")
        assert asset_ev.resource_id == str(aid)
        blob = " ".join(f"{r.summary} {r.metadata_json}" for r in rows)
        assert pw not in blob and new_pw not in blob and "WrongPassword!" not in blob and csrf not in blob
    finally:
        db.close()

    # Cross-user audit isolation
    other = _user_client("audit_other@stratwise.local", "Other User")
    other_events = other.get("/api/ops/security/overview").json()["audit_events"]
    assert all(e["event_type"] != "asset.created" for e in other_events)


def test_business_portfolio_sorting():
    c = _user_client("sortuser@stratwise.local")
    for nm in ("Zebra Studio", "Alpha Kitchen", "Mango Labs"):
        assert c.post("/api/businesses", json={"name": nm, "idea": f"Venture description for {nm} test."}).status_code == 201

    asc = [x["name"] for x in c.get("/api/businesses/portfolio", params={"sort": "name_asc"}).json()["items"]]
    desc = [x["name"] for x in c.get("/api/businesses/portfolio", params={"sort": "name_desc"}).json()["items"]]
    oldest = [x["name"] for x in c.get("/api/businesses/portfolio", params={"sort": "oldest"}).json()["items"]]
    newest = [x["name"] for x in c.get("/api/businesses/portfolio", params={"sort": "newest"}).json()["items"]]
    assert asc == ["Alpha Kitchen", "Mango Labs", "Zebra Studio"]
    assert desc == ["Zebra Studio", "Mango Labs", "Alpha Kitchen"]
    assert oldest == ["Zebra Studio", "Alpha Kitchen", "Mango Labs"]
    assert newest == ["Mango Labs", "Alpha Kitchen", "Zebra Studio"]


def test_forecasting_outliers_gaps_seasonal_and_hand_checked_metrics():
    # Exact hand-checked MAE & RMSE
    assert _mae([10, 20, 30], [12, 18, 33]) == round((2 + 2 + 3) / 3, 4)
    assert _rmse([10, 20], [13, 24]) == round(math.sqrt((9 + 16) / 2), 4)

    # Sparse data returns descriptive_summary + engine_version
    sparse = run_time_series_forecast(
        [{"date": "2026-01-01", "value": 100}, {"date": "2026-02-01", "value": 200}, {"date": "2026-03-01", "value": 300}],
        metric_label="Orders",
        unit="orders",
    )
    assert sparse["status"] == "insufficient_data"
    assert sparse["engine_version"] == "1.0.0-stats"
    assert sparse["descriptive_summary"]["mean"] == 200.0
    assert sparse["descriptive_summary"]["min"] == 100.0 and sparse["descriptive_summary"]["max"] == 300.0

    # Outliers & missing gaps flagged without fabricating points
    noisy = [
        {"date": "2026-01-01", "value": 100},
        {"date": "2026-02-01", "value": 102},
        {"date": "2026-03-01", "value": 98},
        {"date": "2026-06-01", "value": 500},  # 3-month gap + outlier
        {"date": "2026-07-01", "value": 101},
        {"date": "2026-08-01", "value": 99},
        {"date": "2026-09-01", "value": 100},
    ]
    res_noisy = run_time_series_forecast(noisy, "Metric", "units", horizon=2)
    assert res_noisy["status"] == "completed"
    assert res_noisy["missing_gaps"] >= 1
    assert any(o["value"] == 500 for o in res_noisy["outliers"])

    # 16 monthly points enable seasonal_naive (train_vals length == 12 >= seasonal period 12)
    seasonal = [
        {"date": f"2025-{m:02d}-01", "value": 100 + (m % 4) * 20} for m in range(1, 13)
    ] + [
        {"date": f"2026-{m:02d}-01", "value": 100 + (m % 4) * 20} for m in range(1, 5)
    ]
    res_s = run_time_series_forecast(seasonal, "Seasonal", "units", horizon=3)
    model_keys = {m["model_key"] for m in res_s["baseline_comparison"]}
    assert "seasonal_naive" in model_keys
    assert res_s["engine_version"] == "1.0.0-stats" and res_s["generated_at"]


def test_insights_sync_deduplication_and_revenue_edge_cases():
    c = _user_client("insrev@stratwise.local")
    bid = c.post("/api/businesses", json={"name": "Edge Venture", "idea": "Testing insights sync dedup and revenue edge cases."}).json()["id"]

    # Create opportunity + sync twice -> second sync must add 0
    assert c.post("/api/market/opportunities", json={"business_id": bid, "title": "Campus Combo", "segment": "Students", "rationale": "Gap"}).status_code == 201
    s1 = c.post(f"/api/growth/insights/sync/{bid}").json()
    s2 = c.post(f"/api/growth/insights/sync/{bid}").json()
    assert s1["added_insights"] >= 1
    assert s2["added_insights"] == 0

    # Revenue edge cases: zero revenue, missing costs, separate data classes, stream unit contribution
    st = c.post("/api/growth/revenue/streams", json={"business_id": bid, "name": "Direct", "unit_price": 250, "variable_cost_per_unit": 100}).json()
    assert c.post("/api/growth/revenue/actuals", json={"business_id": bid, "stream_id": st["id"], "period_date": "2026-09-01", "gross_revenue": 0, "data_class": "actual"}).status_code == 201
    assert c.post("/api/growth/revenue/actuals", json={"business_id": bid, "period_date": "2026-10-01", "gross_revenue": 80000, "variable_costs": 30000, "fixed_costs": 20000, "data_class": "imported"}).status_code == 201
    assert c.post("/api/growth/revenue/actuals", json={"business_id": bid, "period_date": "2026-11-01", "gross_revenue": 999999, "data_class": "estimated"}).status_code == 201

    rev = c.get("/api/growth/revenue", params={"business_id": bid}).json()
    assert rev["summary"]["actual_gross_revenue"] == 0.0
    assert rev["summary"]["imported_gross_revenue"] == 80000.0
    assert rev["streams"][0]["unit_contribution"] == 150.0
    a_zero = next(r for r in rev["actuals"] if r["period_date"] == "2026-09-01")
    assert a_zero["contribution_margin"] is None and a_zero["operating_result"] is None
    a_imp = next(r for r in rev["actuals"] if r["period_date"] == "2026-10-01")
    assert a_imp["contribution_margin"] == 50000.0 and a_imp["operating_result"] == 30000.0


def test_xlsx_xml_safety_and_jpeg_magic_bytes():
    # 1. DTD / ENTITY XXE payload rejected
    xxe = _build_xlsx('<?xml version="1.0"?><!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData/></worksheet>')
    try:
        parse_tabular_file(xxe, "xlsx")
        raise AssertionError("XXE workbook must be rejected")
    except ValueError as exc:
        assert "Unsafe XML" in str(exc)

    # 2. Formula cell (<f>) ignored; only cached plain text <v> read
    formula_wb = _build_xlsx(
        '<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Value</t></is></c></row>'
        '<row r="2"><c r="A2"><f>CMD|calc</f><v>42</v></c></row></sheetData></worksheet>'
    )
    _, _, headers, rows = parse_tabular_file(formula_wb, "xlsx")
    assert headers == ["Value"] and rows == [["42"]]

    # 3. Corrupted ZIP rejected
    try:
        decode_and_check_file("bad.xlsx", base64.b64encode(b"PK\x03\x04corrupt").decode())
        parse_tabular_file(b"PK\x03\x04corrupt", "xlsx")
        raise AssertionError("Malformed xlsx must be rejected")
    except ValueError:
        pass

    # 4. JPEG magic-byte validation on Assets upload
    c = _user_client("jpegcheck@stratwise.local")
    fake_jpg = c.post("/api/ops/assets", json={"title": "Fake JPG", "filename": "fake.jpg", "content_base64": base64.b64encode(b"not-a-jpeg").decode()})
    assert fake_jpg.status_code == 422 and "JPEG" in fake_jpg.json()["detail"]

    real_jpg = c.post("/api/ops/assets", json={"title": "Real JPG", "filename": "photo.jpeg", "content_base64": base64.b64encode(b"\xff\xd8\xff\xe0\x00\x10JFIF").decode()})
    assert real_jpg.status_code == 201 and real_jpg.json()["has_file"] is True
