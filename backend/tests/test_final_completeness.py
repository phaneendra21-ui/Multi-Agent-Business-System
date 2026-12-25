"""Regression tests for ForecastRun persistence, cross-batch dedup, and safe delete routes."""
import base64
from fastapi.testclient import TestClient
from app.main import app
from tests.conftest import login_or_register


def _user(email: str, name: str = "Final Tester") -> TestClient:
    c = TestClient(app)
    login_or_register(c, email=email, password="StrongPass123!", display_name=name)
    return c


def test_forecast_persistence_and_business_delete_guard():
    c = _user("fc_persist@stratwise.local", "FC Owner")
    other = _user("fc_other@stratwise.local", "FC Other")
    bid = c.post("/api/businesses", json={"name": "Forecast Persisted Biz", "idea": "Monthly tracked specialty coffee shop."}).json()["id"]

    for m in range(1, 9):
        c.post("/api/growth/revenue/actuals", json={"business_id": bid, "period_date": f"2026-{m:02d}-01", "gross_revenue": 100000 + m * 8000, "data_class": "actual"})

    res = c.post("/api/market/forecasts/run", json={"business_id": bid, "source_type": "revenue", "horizon": 3})
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "completed" and "saved_run_id" in body
    run_id = body["saved_run_id"]

    runs = c.get(f"/api/market/businesses/{bid}/forecasts").json()
    assert len(runs) == 1 and runs[0]["id"] == run_id and runs[0]["engine_version"] == "1.0.0-stats"

    # Cross-user blocked
    assert other.get(f"/api/market/businesses/{bid}/forecasts").status_code == 404
    assert other.delete(f"/api/market/forecasts/{run_id}").status_code == 404

    # Deleting business reports forecast runs in 409 conflict
    del_b = c.delete(f"/api/businesses/{bid}")
    assert del_b.status_code == 409 and "forecast runs" in del_b.json()["detail"]

    # Owner deletes saved forecast run
    assert c.delete(f"/api/market/forecasts/{run_id}").status_code == 204
    assert c.get(f"/api/market/businesses/{bid}/forecasts").json() == []


def test_data_studio_cross_batch_duplicate_detection():
    c = _user("xbatch@stratwise.local", "Batch Owner")
    bid = c.post("/api/businesses", json={"name": "Batch Guard Shop", "idea": "Testing cross-batch duplicate detection."}).json()["id"]

    csv1 = "\n".join([
        "Brand,Product,Channel,Currency,Price,Date",
        "Burger King,Crispy Veg,in_store,INR,70,2026-10-01",
        "Burger King,Crispy Veg,zomato,INR,89,2026-10-01",
    ])
    b64_1 = base64.b64encode(csv1.encode()).decode()
    assert c.post("/api/data-studio/commit", json={"business_id": bid, "target_category": "prices", "filename": "b1.csv", "content_base64": b64_1, "confirm": True}).status_code == 201

    # Exact replay -> 2 existing duplicates skipped, valid_count == 0
    prev_dup = c.post("/api/data-studio/preview", json={"business_id": bid, "target_category": "prices", "filename": "b2.csv", "content_base64": b64_1}).json()
    assert prev_dup["existing_duplicate_count"] == 2 and prev_dup["valid_count"] == 0
    assert c.post("/api/data-studio/commit", json={"business_id": bid, "target_category": "prices", "filename": "b2.csv", "content_base64": b64_1, "confirm": True}).status_code == 422

    # Same product on a DIFFERENT date -> legitimate new observation imported cleanly
    csv2 = "\n".join([
        "Brand,Product,Channel,Currency,Price,Date",
        "Burger King,Crispy Veg,in_store,INR,70,2026-10-01",  # existing dup
        "Burger King,Crispy Veg,in_store,INR,75,2026-10-08",  # new date -> keep!
    ])
    b64_2 = base64.b64encode(csv2.encode()).decode()
    prev_mix = c.post("/api/data-studio/preview", json={"business_id": bid, "target_category": "prices", "filename": "b3.csv", "content_base64": b64_2}).json()
    assert prev_mix["existing_duplicate_count"] == 1 and prev_mix["valid_count"] == 1
    assert c.post("/api/data-studio/commit", json={"business_id": bid, "target_category": "prices", "filename": "b3.csv", "content_base64": b64_2, "confirm": True}).json()["imported_count"] == 1


def test_owner_scoped_delete_routes_across_modules():
    c = _user("delmod@stratwise.local", "Delete Owner")
    other = _user("delother@stratwise.local", "Delete Other")
    bid = c.post("/api/businesses", json={"name": "Delete CRUD Biz", "idea": "Verifying owner-scoped delete routes."}).json()["id"]

    pid = c.post("/api/market/products", json={"business_id": bid, "name": "Item 1"}).json()["id"]
    prid = c.post("/api/market/prices", json={"business_id": bid, "product_name": "Item 1", "channel": "in_store", "price_value": 100, "observed_date": "2026-10-01"}).json()["id"]
    oid = c.post("/api/market/opportunities", json={"business_id": bid, "title": "Opp 1"}).json()["id"]
    iid = c.post("/api/growth/insights", json={"business_id": bid, "title": "Ins 1", "summary": "Summary 1"}).json()["id"]
    kid = c.post("/api/growth/performance/kpis", json={"business_id": bid, "name": "Orders", "unit": "count"}).json()["id"]
    eid = c.post("/api/growth/performance/entries", json={"kpi_id": kid, "period_date": "2026-10-01", "value": 50}).json()["id"]
    rid = c.post("/api/growth/revenue/actuals", json={"business_id": bid, "period_date": "2026-10-01", "gross_revenue": 12000}).json()["id"]
    plid = c.post("/api/ops/pipeline", json={"business_id": bid, "name": "Deal 1"}).json()["id"]
    c.patch(f"/api/ops/pipeline/{plid}", json={"stage": "contacted"})

    # Cross-user delete MUST be 404
    for path in (
        f"/api/market/products/{pid}",
        f"/api/market/prices/{prid}",
        f"/api/market/opportunities/{oid}",
        f"/api/growth/insights/{iid}",
        f"/api/growth/performance/entries/{eid}",
        f"/api/growth/revenue/actuals/{rid}",
        f"/api/ops/pipeline/{plid}",
    ):
        assert other.delete(path).status_code == 404, f"Expected 404 on cross-user DELETE {path}"
        assert c.delete(path).status_code == 204, f"Expected 204 on owner DELETE {path}"


def test_infer_column_types_numeric_vs_excel_serial_date():
    from app.services.data_import_service import infer_column_types
    headers = ["Brand", "Price", "Date", "Observed Date", "Revenue"]
    rows = [
        ["Burger King", "149", "2026-10-12", "45231", "45231"],
        ["McDonald's", "199.5", "2026-10-13", "45232", "52000"],
    ]
    inferred = infer_column_types(headers, rows)
    assert inferred == {
        "Brand": "text",
        "Price": "number",
        "Date": "date",
        "Observed Date": "date",
        "Revenue": "number",
    }
