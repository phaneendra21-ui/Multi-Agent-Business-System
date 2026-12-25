# API documentation

Open `/docs` while the backend runs for interactive OpenAPI documentation.

`POST /api/agents/{agent_name}/run?mode=demo` runs one named agent independently (`intake`, `market`, `competitor`, `technology`, `finance`, `risk`, or `strategy`). The request body is a business profile. Gemini mode requires the server key.

## Create and run an analysis

`POST /api/analyses` accepts either `business` (new profile) or `business_id` (saved profile) and `mode` (`demo` or `gemini`). Example:

```json
{
  "mode": "demo",
  "business": {
    "name": "CampusCart",
    "idea": "Scheduled grocery delivery for students near campus.",
    "industry": "Grocery",
    "location": "Pune, India",
    "target_customers": "University students",
    "startup_budget": 850000,
    "objectives": "Prove repeat demand and contribution margin",
    "timeline": "Six-month pilot",
    "context": "Start with one campus",
    "assumptions": {
      "price_per_unit": 120,
      "expected_units_per_month": 500,
      "downside_units_per_month": 250,
      "upside_units_per_month": 750,
      "fixed_monthly_costs": 20000,
      "variable_cost_per_unit": 60,
      "marketing_budget_monthly": 5000,
      "sales_channel": "Campus delivery",
      "operating_model": "Scheduled direct delivery"
    }
  }
}
```

The 202 response contains `id`, `status` and `mode`. Poll `/api/analyses/{id}/status`, then fetch `/api/analyses/{id}` when status is `completed`. Failures return a stored error field. The dashboard polls automatically.

## Guided intake

The New Analysis dialog offers a guided, question-by-question intake and a conventional form. The guided flow captures the business name, idea, industry, target customers, approximate budget (including an explicit unknown), location, objectives and available resources. It uses the same validated `BusinessIn` profile as the form and analysis endpoint. The user reviews and edits the complete profile before starting analysis.

## Follow-up questions and scenarios

`POST /api/analyses/{id}/followups` accepts `{"question":"Why is the recommendation cautious?"}` and stores a response grounded in the saved analysis. Optionally provide `scenario_id` to ask about a completed scenario. `GET /api/analyses/{id}/followups` returns the persisted conversation. Demo answers quote saved findings; Gemini answers use the server model with the saved profile/results and must not invent additional research or claim agent reruns.

`BusinessIn.assumptions` supports optional `price_per_unit`, expected/downside/upside monthly demand, fixed monthly costs, variable cost per unit, monthly marketing budget, sales channel and operating/delivery model. All numeric inputs are non-negative. Downside demand must be no greater than expected demand, and upside demand no lower than expected demand.

Financial outputs use deterministic calculations from structured user inputs. Required values are initial investment (`startup_budget`), price, expected/downside/upside demand, fixed and variable costs, and marketing budget. Missing values are returned in `missing_inputs`; no financial cases are invented. The 12-month cash-flow projection assumes constant monthly demand/pricing/costs and excludes tax, financing, inflation and growth.

`POST /api/analyses/{id}/scenarios` accepts a complete updated business profile under `business`. It saves the changed assumptions and affected specialist list, reruns only affected agents plus strategy, reuses unaffected saved outputs, and stores a separate result. Each result records whether the recommendation changed and compares saved market, financial and risk metrics. The original result and profile snapshot are unchanged.

`POST /api/analyses/{id}/strategies` accepts `{"label":"Online subscription","business":{...}}` and persists a labeled strategy alternative using the same saved comparison workflow. `GET /api/analyses/{id}/strategies` lists these alternatives. Poll `GET /api/scenarios/{scenario_id}` or list what-if and strategy records through `GET /api/analyses/{id}/scenarios`.

`GET /api/analyses/{id}/history` aggregates the original profile snapshot, original agent execution records, saved scenarios/strategy comparisons and recommendation changes, follow-up conversations and report download records.

## Business CRUD

Create and update requests use the same business shape. `GET /api/businesses` returns saved profiles. A missing ID returns HTTP 404. Deleting a business cascades to its analyses.

## Reports

PDF and DOCX reports include saved deterministic financial cases, source metadata/evidence assessments, roadmap and completed scenario comparisons. `GET /api/analyses/{id}/report` returns JSON report data. Download routes return attachment responses after completion; requesting them earlier returns HTTP 409.

## Presentation samples

`GET /api/samples` lists the bundled examples. `GET /api/samples/{slug}` returns a completed, illustrative analysis. These routes require the local backend and do not call external providers or create database records.

`POST /api/samples/{slug}/scenarios` accepts a business profile and a scenario kind. `POST /api/samples/{slug}/followups` answers a question using the sample context. `POST /api/samples/{slug}/report/pdf` and `POST /api/samples/{slug}/report/docx` export the sample. The report request can include a `scenarios` list. Sample changes are held in the browser session and do not modify the bundled analysis.

## Market sizing

Business profiles accept an optional `market_sizing` object with `segment`, `geography`, `population`, `serviceable_percent`, `obtainable_percent`, `annual_spend_inr`, `methodology`, `demand_evidence`, `entry_constraints` and `references`. Each reference names an input field and contains a title, optional URL, observed date and note.

The market agent returns `market_sizing` with status, inputs, missing inputs, annual INR values, formulas, references and any matching retrieved candidate URLs. Incomplete inputs produce no values. Source matches require human review. Scenario comparisons include original and revised TAM, SAM and SOM.

`POST /api/analyses` also accepts an optional UUID `request_id`. Reusing it with the same inputs returns the existing analysis. Reusing it with different inputs returns HTTP 409.
