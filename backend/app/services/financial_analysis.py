"""Deterministic financial calculations from user-entered assumptions only."""
from decimal import Decimal, ROUND_HALF_UP, ROUND_CEILING, ROUND_FLOOR

INPUT_LABELS = {
    "startup_budget": "Initial investment",
    "price_per_unit": "Price / revenue per unit / period",
    "expected_units_per_month": "Expected monthly demand",
    "downside_units_per_month": "Downside monthly demand",
    "upside_units_per_month": "Upside monthly demand",
    "fixed_monthly_costs": "Monthly fixed operating costs",
    "variable_cost_per_unit": "Variable cost per unit",
    "marketing_budget_monthly": "Monthly marketing budget",
}

CAPITAL_FIELDS = {
    "setup_capex": ("One-time setup / registration costs", True),
    "equipment_inventory": ("Initial equipment & inventory", True),
    "deposits_prelaunch": ("Deposits & pre-launch costs", True),
    "working_capital_reserve": ("Working capital reserve", False),
    "contingency_buffer": ("Contingency buffer", False),
}


def _d(value) -> Decimal:
    return Decimal(str(value))


def _money(value: Decimal) -> float:
    return float(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _validate_non_negative(name: str, value) -> Decimal | None:
    if value is None:
        return None
    d = _d(value)
    if not d.is_finite() or d < 0:
        raise ValueError(f"{name} must be a finite, non-negative number.")
    return d


def _calculate_capital(assumptions: dict, startup_budget: Decimal | None) -> dict:
    items = {}
    prelaunch = Decimal("0")
    reserve_total = Decimal("0")
    provided_any = False
    for key, (label, is_prelaunch) in CAPITAL_FIELDS.items():
        val = _validate_non_negative(label, assumptions.get(key))
        if val is not None:
            provided_any = True
            items[key] = {"label": label, "amount": _money(val), "phase": "pre_launch" if is_prelaunch else "reserve"}
            if is_prelaunch:
                prelaunch += val
            else:
                reserve_total += val
        else:
            items[key] = {"label": label, "amount": None, "phase": "pre_launch" if is_prelaunch else "reserve"}

    explicit_cash = _validate_non_negative("Available starting cash", assumptions.get("available_starting_cash"))
    starting_cash = explicit_cash if explicit_cash is not None else startup_budget
    cash_source = (
        "available_starting_cash"
        if explicit_cash is not None
        else ("startup_budget" if startup_budget is not None else None)
    )
    total_required = (prelaunch + reserve_total) if provided_any else None
    gap = (total_required - starting_cash) if (total_required is not None and starting_cash is not None) else None
    launch_cash = (starting_cash - prelaunch) if starting_cash is not None else None

    return {
        "status": "provided" if provided_any else "not_itemized",
        "items": items,
        "prelaunch_outflow_inr": _money(prelaunch) if provided_any else 0.0,
        "reserves_planned_inr": _money(reserve_total) if provided_any else None,
        "total_required_inr": _money(total_required) if total_required is not None else None,
        "starting_cash_inr": _money(starting_cash) if starting_cash is not None else None,
        "starting_cash_source": cash_source,
        "launch_cash_inr": _money(launch_cash) if launch_cash is not None else None,
        "capital_gap_inr": _money(gap) if gap is not None else None,
        "formula": "prelaunch_outflow = setup_capex + equipment_inventory + deposits_prelaunch; total_required = prelaunch_outflow + working_capital_reserve + contingency_buffer; launch_cash = starting_cash − prelaunch_outflow",
    }


def _case_runway(case_name: str, monthly_net_profit: Decimal, launch_cash: Decimal | None) -> dict:
    if launch_cash is None:
        return {
            "case": case_name,
            "status": "incomplete",
            "launch_cash_inr": None,
            "monthly_net_cash_flow_inr": _money(monthly_net_profit),
            "monthly_net_burn_inr": None,
            "runway_months": None,
            "funding_required_month": None,
            "month_12_cash_balance_inr": None,
            "note": "Starting cash is missing; runway cannot be calculated.",
            "schedule_12_months": [],
        }

    schedule = []
    balance = launch_cash
    depletion_month = 0 if launch_cash <= 0 and monthly_net_profit <= 0 else None
    for month in range(1, 13):
        opening = balance
        closing = opening + monthly_net_profit
        if depletion_month is None and closing < 0:
            depletion_month = month
        schedule.append(
            {
                "month": month,
                "opening_cash": _money(opening),
                "net_cash_flow": _money(monthly_net_profit),
                "closing_cash": _money(closing),
            }
        )
        balance = closing

    if launch_cash <= 0:
        return {
            "case": case_name,
            "status": "depleted_at_launch",
            "launch_cash_inr": _money(launch_cash),
            "monthly_net_cash_flow_inr": _money(monthly_net_profit),
            "monthly_net_burn_inr": _money(-monthly_net_profit) if monthly_net_profit < 0 else 0.0,
            "runway_months": 0.0,
            "funding_required_month": 0,
            "month_12_cash_balance_inr": _money(balance),
            "note": "Pre-launch outflows meet or exceed available starting cash; additional capital is required before launch.",
            "schedule_12_months": schedule,
        }

    if monthly_net_profit > 0:
        return {
            "case": case_name,
            "status": "cash_positive",
            "launch_cash_inr": _money(launch_cash),
            "monthly_net_cash_flow_inr": _money(monthly_net_profit),
            "monthly_net_burn_inr": 0.0,
            "runway_months": None,
            "funding_required_month": None,
            "month_12_cash_balance_inr": _money(balance),
            "note": f"Positive monthly net cash generation (+INR {_money(monthly_net_profit):,.2f}/mo) under constant inputs; cash does not deplete in this case.",
            "schedule_12_months": schedule,
        }

    if monthly_net_profit == 0:
        return {
            "case": case_name,
            "status": "break_even",
            "launch_cash_inr": _money(launch_cash),
            "monthly_net_cash_flow_inr": 0.0,
            "monthly_net_burn_inr": 0.0,
            "runway_months": None,
            "funding_required_month": None,
            "month_12_cash_balance_inr": _money(balance),
            "note": "Zero monthly net burn under constant inputs; cash balance holds steady unless costs increase or demand falls.",
            "schedule_12_months": schedule,
        }

    burn = -monthly_net_profit
    exact_months = launch_cash / burn
    runway_months = float(exact_months.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
    funding_month = int(exact_months.to_integral_value(rounding=ROUND_FLOOR)) + 1
    return {
        "case": case_name,
        "status": "burning_cash",
        "launch_cash_inr": _money(launch_cash),
        "monthly_net_cash_flow_inr": _money(monthly_net_profit),
        "monthly_net_burn_inr": _money(burn),
        "runway_months": runway_months,
        "funding_required_month": funding_month,
        "month_12_cash_balance_inr": _money(balance),
        "note": f"Burns INR {_money(burn):,.2f}/month; launch cash is exhausted in month {funding_month} ({runway_months} months runway).",
        "schedule_12_months": schedule,
    }


def _case(
    name: str,
    units: Decimal,
    price: Decimal,
    variable: Decimal,
    fixed: Decimal,
    marketing: Decimal,
    investment: Decimal,
) -> dict:
    revenue = units * price
    variable_costs = units * variable
    gross_profit = revenue - variable_costs
    operating_costs = fixed + marketing
    net_profit = gross_profit - operating_costs
    contribution = price - variable
    break_even = None
    break_even_revenue = None
    if contribution > 0:
        break_even = int((operating_costs / contribution).to_integral_value(rounding=ROUND_CEILING))
        break_even_revenue = _money(Decimal(break_even) * price)
    roi = (net_profit * 12 / investment * 100) if investment > 0 else None
    payback = investment / net_profit if net_profit > 0 else None
    cumulative = Decimal("0")
    cashflow = []
    for month in range(1, 13):
        net_cash = net_profit - investment if month == 1 else net_profit
        cumulative += net_cash
        cashflow.append({"month": month, "net_cash_flow": _money(net_cash), "cumulative_cash_flow": _money(cumulative)})
    return {
        "case": name,
        "units_per_month": _money(units),
        "monthly_revenue": _money(revenue),
        "monthly_gross_profit": _money(gross_profit),
        "monthly_net_profit": _money(net_profit),
        "contribution_per_unit": _money(contribution),
        "break_even_units_per_month": break_even,
        "break_even_revenue_per_month": break_even_revenue,
        "annual_roi_percent": _money(roi) if roi is not None else None,
        "payback_months": _money(payback) if payback is not None else None,
        "cash_flow_12_months": cashflow,
    }


def _sensitivity_table(
    price: Decimal,
    expected_units: Decimal,
    variable: Decimal,
    fixed: Decimal,
    marketing: Decimal,
    investment: Decimal,
    launch_cash: Decimal | None,
    prelaunch_outflow: Decimal,
    explicit_cash: Decimal | None,
) -> dict:
    variables = [
        ("price_per_unit", "Selling price per unit", price),
        ("expected_units_per_month", "Expected monthly volume", expected_units),
        ("variable_cost_per_unit", "Variable cost per unit", variable),
        ("fixed_monthly_costs", "Fixed monthly costs", fixed),
        ("marketing_budget_monthly", "Monthly marketing spend", marketing),
        ("startup_budget", "Startup investment / capital", investment),
    ]
    deltas = [-20, -10, 10, 20]
    rows = []
    top_driver = None
    top_swing = Decimal("-1")

    for var_key, var_label, base_val in variables:
        scenarios = []
        net_at_minus_10 = None
        net_at_plus_10 = None
        for pct in deltas:
            factor = Decimal("1") + Decimal(pct) / Decimal("100")
            new_val = (base_val * factor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            p = new_val if var_key == "price_per_unit" else price
            u = new_val if var_key == "expected_units_per_month" else expected_units
            v = new_val if var_key == "variable_cost_per_unit" else variable
            f = new_val if var_key == "fixed_monthly_costs" else fixed
            m = new_val if var_key == "marketing_budget_monthly" else marketing
            inv = new_val if var_key == "startup_budget" else investment
            c = _case("Sensitivity", u, p, v, f, m, inv)
            if pct == -10:
                net_at_minus_10 = Decimal(str(c["monthly_net_profit"]))
            elif pct == 10:
                net_at_plus_10 = Decimal(str(c["monthly_net_profit"]))
            # If starting cash comes from startup_budget, adjust launch cash when startup_budget varies
            lc = (inv - prelaunch_outflow) if (explicit_cash is None and var_key == "startup_budget") else launch_cash
            rw = _case_runway("Sensitivity", _d(c["monthly_net_profit"]), lc)
            scenarios.append(
                {
                    "delta_percent": pct,
                    "input_value": _money(new_val),
                    "monthly_revenue": c["monthly_revenue"],
                    "contribution_per_unit": c["contribution_per_unit"],
                    "break_even_units_per_month": c["break_even_units_per_month"],
                    "monthly_net_profit": c["monthly_net_profit"],
                    "annual_roi_percent": c["annual_roi_percent"],
                    "runway_status": rw["status"],
                    "runway_months": rw["runway_months"],
                }
            )
        swing = abs(net_at_plus_10 - net_at_minus_10) if (net_at_plus_10 is not None and net_at_minus_10 is not None) else Decimal("0")
        if swing > top_swing:
            top_swing = swing
            top_driver = {"variable": var_key, "label": var_label, "ten_percent_swing_inr": _money(swing)}
        rows.append({"variable": var_key, "label": var_label, "base_value": _money(base_val), "scenarios": scenarios})

    return {
        "status": "complete",
        "method": "One-variable-at-a-time deterministic perturbation (-20%, -10%, +10%, +20%) holding other inputs constant.",
        "top_profit_driver": top_driver,
        "variables": rows,
    }


def calculate_financials(business: dict) -> dict:
    assumptions = business.get("assumptions") or {}
    if hasattr(assumptions, "model_dump"):
        assumptions = assumptions.model_dump()
    investment = business.get("startup_budget")
    required = {
        "startup_budget": investment,
        "price_per_unit": assumptions.get("price_per_unit"),
        "expected_units_per_month": assumptions.get("expected_units_per_month"),
        "downside_units_per_month": assumptions.get("downside_units_per_month"),
        "upside_units_per_month": assumptions.get("upside_units_per_month"),
        "fixed_monthly_costs": assumptions.get("fixed_monthly_costs"),
        "variable_cost_per_unit": assumptions.get("variable_cost_per_unit"),
        "marketing_budget_monthly": assumptions.get("marketing_budget_monthly"),
    }
    missing = [INPUT_LABELS[key] for key, value in required.items() if value is None]
    budget_dec = _validate_non_negative("Initial investment", investment)
    capital = _calculate_capital(assumptions, budget_dec)

    common = {
        "currency": "INR",
        "status": "incomplete" if missing else "complete",
        "missing_inputs": missing,
        "input_provenance": {
            INPUT_LABELS[key]: ("User-provided" if value is not None else "Missing; request from user")
            for key, value in required.items()
        },
        "formulas": {
            "revenue": "unit price × units sold",
            "gross_profit": "revenue − variable costs",
            "net_profit": "gross profit − fixed operating costs − marketing budget",
            "break_even": "(fixed operating costs + marketing budget) ÷ (unit price − variable cost), rounded up",
            "annual_roi": "(monthly net profit × 12) ÷ initial investment × 100; excludes tax and financing",
            "payback": "initial investment ÷ positive monthly net profit",
            "cash_runway": "(starting cash − pre-launch capex) ÷ monthly net burn when monthly net profit < 0",
        },
        "forecast_assumptions": [
            "Constant monthly demand, pricing and costs for the 12-month cash-flow horizon",
            "No tax, financing cost, inflation, working-capital timing or demand growth is modeled",
        ],
        "capital_requirement": capital,
        "runway": {
            "status": "incomplete",
            "formula": "launch_cash = starting_cash − prelaunch_outflow; if monthly_net_profit < 0, runway_months = launch_cash ÷ abs(monthly_net_profit)",
            "cases": [],
            "expected": None,
        },
        "sensitivity": {
            "status": "incomplete",
            "method": "Requires complete financial inputs before perturbing assumptions.",
            "top_profit_driver": None,
            "variables": [],
        },
        "cases": [],
    }
    if missing:
        return common

    numeric = {key: _d(value) for key, value in required.items()}
    if any(not value.is_finite() or value < 0 for value in numeric.values()):
        raise ValueError("Financial inputs must be finite, non-negative numbers.")
    if not numeric["downside_units_per_month"] <= numeric["expected_units_per_month"] <= numeric["upside_units_per_month"]:
        raise ValueError("Demand cases must be ordered downside ≤ expected ≤ upside.")

    price = numeric["price_per_unit"]
    variable = numeric["variable_cost_per_unit"]
    fixed = numeric["fixed_monthly_costs"]
    marketing = numeric["marketing_budget_monthly"]
    initial = numeric["startup_budget"]

    cases = [
        _case("Downside", numeric["downside_units_per_month"], price, variable, fixed, marketing, initial),
        _case("Expected", numeric["expected_units_per_month"], price, variable, fixed, marketing, initial),
        _case("Upside", numeric["upside_units_per_month"], price, variable, fixed, marketing, initial),
    ]
    common["cases"] = cases
    common["expected_case"] = cases[1]

    launch_cash = _d(capital["launch_cash_inr"]) if capital["launch_cash_inr"] is not None else None
    runway_cases = [
        _case_runway(c["case"], _d(c["monthly_net_profit"]), launch_cash)
        for c in cases
    ]
    common["runway"] = {
        "status": "complete" if launch_cash is not None else "incomplete",
        "formula": "launch_cash = starting_cash − prelaunch_outflow; if monthly_net_profit < 0, runway_months = launch_cash ÷ abs(monthly_net_profit)",
        "starting_cash_inr": capital["starting_cash_inr"],
        "starting_cash_source": capital["starting_cash_source"],
        "prelaunch_outflow_inr": capital["prelaunch_outflow_inr"],
        "launch_cash_inr": capital["launch_cash_inr"],
        "cases": runway_cases,
        "expected": runway_cases[1],
    }

    explicit_cash = _validate_non_negative("Available starting cash", assumptions.get("available_starting_cash"))
    prelaunch_outflow = _d(capital["prelaunch_outflow_inr"])
    common["sensitivity"] = _sensitivity_table(
        price,
        numeric["expected_units_per_month"],
        variable,
        fixed,
        marketing,
        initial,
        launch_cash,
        prelaunch_outflow,
        explicit_cash,
    )
    return common
