import math
from typing import TypedDict, Any, Annotated
from langgraph.graph import StateGraph, START, END
from app.services.gemini_client import generate_json
from app.services.research_provider import DemoResearchProvider
from app.services.research_provider import TavilyResearchProvider
from app.config import settings
from app.services.financial_analysis import calculate_financials
from app.services.market_sizing import calculate_market_size
from app.services.business_sector import demo_sector

def merge_dict(left: dict | None, right: dict | None) -> dict:
    return {**(left or {}), **(right or {})}

class WorkflowState(TypedDict, total=False):
    business: dict
    mode: str
    outputs: Annotated[dict[str, Any], merge_dict]
    statuses: Annotated[dict[str, str], merge_dict]
    decision: dict
    errors: Annotated[list[str], lambda left, right: (left or []) + (right or [])]
    agents_to_run: list[str]

AGENTS = ["intake", "market", "competitor", "technology", "finance", "risk", "strategy"]

def _demo_sector(b: dict) -> str:
    return demo_sector(b)

DEMO_SECTORS = {
    "food": {
        "competitor_types": ["Supermarkets and neighborhood grocers", "Local delivery and quick-commerce services"],
        "requirements": ["Supplier availability and quality checks", "Order and delivery tracking", "Food handling and temperature controls where products require them"],
        "risks": [
            ("Operational", "Spoilage or stockouts disrupt order quality", "Track fill rate and spoilage in a small delivery-zone pilot; define supplier substitutions."),
            ("Financial", "Delivery cost per order may exceed contribution margin", "Measure picking, packaging and last-mile cost per completed order before expanding."),
            ("Market", "Repeat demand and basket size are unverified", "Test paid repeat orders with the intended neighborhood or campus segment."),
        ],
        "priorities": ["Validate repeat orders and basket economics in one delivery zone", "Get supplier, spoilage and last-mile cost quotes", "Set food quality and fulfillment thresholds before expanding"],
    },
    "education": {
        "competitor_types": ["Tutoring services and coaching centers", "Learning platforms and school-provided tools"],
        "requirements": ["Curriculum-aligned learning content", "Teacher review and learner progress measures", "Student data privacy, consent and access controls"],
        "risks": [
            ("Operational", "Learning content may not fit curriculum or learner needs", "Review content with educators and measure learning outcomes in a bounded cohort."),
            ("Technology", "Student information may be mishandled", "Minimize collected data and review consent, retention and access controls before the pilot."),
            ("Market", "Teacher adoption and willingness to pay are unverified", "Interview schools and teachers, then test onboarding and paid renewal intent."),
        ],
        "priorities": ["Validate learning outcomes with educators and a small student cohort", "Confirm privacy, consent and school procurement needs", "Test teacher adoption and willingness to pay"],
    },
    "packaging": {
        "competitor_types": ["Conventional plastic and paper packaging suppliers", "Alternative fiber and reusable packaging products"],
        "requirements": ["Material performance and food-contact testing where applicable", "Evidence for compostability and environmental claims", "Supplier consistency and pilot-scale production controls"],
        "risks": [
            ("Operational", "Material quality or production yield may vary", "Run buyer-approved production batches and track defects, yield and lead time."),
            ("Regulatory", "Environmental or food-contact claims may lack required evidence", "Obtain relevant test results and certification guidance before making product claims."),
            ("Financial", "Production cost may not meet buyer price expectations", "Quote pilot tooling, material and conversion costs and validate target buyer pricing."),
        ],
        "priorities": ["Validate buyer specifications and willingness to pay with samples", "Confirm material claims, testing and sourcing evidence", "Measure pilot yield, quality and unit cost before equipment expansion"],
    },
    "general": {
        "competitor_types": ["Established providers serving the same customer need", "Substitutes customers use today"],
        "requirements": ["A focused customer-facing pilot", "Secure handling of customer and payment information where applicable", "Basic measures for conversion, retention and service quality"],
        "risks": [
            ("Market", "Demand and repeat use are unverified", "Interview target customers and test paid demand before scaling."),
            ("Financial", "Operating costs may exceed contribution margin", "Track unit economics and obtain supplier or operating cost quotes."),
            ("Operational", "Service quality may be inconsistent", "Define service measures and a response process for the pilot."),
        ],
        "priorities": ["Validate demand with target customers", "Obtain supplier and operating cost quotes", "Set measurable pilot success thresholds"],
    },
}

