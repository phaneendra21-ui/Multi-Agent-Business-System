# Stratwise product assessment

## Current capabilities

The React workspace supports guided and form intake, analysis history, reports and contextual questions. LangGraph runs intake, five parallel specialists and strategy synthesis. SQLite stores snapshots, executions, scenarios, follow-ups and report records. Financial cases use structured inputs and deterministic calculations. Scenario and strategy runs retain the original and reuse unaffected outputs. Roadmaps contain planning estimates and indicators. Tavily retrieves web snippets and metadata when configured. Gemini interprets findings in live mode. Neither service establishes market size, verifies source claims or measures real outcomes. Demo findings are illustrative.

The existing experience has no durable execution tracking, formal market sizing model, structured competitor price history or automated monitoring. Financial cases assume constant monthly inputs and omit working capital, taxes and financing. Strategy comparison is already available and should remain the foundation for further work.

## Product comparisons

Crunchbase describes competitor maps and explanations based on product and geographic overlap in its [market intelligence guide](https://support.crunchbase.com/hc/en-us/articles/47256074598291-What-is-Market-Intelligence). Its proprietary coverage cannot be reproduced by web search alone. Similarweb documents [traffic share](https://support.similarweb.com/hc/en-us/articles/115000070045-Traffic-Share) and [data methodology](https://support.similarweb.com/hc/en-us/articles/360001631538-Similarweb-Data-Methodology). Digital traffic is useful for online competitors but cannot establish offline sales. LivePlan describes [financial scenarios](https://www.liveplan.com/features/financial-forecasts-and-scenarios) and [actuals imports](https://www.liveplan.com/features/easy-financials). Stratwise already compares assumptions and could connect actual results to decisions. These are vendor descriptions, not independent evaluations of performance or customer satisfaction.

## Ranked roadmap

| Priority | Capability | User value and current gap | Complexity |
| --- | --- | --- | --- |
| 1 | Market sizing with evidence | Estimate a reachable segment using explicit counts and assumptions. Current search snippets do not establish a market size. | Medium |
| 2 | Financial sensitivity and capital runway | Identify the assumptions that drive cash needs. Current cases hold monthly inputs constant. | Medium |
| 3 | Execution tracking and reassessment | Record owners, due dates and actual results against roadmap milestones. Current roadmaps are static. | Medium |
| 4 | Competitor comparison records | Compare sourced products, prices and dates. Current competitor findings are narrative. | Medium |
| 5 | Scheduled intelligence refresh | Detect changed evidence and request review. Current analyses refresh only when users initiate a run. | High |
| 6 | Portfolio views and opportunity discovery | Compare ventures with common criteria. Cross-business comparability and discovery coverage are uncertain. | High |

## Recommended sequence

1. **Market sizing with evidence.** Start with a user-entered population, eligible share and annual spend. Calculate the addressable and reachable amounts with units, geography, period and provenance. The [World Bank indicators API](https://datahelpdesk.worldbank.org/knowledgebase/articles/889392) offers free country series, but country population cannot establish local customer demand. Let users supply local counts and ranges. Store inputs and source dates with the analysis snapshot. Use Gemini to explain assumptions and Tavily to find candidate sources for review. Avoid assigning a market size when inputs are missing. Public data is free to access subject to its terms, and source coverage needs review.
2. **Financial sensitivity and capital runway.** Extend the existing Decimal model with monthly demand and cost inputs, cash balances and a one-variable sensitivity table. Show the cash shortfall and the assumptions behind it. Store versioned inputs and reuse scenario history. This requires user estimates and deterministic calculations, with no additional paid API required. Tax and financing treatment require explicit assumptions and review.
3. **Execution tracking and reassessment.** Persist milestone owners, due dates, measures and actual values against the existing roadmap. Show deviations and let users initiate a new scenario with the updated assumptions. Preserve the original decision. Add a compact progress area within the analysis workspace. No model is required for status calculations. Adoption depends on owners updating records.

Together these capabilities connect a reachable market estimate to cash requirements and then to measurable actions. Each can reuse the existing analysis and scenario records. Prioritize them after the presentation experience is verified.

## Further options and limits

- Structured competitor records should capture the offer, price basis, geography, observation date and source. Prices may be unavailable or change frequently. Begin with user-reviewed entries and optional search. Avoid unlicensed bulk data.
- Monitoring should begin with manual refresh and explicit changes in source metadata. Scheduled checks introduce recurring API costs, job operation and false alerts. Estimate request volume before enabling a schedule.
- Funding readiness can reuse cash runway and a checklist of user-supplied evidence. It cannot predict investor acceptance. Business model comparison can reuse existing strategy scenarios with consistent assumptions.
- Portfolio comparison needs comparable units and permissions for each business. Opportunity discovery needs a defined industry and reliable data coverage. Both can wait until the core workflow is used repeatedly.
- Avoid building proprietary market databases, automated investment rankings or a new agent for every calculation. Paid providers and model calls introduce ongoing costs. Gemini and Tavily usage depends on current provider pricing and account limits. No new paid dependency is required for the first three capabilities.

## Reference architecture

The [reference repository](https://github.com/Vritika22Mandapaka/Multi_Agent_Business_System) describes LangGraph orchestration, domain routing, market and regulatory retrieval, a calculator and a Streamlit interface. Stratwise retains its own React and FastAPI architecture, separate specialists, SQLite history and deterministic finance. It does not currently include the reference project’s curated regulatory retrieval or a dedicated consistency evaluation layer. Any future regulatory content needs jurisdiction, date and expert review.

## Feasibility and operating costs

| Capability | Data and implementation | Dependencies and risks |
| --- | --- | --- |
| Market sizing | User-reviewed population, eligibility and spend with units, dates and sources. Calculate ranges in Python and store versioned inputs. | Public country data may not match the target segment. Tavily can locate sources and Gemini can explain assumptions. Neither validates demand. Medium complexity. |
| Capital runway | Monthly cash, collection timing, costs and starting funds. Extend Decimal calculations and persist assumptions with scenarios. | User estimates and working-capital timing drive results. No external API needed for calculations. Medium complexity. |
| Execution tracking | Milestone owners, dates, targets and actuals in new SQLite records linked to the original roadmap. Calculate progress locally. | Requires regular updates and clear responsibility. Gemini is optional for summaries. Medium complexity. |
| Competitor records | Store reviewed offers, prices, geography, dates and source references. | Search coverage is uneven and prices change. Medium complexity. |
| Scheduled monitoring | Persist search definitions, results and reviewable changes. Start with manual refresh. | Recurring search credits, scheduling and false alerts. High complexity. |
| Portfolio comparison | Normalize units and assumptions across ventures and record coverage. | Comparability and access requirements need clarification. High complexity. |

Gemini usage depends on model, input and output tokens, tier and retries. Google publishes [current pricing](https://ai.google.dev/gemini-api/docs/pricing). Tavily charges search credits according to the request and plan. See [Tavily pricing](https://www.tavily.com/pricing) and [billing guidance](https://help.tavily.com/articles/8298987937-billing-credits-usage-limits). Estimate usage from actual request counts before enabling scheduled monitoring. No new paid service is needed for the first three proposals.

## Implementation status

Market sizing with evidence is now implemented in the market agent and analysis workspace. It uses explicit user inputs and deterministic annual INR calculations. Retrieved source candidates remain separate from claims. Capital runway and execution tracking remain future roadmap items.

> *Update:* Subsequent phases implemented deterministic capital requirements, 12-month cash runway, sensitivity analysis, structured competitor tracking, Data Studio imports, forecasting, and execution milestone tracking.
