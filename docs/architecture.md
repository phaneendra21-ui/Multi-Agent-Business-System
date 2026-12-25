# Architecture

## Design

The application separates the React presentation layer from the Python API and analysis workflow. The frontend communicates over HTTP and never receives the Gemini credential. FastAPI validates requests, schedules analysis in a bounded thread pool, and stores workflow state/results in SQLite through SQLAlchemy.

## Research boundary

The market findings pass through a `ResearchProvider` interface. Tavily results retain title, URL, snippet/context, provider score, retrieval timestamp and provider publication date when available. The ordinal evidence rubric labels source quality using source availability, provider relevance score >= 0.5 and publication dates within 730 days. Missing dates are not treated as recent. URLs returned from Tavily are not claimed as independently verified. Gemini interpretations are shown separately from retrieved sources. Demo hypotheses have no live sources and are not scored.

## LangGraph flow

`START → intake → {market, competitor, technology, finance, risk} → strategy → END`

The five middle agents execute in parallel after intake. The shared state uses merge reducers for concurrent output and status updates. Strategy waits for the specialist fan-in and synthesizes the evidence, uncertainties, SWOT, priorities, a decision and an implementation roadmap. Each node reports completed or failed status. Demo mode is deterministic. Gemini mode invokes one cached client with agent-specific instructions and validates required response fields. A follow-up interface answers questions from the saved analysis/scenario context and cannot claim agents were rerun.

Financial calculations run in Python using `Decimal`, not model arithmetic. Structured user inputs drive three demand cases, revenue, gross/net profit, break-even, annual ROI, payback and a 12-month cash-flow projection. Missing inputs suppress financial estimates. The forecast states constant-demand/cost assumptions and excludes taxes, financing, inflation and growth.

What-if and strategy comparisons are saved as `Scenario` records with a `kind` and optional label. Nested changed assumptions map to affected specialists; the LangGraph state begins with the original outputs and marks unaffected agents `reused`. Changed agents and strategy run against the revised profile. Scenario results preserve those reused outputs, new outputs, execution statuses and a recommendation/metric comparison. An analysis stores its original business profile in `result.business_snapshot`, so a later Business CRUD update cannot rewrite historical analysis context.

## Persistence

`Business` owns `Analysis` rows and JSON structured assumptions. Each analysis owns `AgentExecution` records and an immutable profile snapshot in its JSON result. `Scenario` stores each revised profile, kind/label, changed fields, affected agents and its independent result/status map. `FollowupTurn` stores analysis/scenario-linked questions and answers. `Report` stores generated format metadata. Additive startup migrations add new JSON/kind/label columns to existing SQLite databases without overwriting records.

## Reference review

The reference repository organizes agents, app graph/state/model client, tools, retrieval components, evaluation modules and a Streamlit UI. Its workflow runs research, technology and finance in sequence, optionally routes through a retry agent, and synthesizes a final report. Its finance logic calculates contribution margin, break-even, ROI and payback; README describes domain-aware market and regulatory retrieval. This application uses those high-level patterns as guidance but implements a distinct FastAPI/React/SQLite system and explicitly avoids fabricating source citations.

## Security boundaries

`GEMINI_API_KEY` is a backend environment variable. CORS origins are configurable with `FRONTEND_ORIGINS`. Input lengths and budget constraints are validated through Pydantic. Reports are generated for existing completed analysis IDs only.

## Presentation samples

The dashboard opens three bundled snapshots through the sample API. These snapshots contain illustrative assumptions and findings, with no live research claims. Sample scenario calculations and follow-ups run locally and do not write to SQLite. Browser state holds edits until reload. PDF and DOCX exports include the demo label. Quick input pre-fills the existing intake and routes through the normal analysis workflow.