def _demo(name: str, b: dict, prior: dict) -> dict:
    label = b.get("name") or "New venture"
    idea = b.get("idea", "")
    currency_budget = b.get("startup_budget")
    sector_key = _demo_sector(b)
    sector = DEMO_SECTORS[sector_key]
    if name == "intake":
        return {"sector": b.get("industry") or "General business", "customers": b.get("target_customers") or "Customers described in the business idea", "objectives": b.get("objectives") or "Validate demand and sustainable unit economics", "location": b.get("location") or "Not specified", "information_gaps": ["Customer interviews", "Competitor pricing", "Validated operating costs"], "normalized_idea": idea, "evidence": "User-provided information"}
    if name == "market":
        try:
            context=DemoResearchProvider().market_context(b)
        except Exception as exc:
            context=DemoResearchProvider().market_context(b)
            context["live_research_error"] = f"Live research unavailable ({type(exc).__name__}); showing labeled demo hypotheses."
        live = bool(context.get("sources"))
        return {"attractiveness": "Evidence requires review" if live else "Unverified; validate locally", "score": None, **context,
                "trends": [], "evidence": context["evidence_classification"] if live else "Rule-based demo hypotheses; no live market research provider configured"}
    if name == "competitor":
        return {
            "discovery_status": "demo_hypotheses",
            "competitors": [
                {
                    "name": kind,
                    "category": "direct" if idx == 1 else "substitute",
                    "type": "Illustrative competitor category",
                    "main_offering": f"Established {sector_key} alternatives serving local buyers",
                    "target_customers": b.get("target_customers") or "Overlapping target segment",
                    "geographic_presence": b.get("location") or "Local launch market",
                    "positioning": "Incumbent convenience or price benchmark",
                    "pricing": "Pricing unavailable in demo mode",
                    "distribution_gtm": "Existing storefront or regional channels",
                    "strengths": ["Existing alternatives may have established customer access"],
                    "weaknesses": ["Fit for the proposed segment is unverified"],
                    "evidence": "Demo hypothesis; category only, no named competitor research",
                }
                for idx, kind in enumerate(sector["competitor_types"])
            ],
            "differentiation": [
                "Interview target customers about current alternatives",
                "Compare the pilot on a measurable outcome relevant to this sector",
            ],
            "underserved_needs": ["Specific unmet customer pain points require local buyer interviews"],
            "intense_competition_areas": ["Price-sensitive incumbent offerings in the target market"],
            "positioning_options": [
                f"Test a focused value proposition for {b.get('target_customers') or 'early adopters'}",
                "Differentiate on reliability, workflow fit or transparent pricing rather than broad catalog size",
            ],
            "strategic_implications": "Verify incumbent pricing and switching friction before committing expansion capital.",
            "positioning": f"Position {label} around a specific customer outcome; validate the alternatives locally.",
            "evidence_classification": "Demo hypotheses; no named competitors or live research retrieved",
            "evidence_assessment": {"quality": "Not assessed", "basis": "Demo mode has no live external sources."},
        }
    if name == "technology":
        return {"verdict": "Feasibility requires a scoped pilot", "requirements": sector["requirements"], "complexity": "Moderate; verify with a scoped pilot", "timeline": "Planning estimate only; confirm suppliers, integrations and delivery scope", "dependencies": ["Pilot scope and owner", "Sector-specific quality and compliance review", "Supplier or integration requirements"], "risks": ["Scope expansion before validating demand", "Sector requirements require owner and specialist review"], "evidence": "Demo hypothesis; feasibility and compliance were not independently assessed"}
    if name == "finance":
        return _financial_agent_output(b)
    if name == "risk":
        return {"risks": [{"category": category, "risk": risk, "likelihood": likelihood, "impact": impact, "severity": likelihood * impact, "mitigation": mitigation, "evidence": "Demo hypothesis; assess likelihood and impact with the business owner"} for (category, risk, mitigation), likelihood, impact in zip(sector["risks"], (3, 3, 3), (4, 4, 3))], "overall_exposure": "Directional demo assessment; validate likelihood, impact and mitigations with the business owner"}
    return _synthesize(prior)

