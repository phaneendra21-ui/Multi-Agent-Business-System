"""Answers grounded in saved demo findings."""
import json

def grounded_demo_answer(question:str,business:dict,result:dict)->str:
    q=question.lower(); agents=result.get("agents",{}); decision=result.get("decision",{})
    if any(word in q for word in ("tam", "sam", "som", "market size", "market sizing", "reachable market")):
        sizing=agents.get("market",{}).get("market_sizing") or {}
        if sizing.get("status")!="complete":
            return "Market sizing is incomplete. Add the missing assumptions in a scenario before calculating an estimate."
        values=sizing["values"]
        return (f"The saved annual estimates are TAM INR {values['tam_inr']:,.2f}, SAM INR {values['sam_inr']:,.2f} "
                f"and SOM INR {values['som_inr']:,.2f}. {sizing['provenance']} "
                "The obtainable share is applied to SAM. These are assumptions, not confirmed demand.")
    if any(word in q for word in ("alternative strategy","compare strategy","online-only","subscription","storefront","channel")):
        comparison=result.get("comparison")
        if comparison:
            return f"This saved comparison is {comparison.get('revised_decision','unavailable')} versus the original {comparison.get('original_decision','unavailable')}. {comparison.get('explanation','Review the saved changed assumptions and updated agent findings.') }"
        return "No alternative strategy is saved in this result. Use Compare a strategy in this analysis workspace; the new option will be saved separately and the original will remain unchanged."
    if any(word in q for word in ("missing information","missing input","what do i need","what else")) or ("assumption" in q and not any(word in q for word in ("financial","finance","cost","budget","revenue"))):
        missing=agents.get("finance",{}).get("calculation",{}).get("missing_inputs",[])
        questions=decision.get("information_that_could_change_decision",[])
        items=list(dict.fromkeys([*missing,*questions]))
        return "The saved analysis flags: " + ("; ".join(str(x) for x in items) if items else "no explicit missing inputs; validate sources and owner assumptions") + ". These are recorded evidence gaps, not new research."
    if any(word in q for word in ("roadmap","implement","milestone","next step","timeline")):
        roadmap=decision.get("roadmap") or {}
        actions=[item.get("action") or item.get("milestone") for phase in ("immediate","short_term","medium_term") for item in roadmap.get(phase,[]) if isinstance(item,dict)]
        return "Saved implementation roadmap: " + ("; ".join(actions) if actions else "no roadmap was saved") + ". Timing and resource notes are planning estimates; no new schedule or cost was verified."
    if any(word in q for word in ("risk","danger","impact")):
        risks=agents.get("risk",{}).get("risks",[])
        risks=[r for r in risks if isinstance(r,dict)]
        if risks:
            highest=max(risks,key=lambda r:r.get("severity") or 0)
            return f"The saved risk assessment ranks {highest.get('risk','the listed risk')} highest at {highest.get('severity','unscored')}/25. Its recorded mitigation is: {highest.get('mitigation','review the risk assessment')}. This answer uses the saved analysis and does not rerun risk scoring."
    if any(word in q for word in ("budget","fund","money","cost","financial","revenue","profit","break-even","roi","payback")):
        finance=agents.get("finance",{}); calc=finance.get("calculation",{}); expected=calc.get("expected_case") or {}
        if calc.get("status")!="complete":
            return "The financial analysis is incomplete. It needs: " + (", ".join(calc.get("missing_inputs",[])) or "validated unit price, demand and cost assumptions") + ". No revenue or return estimate was invented."
        return f"The deterministic expected case reports monthly revenue {expected.get('monthly_revenue')}, monthly net profit {expected.get('monthly_net_profit')}, break-even {expected.get('break_even_units_per_month')} units/month, annual ROI {expected.get('annual_roi_percent')}%, and payback {expected.get('payback_months')} months. These values use the saved user inputs and stated model limits."
    for key, words in {"intake":("intake","business profile","customer information"),"market":("market","opportunity","demand"),"competitor":("competitor","alternative","differentiation"),"technology":("technology","technical","feasibility"),"finance":("finance","financial"),"strategy":("strategy","recommendation","decision")}.items():
        if any(word in q for word in words):
            return f"Saved {key} agent findings: {json.dumps(agents.get(key,{}),ensure_ascii=False)}. This answer reflects the stored result; no agent was rerun."
    priorities="; ".join(decision.get("priorities",[])) or "No priorities were saved."
    return f"Based on the saved findings for {business.get('name','this business')}, the recommendation is {decision.get('decision','unavailable')}. Recorded next steps: {priorities}. To assess changed assumptions, save a what-if scenario or strategy comparison; the original remains unchanged."

