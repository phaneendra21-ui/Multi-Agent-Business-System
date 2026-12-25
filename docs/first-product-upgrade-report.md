
# First product intelligence upgrade

## Capability

Market sizing was selected because founders need a reproducible estimate of their reachable opportunity. The existing market agent provided directional findings and evidence snippets. The new model calculates annual TAM, SAM and SOM from a defined segment, geography, population, serviceable share, obtainable share and annual spend. It retains methodology, demand and entry notes, references and missing inputs. It does not infer market figures from model output.

The market agent supplies the result to strategy synthesis. Scenario comparisons retain original and revised values. Users can edit assumptions during intake or in a new scenario. Existing analyses remain unchanged. Retrieved candidates can be attached as references, with an explicit warning that matching URLs do not verify claims.

## Changes

- Backend schema and SQLite startup migration add nullable market assumptions. Existing records are retained.
- The market calculation uses Decimal arithmetic. Missing required inputs produce no values.
- Analysis creation accepts an optional request ID to deduplicate repeated submissions. A reused ID with different inputs is rejected.
- Gemini requests use bounded retries and respect retry-after delays up to 60 seconds. Longer delays stop the request.
- Workspace navigation, help and decision guidance now have working actions. The workspace menu provides local details and history, not account settings.
- Background refresh no longer reopens a previously selected analysis after navigation.
- Three bundled samples include illustrative market sizing. PDF and DOCX reports include the calculation and provenance.

## Provider findings

The previous saved live failures contain HTTP 429 with RESOURCE_EXHAUSTED and HTTP 503 with unavailable responses. The stored information does not establish whether the 429 was a daily quota or a short-term rate limit. There is no evidence here that a model configuration error caused those failures. No new live request was made in this phase because availability and quota were not established. Retry behavior was tested with simulated provider responses.

## Verification in this phase

- Backend pytest — 39 passed, 0 failed. An initial collection failure from a file encoding issue was corrected.
- Frontend production build — passed.
- Python compilation — passed.
- Local API health — passed after startup. Sample catalog returned three entries.
- Browser — opened all three sample sizing panels, edited grocery SOM, saved a scenario, completed quick intake in demo mode, asked a sizing follow-up, clicked PDF and DOCX, and checked workspace menu, help, history, search and decision guidance.
- API report generation — passed for PDF and DOCX. Browser download completion was not independently observed.
- Tests cover incomplete and invalid inputs, different industries, source matching, persistence, scenario comparisons, idempotent requests and retry behavior. The test suite includes offline sample checks.

## Prompt status

1. UI interactions — partially verified. Fixed workspace menu, help, decision guidance, search navigation and refresh navigation. A complete manual pass of every control remains outstanding.
2. Login and registration — not implemented.
3. Account profile and password settings — not implemented. The workspace menu contains local workspace information only.
4. Individual user ownership and isolation — not implemented.
5. Analysis workflow — implemented fixes for repeated submission, failed-input editing and navigation. Offline workflow verified.
6. Market opportunity intelligence — implemented and tested within the stated assumptions.
7. Advanced competitive intelligence — existing baseline remains. Further structured competitor records are pending.
8. Advanced financial planning — existing financial scenarios remain. Capital runway and sensitivity are pending.
9. Continuous intelligence and execution tracking — pending.
10. Product-wide release verification — partial. Live provider success, account features and exhaustive UI coverage remain unverified.

## Limitations and next capability

Market size is an annual scenario estimate, not measured demand or a revenue forecast. References require review. INR and a single annual period are supported. Live providers were not called in this phase.

The next ranked capability is financial sensitivity and capital runway. It has not been started in this phase.

The source checkpoint is Stratwise_checkpoint_pre_market_upgrade.zip. It excludes credentials, databases and installed dependencies.

## Changed files

- `README.md`
- `backend/app/agents.py`
- `backend/app/main.py`
- `backend/app/models.py`
- `backend/app/reports.py`
- `backend/app/schemas.py`
- `backend/app/services/contextual_answers.py`
- `backend/app/services/gemini_client.py`
- `backend/app/services/sample_snapshots.json`
- `backend/app/services/scenario_analysis.py`
- `backend/scripts/build_sample_snapshots.py`
- `docs/api-documentation.md`
- `docs/product-assessment.md`
- `frontend/src/App.tsx`
- `frontend/src/style.css`
- `backend/app/services/market_sizing.py (new)`
- `backend/tests/test_market_sizing.py (new)`
- `frontend/src/MarketSizing.tsx (new)`
- `docs/first-product-upgrade-report.md (new)`