LOSS_RATIONALE = "Expected monthly net profit is negative, so the recommendation is RECONSIDER."

def _rationale_list(value) -> list[str]:
    """Normalize strategy rationale to a list without splitting strings or failing on None."""
    if isinstance(value, (list, tuple)):
        return list(value)
    if isinstance(value, str):
        return [value] if value.strip() else []
    return []

def _expected_loss(finance) -> bool:
    """True only when the finance output holds a real, negative expected monthly net profit."""
    try:
        profit = finance["calculation"]["expected_case"]["monthly_net_profit"]
    except (KeyError, TypeError):
        return False
    return isinstance(profit, (int, float)) and not isinstance(profit, bool) and math.isfinite(profit) and profit < 0

def _synthesize(outputs: dict) -> dict:
    fin = outputs.get("finance", {})
    risks = outputs.get("risk", {}).get("risks", [])
    gaps = outputs.get("intake", {}).get("information_gaps", [])
    missing = outputs.get("_failed_agents", [])
    severe = any((r.get("severity") or 0) >= 20 for r in risks)
    market_score = outputs.get("market", {}).get("score")
    if missing or not outputs.get("finance") or not outputs.get("risk"):
        decision = "RECONSIDER"
    elif severe or (market_score is not None and market_score < 40): decision = "RECONSIDER"
    elif _expected_loss(fin): decision = "RECONSIDER"
    elif not risks or (market_score is not None and market_score >= 70 and not gaps): decision = "PROCEED"
    else: decision = "PROCEED WITH CAUTION"
    rationale = []
    if _expected_loss(fin): rationale.append(LOSS_RATIONALE)
    if missing: rationale.append("Recommendation is restricted because these agents failed: " + ", ".join(missing) + ".")
    if risks: rationale.append(f"The assessment identifies {len(risks)} risks; the highest severity is {max(r.get('severity') or 0 for r in risks)}/25.")
    if fin.get("calculation", {}).get("status") == "incomplete":
        rationale.append("Break-even, ROI and payback require the missing financial inputs.")
    elif fin.get("calculation", {}).get("status") == "complete":
        expected_fin = fin.get("calculation", {}).get("expected_case") or {}
        if expected_fin.get("monthly_net_profit") is not None:
            be_units = expected_fin.get("break_even_units_per_month")
            be_text = f"{be_units} units/month" if be_units is not None else "unavailable (contribution <= 0)"
            rationale.append(
                f"Expected monthly net profit is INR {expected_fin['monthly_net_profit']:,.2f} with break-even at {be_text}."
            )
    elif fin.get("break_even_units_per_month") is None:
        rationale.append("Break-even volume is unavailable because the supplied contribution per unit is not positive.")
    runway_expected = (fin.get("calculation", {}).get("runway") or {}).get("expected") or {}
    if runway_expected.get("status") == "depleted_at_launch":
        rationale.append("Pre-launch capital outflows exceed available starting cash; additional upfront funding is needed before launch.")
    elif runway_expected.get("status") == "burning_cash" and runway_expected.get("runway_months") is not None:
        rationale.append(f"Expected monthly net burn implies {runway_expected['runway_months']} months of cash runway (additional funding needed by month {runway_expected['funding_required_month']}).")
    if market_score is None: rationale.append("No quantified market score is available; market evidence should be validated before committing capital.")
    if not rationale: rationale.append("Available findings support moving forward; validate assumptions against customer and operating evidence.")
    priority_set = DEMO_SECTORS[_demo_sector(outputs.get("_business", {}))]
    priorities = priority_set["priorities"]
    return {"decision": decision, "rationale": rationale, "swot": {"strengths": ["Business hypothesis and objectives are documented"] if outputs.get("intake") else [], "weaknesses": ["Evidence gaps in demand and unit economics"] if gaps or fin.get("break_even_units_per_month") is None else [], "opportunities": outputs.get("market", {}).get("opportunities", []), "threats": [str(x.get("risk") or x.get("title") or x.get("description") or "Identified risk") if isinstance(x, dict) else str(x) for x in risks]}, "priorities": priorities, "information_that_could_change_decision": gaps, "financial_snapshot": {"break_even_units_per_month": fin.get("break_even_units_per_month"), "roi_percent": fin.get("roi_percent")}, "unavailable_agents": missing, "disclaimer": "Decision support only; validate sources and assumptions. This is not financial advice or a guarantee of commercial success."}

