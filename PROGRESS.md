# Stratwise — Technical Summary & Module Status

**Project:** Stratwise — Intelligent Business Strategy & Decision Support Platform  
**Scope:** Individual Master of Computer Applications (MCA) Capstone Project  
**Status:** Feature-complete and verified locally (not publicly deployed)

## Architecture Highlights
- **Seven-Agent LangGraph Workflow (`backend/app/agents.py`):** `START -> intake -> {market, competitor, technology, finance, risk} -> strategy -> END` with parallel specialist fan-out, selective scenario re-execution (`reused` agents), and explicit `RECONSIDER` safeguards when any specialist fails.
- **Strict Separation of AI & Calculations:** Financial modeling (`Decimal` unit economics, break-even, ROI, payback, capital breakdown, 12-month cash runway, sensitivity) and market sizing (`TAM/SAM/SOM`) execute deterministically in Python — never inside LLM prompts.
- **Security & Data Isolation:** Scrypt password hashing, HttpOnly cookie sessions (`stratwise_session`), `X-CSRF-Token` validation on state-changing routes, login/AI rate limiting, audit events, and owner scoping across all 31 SQLAlchemy ORM tables.
- **Safe Data Ingestion:** Pure-Python stdlib CSV and safe `zipfile`/`xml.etree` OOXML `.xlsx` parser (formulas and macros ignored as untrusted data) with validation, duplicate detection, commit, and rollback.
- **Database Portability:** Local SQLite (WAL mode) by default; `backend/app/database.py` normalizes `postgres://` / `postgresql://` URLs to `postgresql+psycopg://` for hosted PostgreSQL deployments, with SQLite-only additive migrations guarded by `if is_sqlite:`.

## Module Status Summary
| Module / Phase | Scope | Status |
|---|---|---|
| **Core Workflow** | 7-agent LangGraph pipeline, deterministic finance & `TAM/SAM/SOM`, SWOT, roadmap, PDF/DOCX exports | Completed |
| **Auth & Isolation** | Scrypt auth, HttpOnly cookies, CSRF protection, rate limiting, audit events, account settings | Completed |
| **AI Chat Workspace** | General ideation & report-linked threads with optional Gemini streaming and honest missing-key state | Completed |
| **Business Portfolio** | Portfolio CRUD, metadata editing, search/filter/archive/restore, `409` dependent-record delete guard | Completed |
| **Market Watch** | Competitors, channel-separated pricing, market signals, opportunities, Tavily refresh snapshots | Completed |
| **Data Studio** | Safe CSV & `.xlsx` upload, preview, sheet selection, column mapping, dedup, commit & rollback | Completed |
| **Forecasting** | Chronological holdout validation (`naive`, `seasonal_naive`, `moving_average_3`, `SES`, `holt_linear`), `MAE`/`RMSE`, saved `ForecastRun` history | Completed |
| **Network Hub** | Relationship management, explicit verification states (`unverified`, `pending_verification`, `verified`, `rejected`), links to analyses & signals | Completed |
| **Insights, KPIs & Revenue** | Manual/synced insights, KPI entries, revenue streams/actuals, separate runway & sensitivity model | Completed |
| **Pipeline, Assets & Action Center** | Kanban/Table pipeline with stage history, validated file assets (incl. JPEG magic bytes), milestone tracking | Completed |
| **Demo Library & Seeder** | Offline bundled snapshots (`CampusCart`, `LearnLoop AI`, `TerraForm Pack`) + isolated `seed_mca_demo_db.py` | Completed |
| **Deployment Assets** | `backend/Dockerfile`, `frontend/Dockerfile`, `nginx.conf.template`, `railway.json`, Windows `.bat` launcher | Prepared (not deployed) |

## Known Limitations & Future Improvements
- **Single-instance defaults:** In-memory rate limits and SQLite WAL assume a single-instance deployment; horizontal scaling requires PostgreSQL and shared Redis state.
- **External API dependency:** Live Gemini synthesis/chat and Tavily search require valid API keys, quota, and network connectivity; web snippets are labeled as unverified third-party sources.
- **Frontend bundle size:** Main Vite JS chunk is ~1.02 MB raw (~280 kB gzip); route-level code splitting can reduce initial load.
- **Dependency security scanning:** Run `pip-audit` and `npm audit` in CI/release environments with internet access prior to any public hosting.
