"""Shared comparison of saved analysis results."""

def compare_results(original_result:dict, result:dict, changed_fields:list[str])->dict:
    original_decision=(original_result or {}).get("decision",{}).get("decision")
    revised_decision=(result.get("decision") or {}).get("decision")
    old_agents=(original_result or {}).get("agents",{})
    new_agents=result.get("agents",{})
    def expected_finance(agents):
        return (agents.get("finance",{}).get("calculation",{}).get("expected_case") or {})
    def expected_runway(agents):
        return ((agents.get("finance",{}).get("calculation",{}).get("runway") or {}).get("expected") or {})
    def max_risk(agents):
        scores=[risk.get("severity") for risk in agents.get("risk",{}).get("risks",[]) if isinstance(risk,dict) and isinstance(risk.get("severity"),(int,float))]
        return max(scores) if scores else None
    def sizing(agents, key):
        return ((agents.get("market",{}).get("market_sizing") or {}).get("values") or {}).get(key)
    result["comparison"]={
        "original_decision": original_decision,
        "revised_decision": revised_decision,
        "recommendation_changed": original_decision != revised_decision,
        "explanation": ("The recommendation changed after re-running the affected agents for " if original_decision != revised_decision else "The recommendation remained the same after re-running the affected agents for ")
            + ", ".join(changed_fields) + ". The updated synthesis rationale is model interpretation of the saved revised findings, not proof of causation.",
        "metrics": {
            **{key: {"original": sizing(old_agents, key), "revised": sizing(new_agents, key)}
               for key in ("tam_inr", "sam_inr", "som_inr")},
            "market_score": {"original": old_agents.get("market",{}).get("score"),"revised": new_agents.get("market",{}).get("score")},
            "expected_monthly_net_profit_inr": {"original": expected_finance(old_agents).get("monthly_net_profit"),"revised": expected_finance(new_agents).get("monthly_net_profit")},
            "break_even_units_per_month": {"original": expected_finance(old_agents).get("break_even_units_per_month"),"revised": expected_finance(new_agents).get("break_even_units_per_month")},
            "expected_runway_months": {"original": expected_runway(old_agents).get("runway_months"),"revised": expected_runway(new_agents).get("runway_months")},
            "highest_risk_severity_25": {"original": max_risk(old_agents),"revised": max_risk(new_agents)},
        },
    }
    return result["comparison"]


def changed_assumptions(profile:dict, original:dict, agents:list[str])->tuple[list[str],list[str]]:
    changed=[key for key,value in profile.items() if key!="assumptions" and value!=original.get(key)]
    old_assumptions=original.get("assumptions") or {}; new_assumptions=profile.get("assumptions") or {}
    changed.extend(f"assumptions.{key}" for key in sorted(set(old_assumptions)|set(new_assumptions)) if old_assumptions.get(key)!=new_assumptions.get(key))
    mapping={"market_sizing":["market","risk","strategy"],"name":["intake","strategy"],"idea":["intake","market","competitor","technology","risk","strategy"],"industry":["intake","market","competitor","risk","strategy"],"location":["market","competitor","risk","strategy"],"target_customers":["intake","market","competitor","risk","strategy"],"startup_budget":["finance","risk","strategy"],"objectives":["intake","finance","risk","strategy"],"timeline":["intake","technology","risk","strategy"],"context":["intake","market","technology","finance","risk","strategy"],"assumptions.price_per_unit":["market","competitor","finance","risk","strategy"],"assumptions.expected_units_per_month":["market","finance","risk","strategy"],"assumptions.downside_units_per_month":["finance","risk","strategy"],"assumptions.upside_units_per_month":["finance","risk","strategy"],"assumptions.fixed_monthly_costs":["finance","risk","strategy"],"assumptions.variable_cost_per_unit":["finance","risk","strategy"],"assumptions.marketing_budget_monthly":["market","finance","risk","strategy"],"assumptions.setup_capex":["finance","risk","strategy"],"assumptions.equipment_inventory":["finance","risk","strategy"],"assumptions.deposits_prelaunch":["finance","risk","strategy"],"assumptions.working_capital_reserve":["finance","risk","strategy"],"assumptions.contingency_buffer":["finance","risk","strategy"],"assumptions.available_starting_cash":["finance","risk","strategy"],"assumptions.sales_channel":["market","competitor","technology","finance","risk","strategy"],"assumptions.operating_model":["technology","finance","risk","strategy"]}
    affected=sorted({agent for field in changed for agent in mapping.get(field,[])},key=agents.index)
    if "strategy" not in affected: affected.append("strategy")
    return changed, affected