def _financial_agent_output(business: dict) -> dict:
    assumptions = business.get("assumptions") or {}
    if hasattr(assumptions, "model_dump"):
        assumptions = assumptions.model_dump()
    calculation = calculate_financials(business)
    expected = calculation.get("expected_case") or {}
    return {
        "currency": "INR", "startup_costs": business.get("startup_budget"),
        "monthly_fixed_costs": assumptions.get("fixed_monthly_costs"),
        "revenue_per_unit": assumptions.get("price_per_unit"),
        "variable_cost_per_unit": assumptions.get("variable_cost_per_unit"),
        "contribution_per_unit": expected.get("contribution_per_unit"),
        "break_even_units_per_month": expected.get("break_even_units_per_month"),
        "roi_percent": expected.get("annual_roi_percent"),
        "payback_months": expected.get("payback_months"),
        "assumptions": [*(["There is no break-even estimate until all required inputs are supplied."] if calculation["status"] == "incomplete" else []), "Numeric calculations use only structured values entered by the user.", *calculation["missing_inputs"], *calculation["forecast_assumptions"]],
        "note": "Financial forecast is incomplete; provide the listed missing inputs." if calculation["status"] == "incomplete" else "Deterministic calculations use the formulas shown in the financial scenario output.",
        "calculation": calculation,
    }

def _roadmap(business: dict, outputs: dict, decision: dict) -> dict:
    location = business.get("location") or "the selected launch market"
    customers = business.get("target_customers") or "the target customer segment"
    missing = outputs.get("finance", {}).get("calculation", {}).get("missing_inputs", [])
    risks = outputs.get("risk", {}).get("risks", [])
    tech = outputs.get("technology", {})
    priorities = decision.get("priorities", [])
    risk_names = [item.get("risk", "Unvalidated operating risk") for item in risks if isinstance(item, dict)]
    return {
        "status": "Planning estimate",
        "timing_note": "Milestone windows are planning estimates, not verified delivery dates. No costs are estimated without sourced or user-provided cost inputs.",
        "cost_note": "Resource and cost estimates must be confirmed with the business owner and suppliers.",
        "immediate": [
            {"action": f"Validate the business assumptions with {customers} in {location}.", "resources": business.get("context") or "Founder-led customer discovery; team size not verified.", "dependency": "Access to intended customers", "risk": risk_names[0] if risk_names else "Demand remains unverified", "success_indicator": "Record interviews, stated willingness to pay, and evidence supporting or rejecting the idea."},
            {"action": "Complete the missing financial inputs: " + (", ".join(missing) if missing else "review pricing, demand and cost assumptions against quotes"), "resources": "Founder and finance support; specific staffing/costs not estimated.", "dependency": "Supplier or operating cost information", "risk": "Unvalidated unit economics", "success_indicator": "Structured finance inputs are complete and traceable to owner-provided values or quotes."},
        ],
        "short_term": [
            {"window": "Planning estimate: weeks 2–8", "milestone": f"Design a bounded pilot for {customers} in {location}.", "resources": business.get("context") or "Roles and budget require confirmation.", "dependencies": tech.get("dependencies", []), "risks": risk_names[:3], "success_indicators": ["Pilot scope and owner are documented", "Demand, conversion and repeat-use measures are selected before launch"]},
        ],
        "medium_term": [
            {"window": "Planning estimate: months 2–6", "milestone": "Review pilot evidence and update the decision before committing to expansion.", "resources": "Use the team and partners confirmed by the business owner; no headcount estimate supplied.", "dependencies": ["Pilot results", "Updated cost and demand inputs"], "risks": risk_names[:3], "success_indicators": ["Observed results are compared with pre-set pilot thresholds", "A revised recommendation records which evidence changed the decision"]},
        ],
        "source_priorities": priorities,
    }

