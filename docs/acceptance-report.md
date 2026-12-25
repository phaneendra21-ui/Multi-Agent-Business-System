# Stratwise acceptance report

## Scope and checkpoints

The existing React, FastAPI, LangGraph and SQLite architecture was retained. The product assessment was written before presentation changes. The source and documentation checkpoint is `Stratwise_checkpoint_pre_presentation.zip`. It excludes credentials, databases and installed dependencies. The workspace was not a Git repository.

The reference repository was inspected for its folder structure, graph, agents, retrieval, calculator, evaluation modules, interface and dependencies. Stratwise retains its own implementation.

## Delivery status

| Area | Status | Notes |
| --- | --- | --- |
| Seven agents and workflow | Implemented, offline tested | Intake, market, competitor, technology, finance, risk and strategy. Live final run did not complete. |
| API and persistence | Implemented, tested | Business, analysis, history, scenario, strategy, follow-up and report routes. |
| Presentation library | Implemented, tested | Three distinct completed snapshots, available without external APIs. No sample database writes. |
| Quick idea intake | Implemented, browser checked | Recognizes explicit customer/location details and uses the existing intake and review flow. |
| Scenario and follow-up | Implemented, tested | Sample changes remain in browser memory until reload. Actual analysis history is persisted. |
| PDF and DOCX | API tested | Both formats generated for all samples. Demo labels and scenario comparisons checked in DOCX. Browser download completion was not confirmed. |
| Product assessment | Complete | See [assessment and ranked roadmap](product-assessment.md). Market sizing, capital runway and execution tracking are proposed future work. |
| Live integration | Partially verified | Final live workflow reached the providers but failed on external rate limits and service errors. |

## Executed checks

- Backend pytest suite — **29 passed**, 0 failed.
- Frontend production build — **passed**.
- Python compilation of application, scripts and tests — **passed**.
- Browser — opened all three samples and checked navigation. Exercised grocery scenario, strategy comparison and contextual follow-up. Checked quick input and its streamlined intake.
- API tests — checked all three samples with external calls disabled, seven completed agents, financial outputs, distinct findings, scenarios, follow-ups, PDF/DOCX signatures, demo labeling and unchanged database counts for sample activity.
- Live workflow — **failed**. The final attempt returned HTTP 429 for market and HTTP 503 for risk and technology. Intake, competitor, finance and strategy completed. The workflow correctly retained a failed overall status. Earlier quick-input attempts also encountered provider errors.

## Remaining limitations

Live completion depends on provider availability and quota. Bounded retries are in place, but cannot guarantee service availability. A successful complete live run on this revision remains unverified. Do not present the failed live run as a completed decision.

Sample research and financial figures are illustrative and are labeled as demo data. Real search snippets still require review. Forecasts assume constant monthly inputs and omit tax and financing. Authentication and multi-user controls are outside the current local application. The earlier requested credential exposure audit was not independently performed in this acceptance pass.

## Run and demonstrate

Follow [README](../README.md) for a fresh Windows installation. Start the backend and frontend, open the dashboard, and select one of the three presentation samples. Explore the agents, change an assumption, compare a strategy, ask a question and export a report. The sample requires the local backend and no external API credentials.
