import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.auth import reset_rate_limiter
from app.database import Base, get_db
from app.main import app
from app.services.financial_analysis import calculate_financials


def test_hand_checked_capital_breakdown_and_runway_exhaustion():
    # Prelaunch = 100k + 150k + 50k = 300k; Reserves = 100k; Total required = 400k
    # Starting cash = 500k -> Launch cash = 200k; gap = -100k (surplus)
    # Expected: 100 units * 500 = 50,000 rev; var = 200 -> GP = 30,000; fixed 60k + mkt 20k = 80k -> Net = -50,000/mo
    # Runway = 200,000 / 50,000 = 4.0 months -> funding required by month 5
    b = {
        "startup_budget": 500000,
        "assumptions": {
            "price_per_unit": 500,
            "expected_units_per_month": 100,
            "downside_units_per_month": 50,
            "upside_units_per_month": 200,
            "fixed_monthly_costs": 60000,
            "variable_cost_per_unit": 200,
            "marketing_budget_monthly": 20000,
            "setup_capex": 100000,
            "equipment_inventory": 150000,
            "deposits_prelaunch": 50000,
            "working_capital_reserve": 100000,
        },
    }
    res = calculate_financials(b)
    assert res["status"] == "complete"
    cap = res["capital_requirement"]
    assert cap["prelaunch_outflow_inr"] == 300000
    assert cap["total_required_inr"] == 400000
    assert cap["launch_cash_inr"] == 200000
    assert cap["capital_gap_inr"] == -100000

    exp_rw = res["runway"]["expected"]
    assert exp_rw["status"] == "burning_cash"
    assert exp_rw["monthly_net_burn_inr"] == 50000
    assert exp_rw["runway_months"] == 4.0
    assert exp_rw["funding_required_month"] == 5
    assert exp_rw["schedule_12_months"][3]["closing_cash"] == 0.0
    assert exp_rw["schedule_12_months"][4]["closing_cash"] == -50000.0

    # Upside: 200*(500-200) - 80,000 = -20,000/mo -> 10.0 mo runway
    up_rw = res["runway"]["cases"][2]
    assert up_rw["runway_months"] == 10.0 and up_rw["funding_required_month"] == 11