INSTRUCTIONS = {
 "intake":"Normalize the supplied business details. Do not add unsupported facts. Return JSON with sector, customers, objectives, location, information_gaps, normalized_idea, evidence.",
 "market":"Assess market opportunity using the supplied business profile and research_context. Use only source URLs/titles in that context; never invent citations, market statistics, named competitors, or facts. Label hypotheses and explain when external research is unavailable. Return JSON with attractiveness, score 0-100 or null, opportunities, challenges, trends, evidence, and sources copied from research_context.",
 "competitor":"Analyze direct competitors, indirect competitors/substitutes, and alternative ways customers solve the problem using research_context. Name a specific competitor only if it appears in a supplied source and link each named finding to that source URL. Never invent competitor names or pricing; state 'Pricing unavailable in retrieved sources' when not verified in sources. If sources do not identify reliable competitors, set discovery_status to 'inconclusive' and discuss generic categories as hypotheses. Keep at most 5 concise competitors with short 1-sentence fields. Return JSON with discovery_status ('sourced' or 'inconclusive'), competitors (array of objects with name, category ('direct'|'indirect'|'substitute'), type, main_offering, target_customers, geographic_presence, positioning, pricing, distribution_gtm, strengths, weaknesses, evidence, source_url), differentiation, underserved_needs, intense_competition_areas, positioning_options, strategic_implications, positioning, sources, evidence_classification.",
 "technology":"Assess implementation feasibility, requirements, complexity, timeline dependencies and technical risks. Return JSON.",
 "finance":"Use only user-provided quantities. If inputs are missing, do not invent financial forecasts. Include formulas/assumptions. Return JSON with startup_costs, monthly_fixed_costs, revenue_per_unit, variable_cost_per_unit, contribution_per_unit, break_even_units_per_month, roi_percent, payback_months, assumptions, note.",
 "risk":"Identify operational, financial, market and technology risks; likelihood and impact 1-5; include mitigation. Return JSON with risks (array of objects each containing risk, category, likelihood, impact, severity, mitigation) and overall_exposure.",
 "strategy":"Synthesize all agent findings into a transparent recommendation PROCEED, PROCEED WITH CAUTION, or RECONSIDER. If prior_findings._failed_agents is nonempty, recommend RECONSIDER and disclose every failed agent. Return JSON decision, rationale, swot, priorities, information_that_could_change_decision, disclaimer. Never guarantee outcomes."
}

def _node(name):
    def run(state: WorkflowState):
        outputs = dict(state.get("outputs", {})); statuses = dict(state.get("statuses", {}))
        selected = state.get("agents_to_run")
        if selected is not None and name not in selected:
            return {"outputs": {name: outputs[name]} if name in outputs else {}, "statuses": {name: "reused"}}
        try:
            prior = dict(outputs)
            if name == "strategy":
                prior["_failed_agents"] = [agent for agent, status in state.get("statuses", {}).items() if status == "failed"]
                prior["_business"] = state["business"]
            # A failed specialist leaves insufficient evidence for a live synthesis.
            # Record the restricted decision without another model request.
            result = _synthesize(prior) if name == "strategy" and prior["_failed_agents"] else run_agent_independently(name, state["business"], state["mode"], prior)
            if name == "strategy" and prior["_failed_agents"]:
                result["decision"] = "RECONSIDER"
                result["unavailable_agents"] = prior["_failed_agents"]
                result["rationale"] = _rationale_list(result.get("rationale")) + ["Recommendation restricted because agents failed: " + ", ".join(prior["_failed_agents"]) + "."]
            # Applies to model-written verdicts too: a projected loss cannot be a go-ahead.
            if name == "strategy" and _expected_loss(prior.get("finance")) and result.get("decision") != "RECONSIDER":
                result["decision"] = "RECONSIDER"
                result["rationale"] = _rationale_list(result.get("rationale")) + [LOSS_RATIONALE]
            update = {"outputs": {name: result}, "statuses": {name: "completed"}}
            if name == "strategy": update["decision"] = result
            return update
        except Exception as exc:
            return {"statuses": {name: "failed"}, "errors": [f"{name}: {exc}"]}
    return run

