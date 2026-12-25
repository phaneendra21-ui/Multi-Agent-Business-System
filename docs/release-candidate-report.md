# Stratwise Release Candidate & Phases 12–16 Acceptance Report

## Release Readiness Classification

**`READY FOR CONTROLLED LOCAL USE`**

- **Why `READY FOR CONTROLLED LOCAL USE` (and not `READY FOR PRIVATE PILOT` or general public hosting without infrastructure changes):**
  - Core product journeys, cookie-session authentication, CSRF checks, per-user ownership isolation, seven-agent LangGraph synthesis, deterministic financials/runway/sensitivity, TAM/SAM/SOM sizing, competitor intelligence, persistent Chat, Reports management, PDF/DOCX exports, intelligence refresh snapshots, execution tracking, SQLite WAL/`PRAGMA foreign_keys=ON`, and per-user AI rate limiting are implemented and verified end-to-end.
  - Current defaults target local loopback development (`COOKIE_SECURE=false`, `ALLOW_REGISTRATION=true`, SQLite single-instance storage, in-memory sliding-window rate limiter, and empty `SESSION_SECRET` unless set in `.env`). Deploying to a private remote pilot requires HTTPS, `COOKIE_SECURE=true`, random `SESSION_SECRET`, `ALLOW_REGISTRATION=false` after user provisioning, and multi-replica scaling requires PostgreSQL plus shared Redis state (see [deployment-readiness.md](deployment-readiness.md)).

---

## Summary of Phases 12–16 Changes

### Phase 12 — Real-World Validation, DB Audit & Live Provider Hardening
- Verified idempotent SQLite startup migrations and reversible legacy claim/unclaim workflows (`POST /api/auth/legacy/claim`, `POST /api/auth/legacy/unclaim`) on isolated temporary copies of `business_strategy.db`.
- Fixed two real live-provider defects surfaced during end-to-end Gemini + Tavily validation:
  1. Increased Gemini JSON output budget (`max_output_tokens=4096` in `backend/app/services/gemini_client.py`) and truncated prompt source excerpts (`500` chars across `<=6` sources while preserving full metadata on returned outputs in `backend/app/agents.py`) to eliminate truncated `competitor` JSON strings.
  2. Guarded `_synthesize` in `backend/app/agents.py` (`x.get("risk")` / dict normalization) and tightened risk schema instructions so missing risk keys never raise `KeyError`.
- Preserved `backend/business_strategy.db` completely untouched (`68` businesses, `60` analyses, `65` reports, `0` pre-existing chat rows). Observed repeated/QA candidate titles (`Channel Comparison` x18, `Edited business record` x17, `Workflow Venture` x9, `CampusCart` x3, plus single `QA`/`Test` records) remain untouched until user-reviewed.

### Phase 13 — Usability & Experience Refinement
- `frontend/src/App.tsx`:
  - Preserved `#chat` workspace routing across browser reloads and cleared `#chat` cleanly when navigating elsewhere.
  - Added `.section-jump-bar` anchor links inside `AnalysisView` (`#sec-sizing`, `#sec-finance`, `#sec-evidence`, `#sec-agents`, `#sec-roadmap`, `#sec-tracking`, `#sec-review`).
  - Enhanced running/queued analysis banner with elapsed guidance and explicit `Refresh status` trigger.
- `frontend/src/ReportsPage.tsx`: Added 200ms debounced search input (`debouncedQ`) to avoid flooding `/api/reports` on rapid typing.
- `frontend/src/ExecutionAndRefreshPanel.tsx`: Added dirty-row tracking (`dirtyTaskIds`) surfacing an `Unsaved changes` pill per modified milestone until persisted.
- `frontend/src/style.css`: Added responsive jump-bar, execution tag, and `<=760px` layout styles.

### Phase 14 — Intelligence Depth & Decision Traceability
- `backend/app/services/research_provider.py`: Added `source_domain`, explicit `recency_status` (`recent_within_730_days`, `dated_over_730_days`, or `publication_date_unavailable` when upstream omits a date), and `claim_provenance` (`"Retrieved web snippet (unverified third-party source)"`).
- `backend/app/agents.py` + `backend/app/services/sample_snapshots.json`: Added `_decision_drivers` (`decision_drivers`: `financial_basis`, `most_sensitive_lever`, `risk_basis`, `evidence_basis`), enriched deterministic financial rationale in `_synthesize`, and regenerated all 3 sample snapshots cleanly.
- `frontend/src/App.tsx` + `frontend/src/style.css`: Rendered traceable decision drivers in `.rationale-card` and source domain/recency/provenance metadata in `EvidencePanel`.
- Added regression coverage in `backend/tests/test_intelligence_depth.py`.

### Phase 15 — Security, Reliability & Operational Readiness
- `backend/app/database.py`: Added SQLite `timeout=15` and connection pragmas (`PRAGMA foreign_keys=ON`, `PRAGMA busy_timeout=15000`, `PRAGMA journal_mode=WAL`).
- `backend/app/observability.py` + `backend/app/config.py` + `backend/app/main.py` + `backend/app/chat_api.py` + `backend/app/tracking_api.py`:
  - Added `X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin` headers and safe timing logs.
  - Added startup configuration posture warnings (`log_startup_posture`).
  - Added bounded per-user AI/research rate limiting (`AI_RATE_LIMIT_ENABLED`, `AI_RATE_LIMIT_PER_MINUTE`) across live Gemini analyses, follow-ups, live chat messages, and Tavily intelligence refresh.
- Documented deployment trade-offs, security settings, and verified SQLite online backup/restore commands in [deployment-readiness.md](deployment-readiness.md).
- Added verification in `backend/tests/test_security_reliability.py`.

### Phase 16 — Release Candidate Documentation & Verification
- Updated root [README.md](../README.md) with current features, authentication/legacy-claim rules, verification commands, and honest limitations.
- Added presenter-ready [demo-script.md](demo-script.md).
- Verified browser E2E journeys (`E2E-01` through `E2E-06`) in headless Chrome via CDP against an isolated copy of `business_strategy.db` (zero console, runtime, or HTTP `>= 400` errors; real PDF & DOCX downloads verified).

---

## Remaining Limitations & Prerequisites for Public/Pilot Rollout

1. Live Gemini & Tavily behavior depends on valid external API keys, provider uptime, and billing/quota; live checks were run selectively during Phase 12 stabilization (`task-534`), while offline `pytest` mocks external HTTP calls to avoid exhausting quota.
2. In-memory login and AI rate-limit buckets are per-process and reset on restart; multi-worker deployments require external shared state (e.g., Redis) and PostgreSQL instead of local SQLite.
3. No paid or third-party auth/email/storage providers were added; password reset remains authenticated Password Change inside Account Settings.
