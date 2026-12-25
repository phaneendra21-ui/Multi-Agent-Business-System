"""Regenerate the bundled illustrative samples without external requests.

Run from backend with `python scripts/build_sample_snapshots.py`.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.agents import run_analysis
from app.schemas import BusinessIn
from app.services.contextual_answers import grounded_demo_answer
from app.services.sample_analyses import simulate_sample, SNAPSHOTS

PROFILES = [
    (
        "campus-cart",
        {
            "name": "CampusCart",
            "idea": "An online grocery delivery service for university students, with scheduled campus baskets and reusable packaging.",
            "industry": "Grocery and retail",
            "location": "Pune, India",
            "target_customers": "Students living near one university campus",
            "startup_budget": 850000,
            "objectives": "Validate repeat orders and positive contribution per basket within a single-campus pilot.",
            "timeline": "Six-month pilot",
            "context": "One campus, a local produce supplier and a rented delivery vehicle.",
            "assumptions": {
                "price_per_unit": 650,
                "expected_units_per_month": 1000,
                "downside_units_per_month": 700,
                "upside_units_per_month": 1300,
                "fixed_monthly_costs": 110000,
                "variable_cost_per_unit": 470,
                "marketing_budget_monthly": 20000,
                "sales_channel": "Online ordering",
                "operating_model": "Scheduled campus delivery",
            },
        },
        {
            "label": "Campus pickup instead of delivery",
            "changes": {
                "variable_cost_per_unit": 420,
                "expected_units_per_month": 850,
                "downside_units_per_month": 600,
                "upside_units_per_month": 1100,
                "operating_model": "Campus pickup points",
            },
        },
        [
            "Which operational risk should the campus pilot validate first?",
            "How were the financial results calculated?",
            "Explain the market sizing calculation.",
        ],
    ),
    (
        "learnloop-ai",
        {
            "name": "LearnLoop AI",
            "idea": "An AI-powered education platform for secondary school students with adaptive practice and teacher reviewed learning plans.",
            "industry": "Education technology",
            "location": "Bengaluru, India",
            "target_customers": "Secondary schools, teachers and students",
            "startup_budget": 1800000,
            "objectives": "Validate learning outcomes and teacher adoption in a paid pilot.",
            "timeline": "Nine-month pilot",
            "context": "A small teaching team and a curriculum reviewer.",
            "assumptions": {
                "price_per_unit": 500,
                "expected_units_per_month": 500,
                "downside_units_per_month": 300,
                "upside_units_per_month": 700,
                "fixed_monthly_costs": 150000,
                "variable_cost_per_unit": 120,
                "marketing_budget_monthly": 25000,
                "sales_channel": "School partnerships",
                "operating_model": "Teacher reviewed subscriptions",
            },
        },
        {
            "label": "Direct family subscriptions",
            "changes": {
                "price_per_unit": 550,
                "expected_units_per_month": 420,
                "downside_units_per_month": 250,
                "upside_units_per_month": 650,
                "marketing_budget_monthly": 45000,
                "sales_channel": "Direct family subscriptions",
                "operating_model": "Parent onboarding",
            },
        },
        [
            "What evidence should we collect about teacher adoption?",
            "Why did Stratwise recommend PROCEED WITH CAUTION?",
            "What assumptions are missing or need verification?",
        ],
    ),
    (
        "terraform-pack",
        {
            "name": "TerraForm Pack",
            "idea": "A sustainable packaging startup making compostable molded-fiber food containers for regional restaurants.",
            "industry": "Sustainable manufacturing",
            "location": "Pune, India",
            "target_customers": "Regional restaurants and food distributors",
            "startup_budget": 6000000,
            "objectives": "Validate material performance, buyer demand and production costs before expansion.",
            "timeline": "Twelve-month feasibility phase",
            "context": "Pilot tooling and a prospective fiber supplier; certification remains unverified.",
            "assumptions": {
                "price_per_unit": 12,
                "expected_units_per_month": 45000,
                "downside_units_per_month": 30000,
                "upside_units_per_month": 60000,
                "fixed_monthly_costs": 210000,
                "variable_cost_per_unit": 7,
                "marketing_budget_monthly": 30000,
                "sales_channel": "Direct restaurant sales",
                "operating_model": "Pilot manufacturing",
            },
        },
        {
            "label": "Distributor led launch",
            "changes": {
                "price_per_unit": 10,
                "expected_units_per_month": 60000,
                "downside_units_per_month": 40000,
                "upside_units_per_month": 80000,
                "marketing_budget_monthly": 18000,
                "sales_channel": "Regional distributors",
            },
        },
        [
            "Which material and certification risks need validation?",
            "Why is TerraForm Pack marked RECONSIDER at baseline assumptions?",
            "What should I do first?",
        ],
    ),
]

ILLUSTRATIVE_SIZING = {
    "campus-cart": {
        "segment": "Students near the pilot campus",
        "geography": "Pune campus catchment",
        "population": 12000,
        "serviceable_percent": 35,
        "obtainable_percent": 8,
        "annual_spend_inr": 12000,
        "methodology": "Illustrative student count, delivery coverage and repeat-order spend; validate with campus and order surveys.",
        "demand_evidence": "Illustrative demo baseline only. Validate paid repeat orders in a single-campus cohort.",
        "entry_constraints": "Delivery radius and peak-hour capacity.",
        "references": [
            {
                "field": "population",
                "title": "Illustrative campus enrollment estimate (DEMO DATA)",
                "url": "",
                "observed_on": "2026-10-01",
                "note": "Synthetic demo assumption for presentation; verify actual campus headcount locally.",
            }
        ],
    },
    "learnloop-ai": {
        "segment": "Secondary school learners",
        "geography": "Bengaluru pilot school network",
        "population": 24000,
        "serviceable_percent": 25,
        "obtainable_percent": 10,
        "annual_spend_inr": 6000,
        "methodology": "Illustrative learner count, school eligibility and annual subscription; validate with school rosters and paid pilots.",
        "demand_evidence": "Illustrative demo baseline. Teacher adoption and renewal intent require live school validation.",
        "entry_constraints": "School procurement and curriculum alignment.",
        "references": [
            {
                "field": "annual_spend_inr",
                "title": "Illustrative annual per-student subscription benchmark (DEMO DATA)",
                "url": "",
                "observed_on": "2026-10-01",
                "note": "Synthetic demo assumption; validate school willingness to pay.",
            }
        ],
    },
    "terraform-pack": {
        "segment": "Food service packaging buyers",
        "geography": "Pune regional restaurant market",
        "population": 1800,
        "serviceable_percent": 30,
        "obtainable_percent": 12,
        "annual_spend_inr": 90000,
        "methodology": "Illustrative buyer count, material fit and annual packaging spend; validate using buyer interviews and purchase quotes.",
        "demand_evidence": "Illustrative demo baseline. No confirmed purchase orders or signed distributor contracts.",
        "entry_constraints": "Material testing, tooling capacity and buyer specifications.",
        "references": [
            {
                "field": "population",
                "title": "Illustrative regional restaurant count (DEMO DATA)",
                "url": "",
                "observed_on": "2026-10-01",
                "note": "Synthetic demo assumption; verify target restaurant volume with local buyer interviews.",
            }
        ],
    },
}

DEMO_ENRICHMENT = {
    "campus-cart": {
        "intake_gaps": [
            "Verified 4-week repeat-order rate among hostel students",
            "Per-basket spoilage allowance with local produce vendors",
        ],
        "market_score": 74,
        "market_attractiveness": "Illustrative favorable pilot niche (DEMO DATA)",
        "opportunities": [
            "Scheduled evening hostel-gate drop-offs reduce per-order last-mile cost compared with on-demand slots",
            "Pre-portioned weekly student meal & fruit baskets simplify vendor procurement",
        ],
        "challenges": [
            "Academic term breaks create sharp seasonal demand drops",
            "Low-cost quick-commerce competitors already operate near major campuses",
        ],
        "trends": [
            "Predictable scheduled campus delivery windows lower delivery density thresholds (illustrative demo note)",
            "Reusable crate/bag deposit loops appeal to campus sustainability groups (illustrative demo note)",
        ],
        "competitors": [
            {
                "name": "Local Campus Kirana & Mess Suppliers (Illustrative Category)",
                "type": "Indirect / incumbent substitute",
                "strengths": ["Zero delivery lead time for walk-in essentials", "Existing credit/trust with local students"],
                "weaknesses": ["Limited curated weekly produce bundles", "No digital scheduled basket ordering"],
                "evidence": "DEMO DATA hypothesis; no live competitor research executed offline.",
            },
            {
                "name": "10-Minute Quick-Commerce Apps (Illustrative Category)",
                "type": "Direct digital substitute",
                "strengths": ["High brand awareness and wide SKU catalog", "Fast on-demand delivery"],
                "weaknesses": ["Higher convenience fees on small student baskets", "Less tailored to scheduled weekly student budgets"],
                "evidence": "DEMO DATA hypothesis; pricing and fee structures require live local verification.",
            },
        ],
        "positioning": "Illustrative positioning: budget-predictable weekly campus baskets with scheduled group drop-offs rather than high-fee instant delivery.",
        "tech_complexity": "Low-to-moderate; launchable with mobile web ordering, scheduled slot batching and supplier pick-lists.",
        "risks": [
            ("Operational", "Fresh produce spoilage or stockouts during exam/holiday weeks", "Use pre-order cutoffs 18 hours before delivery and flexible substitute baskets.", 2, 4),
            ("Market", "Students revert to quick-commerce apps after introductory discount expires", "Measure unsubsidized week-4 repeat rate before adding a second campus.", 3, 3),
            ("Financial", "Last-mile delivery cost per basket rises if drop-off windows scatter", "Consolidate orders into two fixed evening campus drop-off slots.", 2, 3),
        ],
        "decision": "PROCEED",
        "rationale": [
            "Expected case generates INR 50,000/month net profit at 1,000 baskets/month with break-even at 723 baskets/month (deterministic DEMO DATA calculation).",
            "Downside case (700 baskets/month) is slightly below break-even (-INR 4,000/month), so single-campus pilot validation of repeat rate is required before expansion.",
            "Risks are operational and bounded within a single campus launch rather than capital-heavy manufacturing.",
        ],
        "swot": {
            "strengths": ["Positive expected contribution margin (INR 180/basket) and 17-month expected payback on illustrative inputs", "Scheduled delivery model lowers per-drop logistics cost"],
            "weaknesses": ["Downside demand (700 baskets) sits 23 units below break-even", "Dependent on academic calendar occupancy"],
            "opportunities": ["Hostel-group subscription bundles", "Low-waste reusable crate return deposits"],
            "threats": ["Aggressive discounting by incumbent quick-commerce platforms", "Produce price volatility"],
        },
        "priorities": [
            "Run a 6-week paid single-campus pilot tracking week-4 repeat orders without heavy discounting",
            "Lock in fixed-slot hostel drop-off logistics and vendor spoilage agreements",
            "Validate actual basket size and contribution margin against the 723-unit break-even threshold",
        ],
    },
    "learnloop-ai": {
        "intake_gaps": [
            "Signed pilot LOIs from at least 3 Bengaluru secondary schools",
            "Parent/guardian consent and student data retention policy review",
            "Teacher weekly adoption time requirement",
        ],
        "market_score": 62,
        "market_attractiveness": "Illustrative moderate opportunity with adoption friction (DEMO DATA)",
        "opportunities": [
            "Teachers seek automated formative practice grading that preserves syllabus control",
            "Exam-focused secondary cohorts show willingness to pay when schools endorse the tool",
        ],
        "challenges": [
            "Long school procurement cycles (6–12 months) delay B2B cash collection",
            "Strict student privacy expectations require minimal data collection and explicit consent",
        ],
        "trends": [
            "Teacher-in-the-loop adaptive practice outperforms standalone consumer AI tutors in school pilots (illustrative demo note)",
            "Schools increasingly require auditability of AI-generated hints (illustrative demo note)",
        ],
        "competitors": [
            {
                "name": "Local Coaching & Tuition Centers (Illustrative Category)",
                "type": "Incumbent substitute",
                "strengths": ["Strong parent trust and face-to-face accountability", "Established board-exam track record"],
                "weaknesses": ["High tuition fees and fixed batch schedules", "Limited individualized diagnostic tracking"],
                "evidence": "DEMO DATA hypothesis; no live local competitor retrieval occurred.",
            },
            {
                "name": "Consumer EdTech Test-Prep Apps (Illustrative Category)",
                "type": "Direct digital competitor",
                "strengths": ["Large video content libraries and marketing budgets"],
                "weaknesses": ["Low organic completion rates without teacher involvement", "Often disconnected from individual school pacing"],
                "evidence": "DEMO DATA hypothesis; verify current pricing and school adoption directly.",
            },
        ],
        "positioning": "Illustrative positioning: teacher-supervised adaptive practice integrated into weekly school pacing rather than an unsupervised student chatbot.",
        "tech_complexity": "Moderate; requires role-based teacher/student access controls, curriculum tagging and prompt guardrails.",
        "risks": [
            ("Market", "School procurement delays push paid revenue beyond the 9-month pilot runway", "Pilot paid term-passes with 2–3 private schools or test direct parent cohorts alongside school trials.", 4, 4),
            ("Technology", "Student PII handling or unreviewed AI outputs create compliance/trust risk", "Keep teacher approval in the loop and minimize stored student identifiers.", 3, 4),
            ("Financial", "Expected monthly profit (INR 15,000) leaves thin cushion against customer acquisition costs", "Validate school cohort size (>461 paid seats/month break-even) before adding full-time sales staff.", 3, 4),
        ],
        "decision": "PROCEED WITH CAUTION",
        "rationale": [
            "Expected case generates INR 15,000/month net profit (10% annual ROI, 120-month payback on INR 18,00,000 startup capital), leaving narrow margin for school sales delays.",
            "Break-even is 461 paid seats/month; downside demand (300 seats) produces a -INR 61,000/month operating shortfall.",
            "Proceed only with a bounded 2–3 school pilot that validates teacher weekly active use and student data governance before scaling.",
        ],
        "swot": {
            "strengths": ["High gross contribution margin per seat (INR 380/month at illustrative INR 500 price)", "Teacher-reviewed workflow reduces hallucination risk"],
            "weaknesses": ["Thin expected net profit (INR 15,000/month) vs INR 18,00,000 capital", "Long 120-month payback at baseline volume"],
            "opportunities": ["Term-based school licensing packages", "Board-exam diagnostic reporting for parents"],
            "threats": ["Slow institutional procurement cycles", "Free AI study tools reducing perceived differentiation"],
        },
        "priorities": [
            "Secure 2–3 bounded school pilot agreements with clear weekly teacher usage targets",
            "Implement student data minimization, consent workflows and teacher review controls",
            "Test direct-to-family pricing strategy if school procurement cycles exceed 4 months",
        ],
    },
    "terraform-pack": {
        "intake_gaps": [
            "Verified compostability and food-contact lab test certifications",
            "Confirmed molded-fiber raw material quotes and scrap-rate estimates",
            "Signed buyer purchase commitments above 48,000 units/month",
        ],
        "market_score": 48,
        "market_attractiveness": "Illustrative capital-intensive market with margin pressure (DEMO DATA)",
        "opportunities": [
            "Single-use plastic restrictions encourage restaurants to evaluate fiber alternatives",
            "Regional specialty food brands value compostable branding on takeaway packaging",
        ],
        "challenges": [
            "Price-sensitive restaurants resist paying a premium over conventional plastic/paper",
            "INR 60,00,000 initial tooling and setup capital creates high fixed-cost exposure",
        ],
        "trends": [
            "Moisture/grease barrier performance without PFAS coatings is a primary buyer hurdle (illustrative demo note)",
            "Distributor volume commitments often determine factory utilization (illustrative demo note)",
        ],
        "competitors": [
            {
                "name": "Conventional Plastic & Paper Packaging Suppliers (Illustrative Category)",
                "type": "Low-cost incumbent substitute",
                "strengths": ["Significantly lower unit price and reliable leak resistance", "Existing wholesale distribution across Pune"],
                "weaknesses": ["Regulatory and sustainability pressure on single-use plastics"],
                "evidence": "DEMO DATA hypothesis; no live supplier pricing retrieved offline.",
            },
            {
                "name": "National Bagasse & Molded-Fiber Manufacturers (Illustrative Category)",
                "type": "Direct sustainable competitor",
                "strengths": ["Economies of scale and existing certifications"],
                "weaknesses": ["Higher minimum order quantities for regional specialty sizes"],
                "evidence": "DEMO DATA hypothesis; verify incumbent wholesale rates locally.",
            },
        ],
        "positioning": "Illustrative positioning: custom regional restaurant sizes with verified food-contact certification—viable only if unit costs fall or volume exceeds 48,000 units/month.",
        "tech_complexity": "High operational & manufacturing complexity; requires tooling precision, moisture barrier testing and quality QA.",
        "risks": [
            ("Financial", "Baseline expected volume (45,000 units/mo) falls below the 48,000 units/mo break-even, losing INR 15,000/month", "Do not commit INR 60,00,000 capital until pre-orders exceed 55,000 units/mo or variable cost drops below INR 6/unit.", 5, 4),
            ("Regulatory", "Unverified compostability or food-contact claims risk buyer rejection", "Complete third-party lab certification on pilot samples before commercial contracts.", 4, 5),
            ("Operational", "Molded-fiber tooling defects or raw-pulp moisture variability raise unit cost", "Run contract-manufactured pilot batches before purchasing dedicated machinery.", 4, 4),
        ],
        "decision": "RECONSIDER",
        "rationale": [
            "At baseline assumptions (INR 12 price, INR 7 variable cost, INR 2,10,000 fixed costs, INR 30,000 marketing), expected monthly net profit is -INR 15,000 (loss-making) because 45,000 units/month is below the 48,000 units/month break-even.",
            "Downside demand (30,000 units/month) widens the monthly loss to -INR 90,000 while exposing INR 60,00,000 in upfront manufacturing capital.",
            "Reconsider full capital deployment; test contract manufacturing or a distributor-led high-volume model before buying tooling.",
        ],
        "swot": {
            "strengths": ["Addresses sustainability demand in regional food-service packaging"],
            "weaknesses": ["Baseline expected case loses INR 15,000/month on INR 60,00,000 capital", "Certifications and pulp supply quotes remain unverified"],
            "opportunities": ["Distributor volume contracts (60,000+ units/month)", "Contract-manufacturing pilot before capex"],
            "threats": ["Low-cost plastic/bagasse incumbents undercutting INR 12/unit pricing", "Tooling/scrap overruns"],
        },
        "priorities": [
            "Hold INR 60,00,000 capex; validate demand using contract-manufactured sample batches first",
            "Secure food-contact and compostability test evidence before pitching restaurant chains",
            "Rework unit economics (target >55,000 units/month or <INR 6 variable cost) via distributor scenario",
        ],
    },
}


def _apply_demo_enrichment(slug: str, result: dict):
    cfg = DEMO_ENRICHMENT[slug]
    agents = result["agents"]
    agents["intake"]["information_gaps"] = cfg["intake_gaps"]
    agents["market"].update({
        "score": cfg["market_score"],
        "attractiveness": cfg["market_attractiveness"],
        "opportunities": cfg["opportunities"],
        "challenges": cfg["challenges"],
        "trends": cfg["trends"],
        "evidence": "DEMO DATA · Illustrative offline market example; no live Tavily search was executed.",
        "evidence_classification": "DEMO DATA · Synthetic example only; source traceability cannot be demonstrated offline.",
        "evidence_assessment": {
            "quality": "Illustrative Demo Only",
            "basis": "Offline snapshot (DEMO DATA). No live Tavily retrieval occurred and no external URLs are verified.",
        },
    })
    agents["competitor"].update({
        "competitors": cfg["competitors"],
        "positioning": cfg["positioning"],
        "evidence_classification": "DEMO DATA · Illustrative competitor categories; not verified real-world competitor research.",
        "evidence_assessment": {
            "quality": "Illustrative Demo Only",
            "basis": "Offline snapshot (DEMO DATA). Competitor categories are synthetic examples for product demonstration.",
        },
    })
    agents["technology"]["complexity"] = cfg["tech_complexity"]
    agents["risk"]["risks"] = [
        {
            "category": cat,
            "risk": risk,
            "likelihood": l,
            "impact": imp,
            "severity": l * imp,
            "mitigation": mit,
            "evidence": "DEMO DATA · Illustrative risk assessment; validate likelihood and impact locally.",
        }
        for cat, risk, mit, l, imp in cfg["risks"]
    ]
    agents["risk"]["overall_exposure"] = f"DEMO DATA · Highest illustrative risk severity {max(l * imp for _, _, _, l, imp in cfg['risks'])}/25."
    result["decision"].update({
        "decision": cfg["decision"],
        "rationale": cfg["rationale"],
        "swot": cfg["swot"],
        "priorities": cfg["priorities"],
        "information_that_could_change_decision": cfg["intake_gaps"],
        "disclaimer": "DEMO DATA · Illustrative decision support snapshot only. Assumptions and synthetic evidence require real-world validation.",
    })
    agents["strategy"] = result["decision"]


def main():
    snapshots = {}
    for index, (slug, raw, alternative, questions) in enumerate(PROFILES, 1):
        raw = {**raw, "market_sizing": ILLUSTRATIVE_SIZING[slug]}
        business = BusinessIn(**raw).model_dump()
        result = run_analysis(business, "demo")
        result["business_snapshot"] = business
        result["data_classification"] = "DEMO DATA"
        _apply_demo_enrichment(slug, result)

        sample = {
            "id": -index,
            "slug": slug,
            "business": business,
            "status": "completed",
            "mode": "sample",
            "result": result,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        revised = {**business, "assumptions": {**business["assumptions"], **alternative["changes"]}}
        alternative_result = simulate_sample(sample, revised, "strategy", alternative["label"])
        alternative_result.update({"id": 2, "analysis_id": -index})
        what_if = {**business, "startup_budget": round(business["startup_budget"] * 1.1, 2)}
        what_if_result = simulate_sample(sample, what_if, "what_if")
        what_if_result.update({"id": 1, "analysis_id": -index})
        sample["scenarios"] = [alternative_result, what_if_result]
        sample["followups"] = [
            {
                "id": q_idx,
                "question": q,
                "answer": grounded_demo_answer(q, business, result),
                "created_at": sample["created_at"],
            }
            for q_idx, q in enumerate(questions, 1)
        ]
        snapshots[slug] = sample
    SNAPSHOTS.write_text(json.dumps(snapshots, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Generated", list(snapshots.keys()))


if __name__ == "__main__":
    main()