def build_graph():
    graph = StateGraph(WorkflowState)
    for name in AGENTS: graph.add_node(name, _node(name))
    graph.add_edge(START, "intake")
    # Explicit fan-out after normalized intake. LangGraph joins the independent work at strategy.
    specialists = ["market", "competitor", "technology", "finance", "risk"]
    for name in specialists: graph.add_edge("intake", name)
    graph.add_edge(specialists, "strategy")
    graph.add_edge("strategy", END)
    return graph.compile()

def run_analysis(business: dict, mode: str, baseline_result: dict | None = None, agents_to_run: list[str] | None = None) -> dict:
    outputs = dict((baseline_result or {}).get("agents", {}))
    selected = list(dict.fromkeys([*(agents_to_run or AGENTS), "strategy"])) if baseline_result else None
    state = build_graph().invoke({"business": business, "mode": mode, "outputs": outputs, "statuses": {}, "errors": [], **({"agents_to_run": selected} if selected is not None else {})})
    result = {"agents": state.get("outputs", {}), "agent_status": state.get("statuses", {}), "decision": state.get("decision"), "mode": mode, "errors": state.get("errors", [])}
    if isinstance(result["decision"], dict):
        sizing = result["agents"].get("market", {}).get("market_sizing") or {}
        result["decision"]["market_opportunity"] = {
            "status": sizing.get("status", "incomplete"),
            "values": sizing.get("values"),
            "basis": "Annual opportunity from user assumptions; not confirmed revenue or demand.",
        }
        if sizing.get("status") == "complete":
            som = sizing["values"]["som_inr"]
            note = f"The assumed obtainable annual opportunity is INR {som:,.2f}. Validate the segment and capture share before committing resources."
            rationale = _rationale_list(result["decision"].get("rationale"))
            if note not in rationale:
                rationale.append(note)
            result["decision"]["rationale"] = rationale
        result["decision"]["decision_drivers"] = _decision_drivers(result["agents"], mode)
        result["decision"]["roadmap"] = _roadmap(business, result["agents"], result["decision"])
    return result


def _decision_drivers(agents_out: dict, mode: str) -> dict:
    """Summarize deterministic financial, risk, and evidence drivers behind the recommendation."""
    fin_calc = (agents_out.get("finance") or {}).get("calculation") or {}
    expected = fin_calc.get("expected_case") or {}
    runway_exp = (fin_calc.get("runway") or {}).get("expected") or {}
    top_driver = (fin_calc.get("sensitivity") or {}).get("top_profit_driver")
    risks = [r for r in ((agents_out.get("risk") or {}).get("risks") or []) if isinstance(r, dict)]
    max_sev = max((r.get("severity") or 0 for r in risks), default=None)
    mkt = agents_out.get("market") or {}
    comp = agents_out.get("competitor") or {}
    mkt_sources = len(mkt.get("sources") or [])
    comp_sources = len(comp.get("sources") or [])

    if fin_calc.get("status") == "complete":
        fin_basis = (
            f"Deterministic expected net profit INR {expected.get('monthly_net_profit'):,.2f}/mo; "
            f"break-even {expected.get('break_even_units_per_month') if expected.get('break_even_units_per_month') is not None else 'not reached'} units/mo; "
            f"runway status: {runway_exp.get('status', 'unavailable')}."
        )
    else:
        fin_basis = "Incomplete financial inputs; missing: " + ", ".join(fin_calc.get("missing_inputs") or []) + "."

    return {
        "financial_basis": fin_basis,
        "most_sensitive_lever": (
            f"{top_driver['label']} (a ±10% shift changes monthly profit by INR {top_driver['ten_percent_swing_inr']:,.2f})"
            if top_driver
            else "Unavailable until complete financial inputs are provided."
        ),
        "risk_basis": (
            f"{len(risks)} identified risks; highest severity {max_sev}/25."
            if risks
            else "No structured risk items saved."
        ),
        "evidence_basis": (
            f"Demo mode illustrative data ({mkt_sources} live sources)."
            if mode == "demo"
            else f"Gemini synthesis with {mkt_sources} market and {comp_sources} competitor Tavily source(s) ({(mkt.get('evidence_assessment') or {}).get('quality', 'Not assessed')})."
        ),
    }

