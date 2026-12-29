import pytest

from app import agents
from app.agents import _expected_loss, _synthesize, run_analysis
from app.schemas import BusinessIn


def _business(price):
    return BusinessIn(
        name="Test Venture", idea="A weekly meal box service for office workers.",
        industry="Food", location="Pune", target_customers="Office workers",
        startup_budget=500000, objectives="Validate demand", timeline="Six months",
        assumptions={
            "price_per_unit": price, "variable_cost_per_unit": 100,
            "expected_units_per_month": 500, "downside_units_per_month": 300,
            "upside_units_per_month": 700, "fixed_monthly_costs": 50000,
            "marketing_budget_monthly": 10000,
        },
    ).model_dump()


def _finance(profit):
    return {"calculation": {"expected_case": {"monthly_net_profit": profit}}}


def test_loss_making_business_is_reconsider():
    decision = run_analysis(_business(150), "demo")["decision"]
    assert decision["decision"] == "RECONSIDER"
    assert agents.LOSS_RATIONALE in decision["rationale"]


def test_profitable_business_keeps_previous_verdict():
    decision = run_analysis(_business(400), "demo")["decision"]
    assert decision["decision"] == "PROCEED WITH CAUTION"
    assert agents.LOSS_RATIONALE not in decision["rationale"]


def test_break_even_is_not_a_loss():
    assert not _expected_loss(_finance(0))


@pytest.mark.parametrize("finance", [
    None, {}, {"calculation": None}, {"calculation": {"expected_case": None}},
    _finance(None), _finance("-500"), _finance(True), _finance(float("nan")),
])
def test_unusable_values_are_not_treated_as_loss(finance):
    assert not _expected_loss(finance)


def test_strong_market_can_still_proceed_when_profitable_but_not_when_losing():
    base = {"intake": {"information_gaps": []}, "market": {"score": 80},
            "risk": {"risks": [{"risk": "x", "severity": 4}]}}
    assert _synthesize({**base, "finance": _finance(1000)})["decision"] == "PROCEED"
    assert _synthesize({**base, "finance": _finance(-1000)})["decision"] == "RECONSIDER"


def test_model_verdict_is_overridden_on_loss(monkeypatch):
    real = agents.run_agent_independently

    def fake(name, business, mode="demo", prior=None):
        if name == "strategy":
            return {"decision": "PROCEED", "rationale": ["Model view"]}
        return real(name, business, "demo", prior)

    monkeypatch.setattr(agents, "run_agent_independently", fake)
    decision = run_analysis(_business(150), "gemini")["decision"]
    assert decision["decision"] == "RECONSIDER"
    assert agents.LOSS_RATIONALE in decision["rationale"]

@pytest.mark.parametrize("raw_rationale,expected_prefix", [
    ("Model summary", ["Model summary"]),
    ("   ", []),
    (None, []),
    (["Point A", "Point B"], ["Point A", "Point B"]),
])
def test_model_override_normalizes_rationale_types(monkeypatch, raw_rationale, expected_prefix):
    real = agents.run_agent_independently

    def fake(name, business, mode="demo", prior=None):
        if name == "strategy":
            return {"decision": "PROCEED", "rationale": raw_rationale}
        return real(name, business, "demo", prior)

    monkeypatch.setattr(agents, "run_agent_independently", fake)
    decision = run_analysis(_business(150), "gemini")["decision"]
    assert decision["decision"] == "RECONSIDER"
    assert decision["rationale"][:len(expected_prefix) + 1] == expected_prefix + [agents.LOSS_RATIONALE]


def test_negative_infinity_is_not_treated_as_loss():
    assert not _expected_loss(_finance(float("-inf")))


def test_failed_specialist_and_loss_does_not_duplicate_loss_rationale(monkeypatch):
    real = agents.run_agent_independently

    def fake(name, business, mode="demo", prior=None):
        if name == "competitor":
            raise RuntimeError("boom")
        return real(name, business, "demo", prior)

    monkeypatch.setattr(agents, "run_agent_independently", fake)
    decision = run_analysis(_business(150), "gemini")["decision"]
    assert decision["decision"] == "RECONSIDER"
    assert decision["unavailable_agents"] == ["competitor"]
    assert decision["rationale"].count(agents.LOSS_RATIONALE) == 1


def test_high_severity_risk_still_triggers_reconsider_when_profitable():
    result = _synthesize({
        "intake": {"information_gaps": []},
        "market": {"score": 85},
        "finance": _finance(5000),
        "risk": {"risks": [{"risk": "critical", "severity": 20}]},
    })
    assert result["decision"] == "RECONSIDER"
    assert agents.LOSS_RATIONALE not in result["rationale"]


def test_sample_snapshots_risk_basis_matches_actual_risks():
    import json
    from pathlib import Path
    snap_path = Path(agents.__file__).resolve().parent / "services" / "sample_snapshots.json"
    snapshots = json.loads(snap_path.read_text(encoding="utf-8"))
    for slug, snap in snapshots.items():
        entries = [(f"{slug}:base", snap["result"])] + [
            (f"{slug}:sc#{sc['id']}", sc["result"]) for sc in snap.get("scenarios", [])
        ]
        for label, res in entries:
            risks = [r for r in res["agents"]["risk"]["risks"] if isinstance(r, dict)]
            max_sev = max((r.get("severity") or 0) for r in risks)
            expected = f"{len(risks)} identified risks; highest severity {max_sev}/25."
            assert res["agents"]["strategy"]["decision_drivers"]["risk_basis"] == expected, label
            assert res["decision"]["decision_drivers"]["risk_basis"] == expected, label

def _business_with_market_sizing(price):
    b = _business(price)
    b["market_sizing"] = {
        "segment": "Office workers",
        "geography": "Pune",
        "population": 10000,
        "serviceable_percent": 40,
        "obtainable_percent": 10,
        "annual_spend_inr": 1200,
        "methodology": "Bottom-up assumption for regression testing.",
    }
    return b


@pytest.mark.parametrize("strategy_payload,expected_prefix", [
    ({"decision": "PROCEED WITH CAUTION", "rationale": "Solid unit economics"}, ["Solid unit economics"]),
    ({"decision": "PROCEED WITH CAUTION", "rationale": None}, []),
    ({"decision": "PROCEED WITH CAUTION", "rationale": ["Item 1", "Item 2"]}, ["Item 1", "Item 2"]),
    ({"decision": "PROCEED WITH CAUTION"}, []),
    ({"decision": "PROCEED WITH CAUTION", "rationale": "The assumed obtainable annual opportunity is INR 480,000.00. Validate the segment and capture share before committing resources."}, []),
])
def test_run_analysis_market_sizing_normalizes_rationale(monkeypatch, strategy_payload, expected_prefix):
    real = agents.run_agent_independently
    expected_note = "The assumed obtainable annual opportunity is INR 480,000.00. Validate the segment and capture share before committing resources."

    def fake(name, business, mode="demo", prior=None):
        if name == "strategy":
            return dict(strategy_payload)
        return real(name, business, "demo", prior)

    monkeypatch.setattr(agents, "run_agent_independently", fake)
    decision = run_analysis(_business_with_market_sizing(400), "gemini")["decision"]
    assert decision["decision"] == "PROCEED WITH CAUTION"
    assert decision["rationale"] == expected_prefix + [expected_note]
    assert decision["rationale"].count(expected_note) == 1