def test_runway_edge_cases_positive_zero_depleted_and_incomplete():
    base = {
        "price_per_unit": 100,
        "expected_units_per_month": 50,
        "downside_units_per_month": 20,
        "upside_units_per_month": 100,
        "fixed_monthly_costs": 3000,
        "variable_cost_per_unit": 40,
        "marketing_budget_monthly": 0,
    }
    # Zero net burn: 50 * (100 - 40) - 3000 = 0
    zero_burn = calculate_financials({"startup_budget": 10000, "assumptions": base})
    assert zero_burn["runway"]["expected"]["status"] == "break_even"
    assert zero_burn["runway"]["expected"]["runway_months"] is None

    # Positive cash flow: 100 * 60 - 3000 = +3000/mo
    pos = calculate_financials({"startup_budget": 10000, "assumptions": {**base, "expected_units_per_month": 100}})
    assert pos["runway"]["expected"]["status"] == "cash_positive"
    assert pos["runway"]["expected"]["runway_months"] is None

    # Depleted at launch (prelaunch capex >= starting cash)
    depleted = calculate_financials({"startup_budget": 10000, "assumptions": {**base, "setup_capex": 12000}})
    assert depleted["runway"]["expected"]["status"] == "depleted_at_launch"
    assert depleted["runway"]["expected"]["runway_months"] == 0.0
    assert depleted["runway"]["expected"]["funding_required_month"] == 0

    # Negative contribution margin -> break-even is None (never crashes)
    neg_contrib = calculate_financials({"startup_budget": 50000, "assumptions": {**base, "variable_cost_per_unit": 120}})
    assert neg_contrib["expected_case"]["break_even_units_per_month"] is None
    assert neg_contrib["runway"]["expected"]["status"] == "burning_cash"

    # Incomplete inputs -> runway and sensitivity stay incomplete
    incomplete = calculate_financials({"startup_budget": 10000, "assumptions": {"price_per_unit": 100}})
    assert incomplete["runway"]["status"] == "incomplete"
    assert incomplete["sensitivity"]["status"] == "incomplete"

    # Invalid negative/NaN/Inf values rejected
    for bad in (-1, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            calculate_financials({"startup_budget": 10000, "assumptions": {**base, "setup_capex": bad}})


def test_sensitivity_covers_all_six_variables_across_three_models():
    models = [
        # 1. SaaS / EdTech
        {"startup_budget": 1200000, "assumptions": {"price_per_unit": 500, "expected_units_per_month": 300, "downside_units_per_month": 150, "upside_units_per_month": 500, "fixed_monthly_costs": 120000, "variable_cost_per_unit": 50, "marketing_budget_monthly": 40000}},
        # 2. Grocery D2C
        {"startup_budget": 850000, "assumptions": {"price_per_unit": 650, "expected_units_per_month": 1000, "downside_units_per_month": 700, "upside_units_per_month": 1300, "fixed_monthly_costs": 110000, "variable_cost_per_unit": 470, "marketing_budget_monthly": 20000}},
        # 3. Manufacturing
        {"startup_budget": 6000000, "assumptions": {"price_per_unit": 12, "expected_units_per_month": 45000, "downside_units_per_month": 30000, "upside_units_per_month": 60000, "fixed_monthly_costs": 210000, "variable_cost_per_unit": 7, "marketing_budget_monthly": 30000}},
    ]
    for model in models:
        res = calculate_financials(model)
        sens = res["sensitivity"]
        assert sens["status"] == "complete"
        assert len(sens["variables"]) == 6
        var_names = {v["variable"] for v in sens["variables"]}
        assert var_names == {
            "price_per_unit",
            "expected_units_per_month",
            "variable_cost_per_unit",
            "fixed_monthly_costs",
            "marketing_budget_monthly",
            "startup_budget",
        }
        assert sens["top_profit_driver"] is not None
        # Verify +20% price improves net profit vs -20% price
        price_row = next(v for v in sens["variables"] if v["variable"] == "price_per_unit")
        m20 = next(s for s in price_row["scenarios"] if s["delta_percent"] == -20)
        p20 = next(s for s in price_row["scenarios"] if s["delta_percent"] == 20)
        assert p20["monthly_net_profit"] > m20["monthly_net_profit"]


def test_capital_breakdown_scenario_preserves_original_analysis(tmp_path, monkeypatch):
    import app.main as main
    db_file = tmp_path / "fin_sens_test.db"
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
            r = c.post("/api/auth/register", json={"display_name": "Fin", "email": "fin@example.com", "password": "Password123!", "confirm_password": "Password123!"})
            c.headers["X-CSRF-Token"] = r.json()["csrf_token"]
            biz = {
                "name": "Runway Cafe",
                "idea": "Specialty coffee kiosk near business park with subscription pass",
                "industry": "Food",
                "location": "Pune",
                "target_customers": "Commuters",
                "startup_budget": 500000,
                "assumptions": {
                    "price_per_unit": 200,
                    "expected_units_per_month": 400,
                    "downside_units_per_month": 250,
                    "upside_units_per_month": 600,
                    "fixed_monthly_costs": 80000,
                    "variable_cost_per_unit": 80,
                    "marketing_budget_monthly": 20000,
                },
            }
            aid = c.post("/api/analyses", json={"mode": "demo", "business": biz}).json()["id"]
            orig = c.get(f"/api/analyses/{aid}").json()
            orig_runway = orig["result"]["agents"]["finance"]["calculation"]["runway"]["expected"]["runway_months"]
            assert orig_runway == 9.6  # 500,000 / 52,000 = 9.615 -> 9.6

            revised_biz = {**biz, "assumptions": {**biz["assumptions"], "setup_capex": 200000}}
            sc = c.post(f"/api/analyses/{aid}/scenarios", json={"business": revised_biz}).json()
            saved_sc = c.get(f"/api/scenarios/{sc['id']}").json()
            assert saved_sc["status"] == "completed"
            assert saved_sc["result"]["comparison"]["metrics"]["expected_runway_months"] == {"original": 9.6, "revised": 5.8}
            # Original untouched
            assert c.get(f"/api/analyses/{aid}").json()["result"]["agents"]["finance"]["calculation"]["runway"]["expected"]["runway_months"] == 9.6
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()
