# Stratwise

**Intelligent Business Strategy & Decision Support Platform powered by a seven-agent AI architecture.**

Stratwise is a full-stack **business strategy and decision-support platform** built as an individual **Master of Computer Applications (MCA)** project. It combines a **seven-agent LangGraph workflow**, a **FastAPI** backend, deterministic Python financial modeling, a **React + TypeScript** dashboard, SQLite/PostgreSQL persistence, cookie-session authentication, and downloadable PDF/DOCX reports.

It runs **out of the box in offline Demo Mode** with no API keys required, and supports optional **Google Gemini** synthesis/chat and **Tavily** live web research when configured.

> **Project status:** Completed MCA capstone application verified locally (automated tests, production frontend build, and browser walkthrough). It is **not** a commercially deployed SaaS product; optional Docker and Railway deployment manifests are included for self-hosting.

---

## Table of Contents

- [Problem & Purpose](#problem--purpose)
- [Why a Multi-Agent Architecture?](#why-a-multi-agent-architecture)
- [The Seven AI Agents](#the-seven-ai-agents)
- [Application Screenshots](#application-screenshots)
- [Core Features](#core-features)
- [Architecture](#architecture)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Local Installation & Setup](#local-installation--setup)
- [Configuring Gemini & Tavily API Keys Securely](#configuring-gemini--tavily-api-keys-securely)
- [Running the Application & Demo Mode](#running-the-application--demo-mode)
- [Testing & Verification](#testing--verification)
- [Known Limitations](#known-limitations)
- [Documentation](#documentation)

---

## Problem & Purpose

Early-stage founders, students, and analysts often evaluate business ideas with disconnected spreadsheets, ad-hoc web searches, and single-prompt AI chats that blur **facts, assumptions, and guesses**. Common failure modes include:

- Hallucinated citations or invented market numbers with no provenance labels.
- LLM arithmetic errors in unit economics, break-even, and cash runway.
- Lost historical context when testing "what-if" changes to pricing, demand, or costs.
- No clear link between strategic recommendations, risks, and execution tracking.

**Stratwise** addresses this by separating concerns across specialized agents, deterministic Python calculations, explicit data provenance labels (`Calculated`, `Research-Backed`, `Demo Hypothesis`, `Not Available`), owner-isolated persistence, and versioned scenario comparisons.

---

## Why a Multi-Agent Architecture?

Rather than asking a single monolithic prompt to analyze an entire business, Stratwise uses **LangGraph** (`StateGraph`) to orchestrate a structured workflow:

1. **Parallel Specialist Execution:** After `intake` normalizes the business profile, five independent specialist nodes (`market`, `competitor`, `technology`, `finance`, `risk`) execute concurrently via fan-out/fan-in before `strategy` synthesizes the result.
2. **Modular Prompts & Deterministic Separation:** Financial math runs strictly in Python using `Decimal` inside the `finance` agent — the LLM never computes break-even, ROI, or cash runway.
3. **Selective Scenario Re-Execution:** When a user changes an assumption (e.g., unit price or fixed costs) in a what-if scenario, unaffected agents are marked `reused` and only impacted specialists plus `strategy` re-run against the revised profile.
4. **Fault Isolation & Honest Safeguards:** If any specialist fails, `strategy` records the failed agent(s) and restricts the recommendation to **`RECONSIDER`** rather than silently presenting incomplete output as confident advice.
5. **Traceability:** Every agent's output, status (`completed`, `reused`, or `failed`), and error state is persisted independently so users can inspect how each conclusion was reached.

---

## The Seven AI Agents

All seven agents are implemented in [`backend/app/agents.py`](backend/app/agents.py) and wired in LangGraph as:

`START → intake → { market, competitor, technology, finance, risk } → strategy → END`

| # | Agent | Responsibility | Key Output / Safeguard |
|---|---|---|---|
| 1 | **`intake`** | Normalizes the user-supplied business idea, industry, location, target customers, objectives, and budget without adding unsupported facts. | Normalized profile + explicit `information_gaps`. |
| 2 | **`market`** | Evaluates market opportunity, demand challenges, and annual **TAM / SAM / SOM** sizing (`calculate_market_size`). Integrates optional Tavily web snippets via `ResearchProvider`. | Opportunities, challenges, `market_sizing`, source URLs, and recency/evidence classification. No invented statistics or citations. |
| 3 | **`competitor`** | Maps direct competitors, indirect competitors, and substitutes using retrieved sources (or labeled illustrative categories in Demo Mode). | Competitor matrix, differentiation, underserved needs, positioning options. Only names competitors present in supplied sources. |
| 4 | **`technology`** | Evaluates technical feasibility, operational/compliance requirements, complexity, dependencies, and implementation risks. | Feasibility verdict, requirements checklist, dependencies, planning timeline notes. |
| 5 | **`finance`** | Runs deterministic unit-economics modeling in Python (`Decimal`, [`financial_analysis.py`](backend/app/services/financial_analysis.py)). Never guesses missing values. | Downside/expected/upside scenarios, contribution margin, break-even, ROI, payback, capital breakdown, 12-month cash runway, and sensitivity ranking. |
| 6 | **`risk`** | Identifies operational, financial, market, and technology risks scored on a 1–5 likelihood × 1–5 impact matrix. | Risk register with severity (`1–25`), category, mitigation actions, and overall exposure note. |
| 7 | **`strategy`** | Fan-in synthesizer that combines all specialist findings into a transparent decision and implementation roadmap. | `PROCEED`, `PROCEED WITH CAUTION`, or `RECONSIDER`, traceable `decision_drivers`, SWOT, priorities, and phased roadmap. Forces `RECONSIDER` if any specialist fails. |

---

## Application Screenshots

All screenshots below were captured from the actual local Stratwise application using synthetic/demo data (`CampusCart (MCA Demo)` and `Burger Shop — RT Nagar`).

### 1. Workspace Overview & Command Center
Owner-scoped KPIs, analysis signals chart, recent decisions, and quick navigation across all workspace modules.

![Stratwise Workspace Overview](docs/screenshots/overview.png)

### 2. Executive Decision Summary
Final recommendation (`PROCEED WITH CAUTION`), explicit **DEMO** signal status (never disguised as a live score), data-state provenance legend, decision rationale, and traceable financial/sensitivity/risk drivers.

![Executive Decision Summary](docs/screenshots/analysis-summary.png)

### 3. Seven-Agent Workflow Outputs
Individual collapsible cards for each agent showing live completion status and provenance tags (`USER INPUT`, `RESEARCH (5)`, `RESEARCH (7)`, `DEMO HYPOTHESIS`).

![Seven-Agent Outputs](docs/screenshots/seven-agents.png)

### 4. What-If Scenario Reassessment
Side-by-side comparison preserving the original analysis unchanged while highlighting changed assumptions, affected agents that re-ran, and metric deltas (profit, break-even, cash runway).

![Scenario Reassessment Comparison](docs/screenshots/scenario-reassessment.png)

### 5. Market Watch & Statistical Forecasting
Competitive intelligence workspace with channel-separated pricing and chronological forecasting (`naive`, `seasonal_naive`, `moving_average_3`, `simple_exp_smoothing`, `holt_linear`) validated with `MAE` and `RMSE`.

![Market Watch and Forecasting](docs/screenshots/market-watch-forecasting.png)

### 6. Revenue, Unit Economics & Cash Runway
Separates recorded actuals from the deterministic assumption-based cash runway and sensitivity model.

![Revenue and Cash Runway](docs/screenshots/revenue-sensitivity.png)

### 7. Data Studio (Safe CSV & `.xlsx` Import)
Pure-Python CSV and OOXML `.xlsx` parser with preview, validation, cross-batch duplicate detection, column mapping, and import history. Formulas and macros are ignored as untrusted data.

![Data Studio Import Modal](docs/screenshots/data-studio.png)

### 8. AI Chat Workspace
General business ideation and report-linked threads, honestly surfacing missing API configuration (`Gemini API key missing`) instead of faking live AI responses.

![AI Chat Workspace](docs/screenshots/chat-workspace.png)

---

## Core Features

- **Authentication & Per-User Isolation:** Scrypt password hashing, HttpOnly cookie sessions (`stratwise_session`), CSRF validation (`X-CSRF-Token`), login rate limiting, audit events, profile/password management, and strict owner scoping across all 31 SQLAlchemy tables.
- **TAM / SAM / SOM Market Sizing:** Transparent annual INR calculation (`TAM = population × annual_spend`, `SAM`, `SOM`) driven by explicit user inputs and optional references.
- **Deterministic Financial Engine:** `Decimal`-based downside/expected/upside scenarios, pre-launch vs. operating capital needs, 12-month cash runway & depletion month tracking, and ±10%/±20% sensitivity analysis.
- **Market Watch & Intelligence Refresh:** Competitor profiles, channel-separated price observations (`In-store`, `Zomato`, `Swiggy`, etc.), market signals, opportunities, URL deduplication, `recency_status` classification, and optional dated Tavily snapshots with URL diffs.
- **Data Studio:** Pure-Python CSV and safe OOXML `.xlsx` ingestion (formulas ignored) with preview, sheet selection, column mapping, duplicate detection, commit, and rollback.
- **Statistical Forecasting:** Chronological holdout validation across five lightweight forecasting baselines with `MAE`/`RMSE`, residual bands, strict `insufficient_data` guard (<6 points), and persisted `ForecastRun` history.
- **Growth, Operations & Governance Modules:** Network relationship hub (with explicit verification workflow), Insights, Performance KPIs, Revenue streams & actuals, Kanban/Table Pipeline, validated file Assets, Action Center milestones, and Security audit log.
- **Reports, History & Exports:** Search/filter/sort/archive/restore, server-side pagination, cascade-safe `409` delete protection, and downloadable PDF (ReportLab) & DOCX (`python-docx`) executive reports.
- **Offline Demo Library:** Three bundled snapshots (`CampusCart`, `LearnLoop AI`, `TerraForm Pack`) in `backend/app/services/sample_snapshots.json`, clearly labeled **DEMO DATA**.

---

## Architecture

```mermaid
flowchart TB
    subgraph Client["Frontend — React + TypeScript + Vite"]
        UI["Dashboard, 14 Modules, Charts & Chat UI"]
    end

    subgraph Server["Backend — FastAPI + Python 3.11+"]
        AUTH["Auth, HttpOnly Cookies, CSRF & Audit"]
        ROUTES["REST Routers (businesses, market, data_studio, chat, growth, ops, tracking)"]
        GRAPH["LangGraph 7-Agent Workflow (intake → 5 parallel specialists → strategy)"]
        CALC["Deterministic Python Engines (Decimal finance, TAM/SAM/SOM, forecasting)"]
        DOCS["PDF / DOCX Reports & Pure-Python CSV/XLSX Parser"]
    end

    subgraph Data["Persistence & External Services"]
        DB[("SQLite (local) / PostgreSQL (hosted)")]
        FS[("File Storage (assets & imports)")]
        GEM["Google Gemini API (optional)"]
        TAV["Tavily Search API (optional)"]
    end

    UI -->|"HTTP + Cookie + X-CSRF-Token"| AUTH
    AUTH --> ROUTES
    ROUTES --> GRAPH
    ROUTES --> CALC
    ROUTES --> DOCS
    GRAPH --> CALC
    ROUTES --> DB
    DOCS --> FS
    GRAPH -.->|"Optional live mode"| GEM
    GRAPH -.->|"Optional live search"| TAV
```

**Design highlights:**
- **Backend-only secret boundary:** `GEMINI_API_KEY`, `TAVILY_API_KEY`, and `SESSION_SECRET` never leave the backend or enter frontend bundles.
- **Additive schema initialization:** `Base.metadata.create_all()` creates all 31 tables automatically on a fresh SQLite or PostgreSQL database; SQLite-only additive migrations are guarded by `if is_sqlite:`.
- **Database URL normalization:** [`backend/app/database.py`](backend/app/database.py) automatically maps `postgres://` / `postgresql://` URLs to `postgresql+psycopg://` for SQLAlchemy 2 + `psycopg` v3.
- **Observability:** [`backend/app/observability.py`](backend/app/observability.py) adds `X-Request-ID`, basic security response headers (`nosniff`, `DENY`, `strict-origin-when-cross-origin`), secret scrubbing, startup posture warnings, and per-user AI rate limiting.

---

## Tech Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React, TypeScript, Vite, Recharts, Lucide Icons, Simple Icons, React Icons |
| **Backend** | Python 3.11+ (tested on 3.12), FastAPI, Uvicorn, Pydantic Settings, SQLAlchemy 2 |
| **Multi-Agent AI** | LangGraph (`StateGraph`), `google-genai` (optional Gemini), Tavily Search API (optional) |
| **Data & Documents** | ReportLab (PDF), `python-docx` (DOCX), stdlib `csv` + safe `zipfile`/`xml.etree` OOXML `.xlsx` parser |
| **Database** | SQLite (WAL mode, local default), PostgreSQL via `psycopg[binary]` v3 (optional hosted config) |
| **Testing** | `pytest`, `httpx` (isolated temporary SQLite DBs via `conftest.py`) |
| **Deployment Assets** | Docker (Python 3.12-slim + Node 22 / Nginx 1.27), Railway (`railway.json`), Windows `.bat`/PowerShell launcher |

---

## Project Structure

```text
Multi-Agent-Business-System/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app, startup checks, analyses & reports API
│   │   ├── agents.py            # 7-agent LangGraph workflow & synthesis logic
│   │   ├── auth.py              # Scrypt auth, cookie sessions, CSRF & login rate limit
│   │   ├── config.py            # Pydantic Settings (env loading)
│   │   ├── database.py          # SQLAlchemy engine & URL normalization
│   │   ├── models.py            # 31 ORM models
│   │   ├── schemas.py           # Request/response Pydantic schemas
│   │   ├── observability.py     # Request IDs, headers, secret redaction, AI rate limits
│   │   ├── reports.py           # PDF and DOCX report generators
│   │   ├── businesses_api.py    # Business portfolio CRUD & metadata routes
│   │   ├── chat_api.py          # Persistent AI chat & streaming routes
│   │   ├── data_studio_api.py   # CSV/XLSX preview, import, dedup & rollback routes
│   │   ├── growth_api.py        # Network, Insights, Performance & Revenue routes
│   │   ├── market_api.py        # Market Watch, competitors, signals & forecasting routes
│   │   ├── operations_api.py    # Pipeline, Assets & Action Center routes
│   │   ├── overview_api.py      # Command center overview summary routes
│   │   ├── tracking_api.py      # Execution tasks & intelligence refresh routes
│   │   └── services/            # Finance/sizing/forecast engines, Gemini/Tavily, demo snapshots
│   ├── scripts/
│   │   ├── build_sample_snapshots.py
│   │   ├── claim_legacy_records.py
│   │   └── seed_mca_demo_db.py  # Repeatable isolated CampusCart demo DB builder
│   ├── tests/                   # 19 pytest modules + conftest.py (isolated temp DBs)
│   ├── .env.example             # Safe backend environment template
│   ├── Dockerfile
│   ├── railway.json
│   └── requirements.txt
├── frontend/
│   ├── src/                     # React/TypeScript pages, components & themes
│   ├── .env.example             # Safe frontend environment template
│   ├── Dockerfile               # Multi-stage Node 22 → Nginx SPA container
│   ├── nginx.conf.template      # SPA fallback + security headers
│   ├── package.json
│   ├── package-lock.json
│   ├── railway.json
│   ├── tsconfig.json
│   └── vite.config.ts
├── docs/
│   ├── screenshots/             # Verified UI screenshots (demo/synthetic data)
│   ├── architecture.md
│   ├── api-documentation.md
│   ├── setup-guide.md
│   ├── demo-script.md
│   ├── deployment-readiness.md
│   └── ...                      # Project reports & assessments
├── launcher/
│   └── stratwise_launcher.ps1   # Local Windows start/stop/status helper
├── Start_Stratwise.bat          # One-click local start (Windows, after setup)
├── Stop_Stratwise.bat           # One-click local stop (Windows)
├── Stratwise_Status.bat         # Check backend/frontend health & logs (Windows)
├── RAILWAY_DEPLOYMENT_GUIDE.md
├── PRODUCTION_ENVIRONMENT_CHECKLIST.md
└── PROGRESS.md
```

---

## Local Installation & Setup

### Prerequisites
- **Python 3.11+** (tested with Python 3.12)
- **Node.js 20.19+ or 22.12+** with `npm`
- **Optional:** Google Gemini API key (`GEMINI_API_KEY`) and/or Tavily API key (`TAVILY_API_KEY`)

### 1. Clone the repository
```bash
git clone https://github.com/phaneendra21-ui/Multi-Agent-Business-System.git
cd Multi-Agent-Business-System
```

### 2. Backend setup

**Windows (PowerShell):**
```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

**macOS / Linux:**
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
```

### 3. Frontend setup
In a second terminal:
```bash
cd frontend
npm install
```

*(Optional: copy `frontend/.env.example` to `frontend/.env.local` if your API runs on a non-default origin. Leave `VITE_API_URL` empty for local development so Vite proxies `/api` to `http://127.0.0.1:8000`.)*

---

## Configuring Gemini & Tavily API Keys Securely

1. Keep all keys **strictly inside `backend/.env`** (or your host's secret manager) — **never** commit `.env`, paste keys into code, or put keys in `VITE_*` frontend variables.
2. `.gitignore` already excludes `.env` and `.env.*` (except `.env.example`).
3. To enable optional live integrations, edit `backend/.env`:
   - **Google Gemini (live AI synthesis & streaming chat):**
     ```dotenv
     GEMINI_API_KEY=<your-google-ai-studio-key>
     GEMINI_MODEL=gemini-3.5-flash-lite
     ```
   - **Tavily (live market & competitor web retrieval):**
     ```dotenv
     TAVILY_API_KEY=<your-tavily-api-key>
     ```
4. For any non-local/HTTPS deployment, generate a strong session secret instead of leaving it blank:
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(48))"
   ```
   See [PRODUCTION_ENVIRONMENT_CHECKLIST.md](PRODUCTION_ENVIRONMENT_CHECKLIST.md) for the full checklist.

### Local Demo Defaults vs. Required Production Changes

| Variable | Local Demo Default (`.env.example`) | Required for Public / HTTPS Production |
|---|---|---|
| `GEMINI_API_KEY` | empty (offline Demo Mode) | Your Gemini key (only if enabling live AI) |
| `TAVILY_API_KEY` | empty (offline Demo Mode) | Your Tavily key (only if enabling live web search) |
| `DATABASE_URL` | `sqlite:///./business_strategy.db` | Managed PostgreSQL URL (`postgresql://...`) |
| `SESSION_SECRET` | empty (SHA-256 fallback + startup warning) | **Strong random secret (48+ bytes)** for HMAC-SHA256 |
| `COOKIE_SECURE` | `false` (HTTP localhost) | **`true`** (mandatory behind HTTPS) |
| `FRONTEND_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Exact HTTPS frontend origin(s), no trailing slash, never `*` |
| `ALLOW_REGISTRATION` | `true` (local onboarding) | Set **`false`** after creating authorized owner account(s) |
| `STORAGE_DIR` | empty (defaults to `backend/storage`) | Persistent volume mount path (e.g. `/data/storage`) |
| `DEMO_MODE` | `true` | `false` for live-only, or `true` to keep demo runs available |

---

## Running the Application & Demo Mode

### Start locally (two terminals)

**Terminal 1 — FastAPI backend:**
```bash
cd backend
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
- Health probe: `http://127.0.0.1:8000/api/health`
- Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

**Terminal 2 — React + Vite frontend:**
```bash
cd frontend
npm run dev
```
Open `http://localhost:5173` and create a local account on the sign-in screen.

**Windows one-click launchers (optional, after setup):**
- `Start_Stratwise.bat` — starts both services, waits for health checks, opens browser.
- `Stratwise_Status.bat` — displays tracked PIDs, HTTP health, URLs, and log paths.
- `Stop_Stratwise.bat` — stops only launcher-managed Stratwise processes.

### How Demo Mode Works (No API Keys Needed)
With `backend/.env` copied straight from `.env.example` (`DEMO_MODE=true`, API keys empty):
- **Fresh database:** SQLite (`business_strategy.db`) and `backend/storage/` are created automatically on first startup.
- **Bundled Demo Library:** Explore `CampusCart`, `LearnLoop AI`, and `TerraForm Pack` offline from `backend/app/services/sample_snapshots.json` (labeled **DEMO DATA**).
- **Deterministic 7-agent runs:** Create any business profile and run analyses in `demo` mode with full Python financial modeling, TAM/SAM/SOM sizing, risks, roadmaps, scenario reassessment, and PDF/DOCX exports.
- **Honest live-feature boundaries:** Requesting live Gemini analysis, live AI chat, or Tavily refresh without keys returns explicit error/missing-key notices rather than silent fake responses.
- **Optional demo seed script:** Build an isolated CampusCart demo database (never touches `business_strategy.db`):
  ```bash
  cd backend
  python scripts/seed_mca_demo_db.py
  ```

---

## Testing & Verification

Automated backend tests use isolated temporary SQLite databases via `backend/tests/conftest.py` and never touch local user data.

```bash
# Backend compile check & test suite (from backend/)
python -m compileall -q app tests scripts
python -m pytest -q

# Frontend TypeScript check & production build (from frontend/)
npm run build
```

**Latest verification performed on this release copy (offline Demo Mode `.env`):**
- Backend `compileall`: passed (`app`, `tests`, `scripts`).
- Backend `pytest -q` (full suite including `tests/test_verdict_loss.py` loss-aware verdict & rationale hardening): **114 passed in 33.75s** (`0` failures).
- Live local HTTP verification (isolated temp SQLite DB, blank API keys): passed health, register/session/logout/login, overview, demo library, 7-agent profitable (`+90,000/mo` -> `PROCEED WITH CAUTION`), loss-making (`-35,000/mo` -> `RECONSIDER`), and break-even (`0/mo` -> `PROCEED WITH CAUTION`) runs, portfolio, insights/revenue/performance/forecasts, network summary, and valid PDF/DOCX exports.
- Demo seed script (`scripts/seed_mca_demo_db.py`): passed (all 7 agents `completed`, deterministic financials, `TAM/SAM/SOM`, 2 scenario reassessments).
- Frontend `tsc --noEmit` & `vite build`: passed in `1.72s` (largest JS bundle `index-Dk1jYu7j.js`: `1,021.09 kB` raw / `280.39 kB` gzip).
- Frontend dependency audit (`npm audit --omit=dev`): **0 vulnerabilities**.

*Not executed in this release check: live Gemini/Tavily API calls (no API keys in release `.env.example`), interactive browser UI re-check, fresh `pip install` / `npm ci`, Docker image builds, and `pip-audit` (`pip-audit` is not installed in the local Python virtual environment).*

---

## Docker & Railway Deployment

Stratwise includes container and Railway configuration files (`backend/Dockerfile`, `backend/railway.json`, `frontend/Dockerfile`, `frontend/nginx.conf.template`, `frontend/railway.json`). **It is not currently deployed publicly** — use these assets if you choose to self-host.

### Local Docker Build Overview
```bash
# Backend (FastAPI on port 8000)
cd backend
docker build -t stratwise-api .

# Frontend (multi-stage Node 22 build -> Nginx SPA on port 8080)
cd ../frontend
docker build --build-arg VITE_API_URL=http://localhost:8000 -t stratwise-web .
```

### Railway Cloud Deployment
1. Provision a **PostgreSQL** service on Railway (`DATABASE_URL` is normalized automatically to `postgresql+psycopg://`).
2. Create `stratwise-api` with root directory `backend`, mount a persistent Volume at `/data/storage`, and configure `STORAGE_DIR`, `SESSION_SECRET`, `COOKIE_SECURE=true`, `FRONTEND_ORIGINS`, `ALLOW_REGISTRATION`, and optional `GEMINI_API_KEY` / `TAVILY_API_KEY`.
3. Create `stratwise-web` with root directory `frontend` and set build variable `VITE_API_URL` to the backend HTTPS domain (no trailing slash).
4. See [RAILWAY_DEPLOYMENT_GUIDE.md](RAILWAY_DEPLOYMENT_GUIDE.md) and [PRODUCTION_ENVIRONMENT_CHECKLIST.md](PRODUCTION_ENVIRONMENT_CHECKLIST.md) for the complete step-by-step guide.

---

## Known Limitations

- **Academic / portfolio scope:** Individual MCA project built and verified locally; not deployed publicly or used commercially.
- **External API dependency:** Live AI synthesis, streaming chat, and web research require valid Gemini/Tavily keys, quota, and internet access. Web snippets from Tavily are third-party sources and are labeled as unverified.
- **Financial modeling scope:** Deterministic `INR` calculations depend on user-supplied inputs and exclude taxes, inflation, and financing schedules unless modeled.
- **Single-instance defaults:** In-memory AI/login rate limiting and SQLite WAL assume a single-instance deployment; multi-replica deployments require PostgreSQL and shared Redis state.
- **Production ops configuration required:** Hosted deployments require setting a strong `SESSION_SECRET`, enabling HTTPS with `COOKIE_SECURE=true`, restricting `FRONTEND_ORIGINS`, disabling public registration (`ALLOW_REGISTRATION=false`), and configuring automated backups.
- **Bundle size:** Main Vite JS chunk is ~`1,021 kB` raw (~`280 kB` gzip); route-level code splitting is a straightforward future improvement.

### Future Improvements
- Route-level code splitting in Vite to reduce the initial JavaScript bundle size.
- Redis-backed shared rate limiting and distributed caching for multi-replica hosting.
- Automated CI pipeline running `pytest`, `tsc`, `vite build`, `pip-audit`, and `npm audit`.
- Expanded live research provider adapters and multi-currency financial modeling.

---

## Documentation

- [Architecture Overview](docs/architecture.md)
- [API Documentation](docs/api-documentation.md)
- [Windows Setup Guide](docs/setup-guide.md)
- [5–7 Minute Demo Script](docs/demo-script.md)
- [Deployment Readiness, Security & Backup Guide](docs/deployment-readiness.md)
- [Railway Deployment Guide](RAILWAY_DEPLOYMENT_GUIDE.md)
- [Production Environment Checklist](PRODUCTION_ENVIRONMENT_CHECKLIST.md)