def run_agent_independently(name: str, business: dict, mode: str = "demo", prior: dict | None = None) -> dict:
    if name not in AGENTS: raise ValueError(f"Unknown agent '{name}'.")
    if mode == "demo":
        output = _demo(name, business, prior or {})
        if name == "market": output["market_sizing"] = calculate_market_size(business)
        return output
    if mode != "gemini": raise ValueError("Mode must be demo or gemini.")
    # User-entered financial assumptions are calculated deterministically; a language
    # model cannot improve arithmetic and its output was previously discarded anyway.
    if name == "finance": return _financial_agent_output(business)
    payload={"business": business, "prior_findings": prior or {}}
    if name in {"market","competitor"}:
        if settings.tavily_api_key:
            try:
                provider=TavilyResearchProvider()
                full_context=provider.competitor_context(business) if name=="competitor" else provider.market_context(business)
                # Keep prompt payload compact while preserving full sources on output
                prompt_sources=[{**s,"relevant_context":str(s.get("relevant_context") or "")[:500],"description":str(s.get("description") or "")[:500]} for s in full_context.get("sources",[])[:6]]
                payload["research_context"]={**full_context,"sources":prompt_sources}
                full_research_context=full_context
            except Exception as exc:
                full_research_context={"sources":[],"evidence_classification":"Live research unavailable; no source verified for this run.","live_research_error":type(exc).__name__}
                payload["research_context"]=full_research_context
        else:
            full_research_context={"sources":[],"evidence_classification":"No external research provider configured."}
            payload["research_context"]=full_research_context
    else:
        full_research_context=None
    required = {
        "intake": ["sector", "customers", "objectives", "information_gaps"],
        "market": ["opportunities", "challenges", "evidence"],
        "competitor": ["competitors", "differentiation", "positioning"],
        "technology": ["requirements", "complexity", "risks"],
        "finance": ["assumptions", "note"], "risk": ["risks", "overall_exposure"],
        "strategy": ["decision", "rationale", "priorities", "disclaimer"],
    }[name]
    expected_types = {
        "intake": {"information_gaps": list},
        "market": {"opportunities": list, "challenges": list, "evidence": str, "score": (int, float, type(None))},
        "competitor": {"competitors": list, "differentiation": list, "positioning": str},
        "technology": {"requirements": list, "complexity": str, "risks": list},
        "finance": {"assumptions": list, "note": str, "startup_costs": (int, float, type(None)), "monthly_fixed_costs": (int, float, type(None)), "revenue_per_unit": (int, float, type(None)), "variable_cost_per_unit": (int, float, type(None)), "contribution_per_unit": (int, float, type(None)), "break_even_units_per_month": (int, float, type(None)), "roi_percent": (int, float, type(None)), "payback_months": (int, float, type(None))},
        "risk": {"risks": list, "overall_exposure": str},
        "strategy": {"rationale": list, "priorities": list, "disclaimer": str, "swot": dict},
    }[name]
    def invalid_fields(value: dict) -> list[str]:
        invalid = [key for key in required if key not in value] + [
            key for key, expected in expected_types.items()
            if key in value and not isinstance(value[key], expected)
        ]
        if name == "risk" and isinstance(value.get("risks"), list) and any(not isinstance(item, dict) for item in value["risks"]):
            invalid.append("risks")
        if name == "strategy" and isinstance(value.get("swot"), dict) and any(not isinstance(items, list) for items in value["swot"].values()):
            invalid.append("swot")
        return list(dict.fromkeys(invalid))
    # Gemini can occasionally return truncated but syntactically valid JSON, especially
    # when several specialist calls run concurrently. Retry once with an explicit schema
    # reminder before treating the agent as failed.
    output = generate_json(INSTRUCTIONS[name], payload)
    missing = invalid_fields(output)
    invalid_decision = name == "strategy" and output.get("decision") not in {"PROCEED", "PROCEED WITH CAUTION", "RECONSIDER"}
    if invalid_decision and "decision" not in missing: missing.append("decision")
    if missing or invalid_decision:
        retry_instruction = (
            INSTRUCTIONS[name]
            + " Your prior response did not satisfy the required JSON contract. Return a complete JSON object "
            + "with every required top-level field: " + ", ".join(required)
            + (". The decision must be exactly PROCEED, PROCEED WITH CAUTION, or RECONSIDER." if name == "strategy" else ".")
            + " Use null or an empty array when the profile lacks evidence; do not omit required fields."
        )
        output = generate_json(retry_instruction, payload)
        missing = invalid_fields(output)
        invalid_decision = name == "strategy" and output.get("decision") not in {"PROCEED", "PROCEED WITH CAUTION", "RECONSIDER"}
        if invalid_decision and "decision" not in missing: missing.append("decision")
    if missing:
        value_hints = {
            "sector": "a concise string", "customers": "a concise string", "objectives": "a concise string",
            "location": "a string", "information_gaps": "an array of strings", "normalized_idea": "a string",
            "attractiveness": "a concise string", "score": "a number from 0 to 100 or null",
            "opportunities": "an array of strings", "challenges": "an array of strings", "trends": "an array of strings",
            "evidence": "a concise string", "competitors": "an array of objects with name, type, strengths, weaknesses, evidence",
            "differentiation": "an array of strings", "positioning": "a concise string",
            "requirements": "an array of strings", "complexity": "a concise string", "risks": "an array of strings",
            "assumptions": "an array of strings", "note": "a concise string", "overall_exposure": "a concise string",
            "decision": "exactly PROCEED, PROCEED WITH CAUTION, or RECONSIDER", "rationale": "an array of strings",
            "priorities": "an array of strings", "disclaimer": "a concise string", "swot": "an object with strengths, weaknesses, opportunities, threats arrays",
        }
        if name == "risk": value_hints["risks"] = "an array of objects with risk, category, likelihood, impact, severity and mitigation fields"
        missing_contract = "; ".join(f'"{key}": {value_hints.get(key, "a value appropriate to the requested JSON contract")}' for key in missing)
        repaired = generate_json(
            f"Return a JSON object containing these missing fields: {missing_contract}. Do not omit any listed field.",
            {"business": business, "partial_output": output, "missing_fields": missing},
        )
        output.update(repaired)
        missing = invalid_fields(output)
        if name == "strategy" and output.get("decision") not in {"PROCEED", "PROCEED WITH CAUTION", "RECONSIDER"} and "decision" not in missing:
            missing.append("decision")
    if missing:
        raise ValueError(f"Gemini {name} output has missing or invalid fields: {', '.join(missing)}")
    if name == "market" and output.get("score") is not None and (not isinstance(output["score"], (int, float)) or not 0 <= output["score"] <= 100):
        raise ValueError("Gemini market score must be a number from 0 to 100 or null.")
    if name == "strategy" and output.get("decision") not in {"PROCEED", "PROCEED WITH CAUTION", "RECONSIDER"}:
        raise ValueError("Gemini strategy decision must be PROCEED, PROCEED WITH CAUTION, or RECONSIDER.")
    if name in {"market","competitor"}:
        rc = full_research_context or payload["research_context"]
        output["sources"]=rc.get("sources",[])
        output["evidence_classification"]=rc.get("evidence_classification","Unverified model hypotheses")
        output["evidence_assessment"]=rc.get("evidence_assessment",{"quality":"Not assessed","basis":"No provider evidence available."})
    if name == "risk" and isinstance(output.get("risks"), list):
        normalized_risks = []
        for item in output["risks"]:
            if not isinstance(item, dict):
                continue
            r_label = str(item.get("risk") or item.get("title") or item.get("description") or "Operational risk")
            l_val = item.get("likelihood") if isinstance(item.get("likelihood"), (int, float)) else 3
            i_val = item.get("impact") if isinstance(item.get("impact"), (int, float)) else 3
            sev_val = item.get("severity") if isinstance(item.get("severity"), (int, float)) else l_val * i_val
            normalized_risks.append({**item, "risk": r_label, "likelihood": l_val, "impact": i_val, "severity": sev_val})
        output["risks"] = normalized_risks
    if name == "finance":
        output = _financial_agent_output(business)
    if name == "market":
        output["market_sizing"] = calculate_market_size(business, output.get("sources", []))
    return output
