# Stratwise — Railway Cloud Deployment Guide

Official platform: https://railway.com/  
Documentation: https://docs.railway.com/

> **Safety notice:** Nothing in this repository has been deployed publicly or billed to any account. Follow these steps inside your own Railway dashboard when you are ready to host Stratwise online. Never upload your local `backend/business_strategy.db`, `backend/.env`, or `backend/storage/` folder to GitHub or Railway.

---

## Architecture on Railway

| Service | Root Directory | Build / Runtime | Persistence |
|---|---|---|---|
| **PostgreSQL** | Railway managed plugin | PostgreSQL 16+ | Managed persistent disk + backups |
| **Backend (`stratwise-api`)** | `backend` | `backend/Dockerfile` (`uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}`) | Mount Railway **Volume** at `/data/storage` (`STORAGE_DIR=/data/storage`) |
| **Frontend (`stratwise-web`)** | `frontend` | `frontend/Dockerfile` (Node 22 build → Nginx static SPA on `${PORT:-8080}`) | Stateless |

Local development stays on **SQLite** (`sqlite:///./business_strategy.db`) automatically. Hosted PostgreSQL URLs (`postgres://` or `postgresql://`) are normalized automatically to `postgresql+psycopg://` inside `backend/app/database.py`, and SQLite-only startup migrations are skipped automatically when running on PostgreSQL.

---

## What Is Already Prepared vs. What You Do Manually

**Already prepared in the repository**
- `backend/Dockerfile`, `backend/.dockerignore`, `backend/railway.json`
- `frontend/Dockerfile`, `frontend/.dockerignore`, `frontend/nginx.conf.template`, `frontend/railway.json`
- `backend/requirements.txt` updated with `psycopg[binary]>=3.2,<4`
- `backend/app/database.py` PostgreSQL URL normalization + `pool_pre_ping=True`
- `backend/app/main.py` SQLite-only migrations guarded by `if is_sqlite:`
- `backend/app/config.py` & `data_import_service.py` supporting `STORAGE_DIR`
- Hardened `.gitignore` excluding `.env`, `*.db*`, `backend/storage/`, `launcher/runtime/`, `*.log`, `*.zip`

**Requires your explicit action**
- Pushing the repository to a **private** GitHub repo
- Creating the Railway project, PostgreSQL database, Volume, and two app services
- Entering real secret values (`GEMINI_API_KEY`, `TAVILY_API_KEY`, `SESSION_SECRET`) inside Railway Variables

---

## Step-by-Step Setup (18 Steps)

### 1. Create or sign in to Railway
Sign in at https://railway.com/ using GitHub. Review Railway's current pricing/hobby plan limits before adding services.

### 2. Connect GitHub
In Railway **Account Settings → Integrations**, authorize the GitHub App to access your **private** Stratwise repository only.

### 3. Prepare and push the Stratwise GitHub repository
Before pushing, confirm you are inside the repo root and **never commit** `.env`, `*.db`, `backend/storage/`, or `*.zip`:
```powershell
Set-Location <path-to-Stratwise-GitHub-Release>
git init
git status   # verify backend/.env, *.db, backend/storage/, *.zip are IGNORED
git add .
git commit -m "Prepare Stratwise for Railway deployment"
# Create a PRIVATE repo on GitHub, then:
git remote add origin https://github.com/<your-username>/<private-repo-name>.git
git branch -M main
git push -u origin main
```
*(If GitHub asks to sign in, use GitHub Desktop or `gh auth login`. Never make the repo public with personal records.)*

### 4. Create the Railway Project & PostgreSQL Service
1. Click **New Project → Provision PostgreSQL**.
2. Wait until the PostgreSQL service shows **Online**.
3. Open its **Variables** tab and confirm `DATABASE_URL` exists (Railway creates it automatically).

### 5. Create the Backend Service (`stratwise-api`)
1. Inside the same project, click **+ New → GitHub Repo** and select your private Stratwise repository.
2. Open **Settings**:
   - **Service Name:** `stratwise-api`
   - **Root Directory:** `backend`
   - **Builder:** `Dockerfile` (detected via `backend/railway.json`)

### 6. Verify Backend Build & Start Commands
`backend/Dockerfile` automatically runs:
```sh
uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}
```
Do not override the port with a hardcoded number — Railway injects `$PORT`.

### 7. Attach a Persistent Volume for Uploads
1. On `stratwise-api`, open **Volumes → Add Volume**.
2. Set **Mount Path:** `/data/storage`.
   *(Preserves uploaded Data Studio CSV/XLSX batches and Business Assets across redeployments.)*

### 8. Configure Backend Environment Variables & Database Link
Open `stratwise-api → Variables` and add (using real values in Railway only — see `PRODUCTION_ENVIRONMENT_CHECKLIST.md`):
- `DATABASE_URL` = `${{Postgres.DATABASE_URL}}` *(Railway variable reference)*
- `STORAGE_DIR` = `/data/storage`
- `SESSION_SECRET` = *(generate locally with `python -c "import secrets; print(secrets.token_urlsafe(48))"`) *
- `GEMINI_API_KEY` = *(your Gemini key)*
- `GEMINI_MODEL` = `gemini-3.5-flash-lite`
- `TAVILY_API_KEY` = *(your Tavily key)*
- `DEMO_MODE` = `false` *(or `true` if you still want sample demo runs enabled)*
- `COOKIE_SECURE` = `true`
- `SESSION_TTL_HOURS` = `72`
- `ALLOW_REGISTRATION` = `true` *temporarily only until you create your own account, then switch to `false`!*
- `AI_RATE_LIMIT_ENABLED` = `true`
- `AI_RATE_LIMIT_PER_MINUTE` = `15`
- `FRONTEND_ORIGINS` = *(set in Step 12 once frontend domain is generated)*

### 9. Create the Frontend Service (`stratwise-web`)
1. Click **+ New → GitHub Repo** and select the same private Stratwise repository.
2. Open **Settings**:
   - **Service Name:** `stratwise-web`
   - **Root Directory:** `frontend`
   - **Builder:** `Dockerfile` (detected via `frontend/railway.json`)

### 10. Generate the Backend Domain & Set Frontend `VITE_API_URL`
1. On `stratwise-api → Settings → Networking`, click **Generate Domain** (example: `https://stratwise-api-production.up.railway.app`).
2. On `stratwise-web → Variables`, add:
   - `VITE_API_URL` = `https://<your-stratwise-api-domain>` *(NO trailing slash)*
   *(Remember: `VITE_API_URL` is baked into the frontend at Docker build time — redeploy `stratwise-web` if it ever changes.)*

### 11. Generate Frontend Domain & HTTPS
On `stratwise-web → Settings → Networking`, click **Generate Domain** (example: `https://stratwise-web-production.up.railway.app`). Railway terminates HTTPS automatically on all generated and custom domains.

### 12. Configure CORS and Cookies
Return to `stratwise-api → Variables`:
- Set `FRONTEND_ORIGINS` = `https://<your-stratwise-web-domain>` *(exact HTTPS origin, NO trailing slash, comma-separated only if you add a custom domain)*.
- Confirm `COOKIE_SECURE=true`.
- **Note on cross-subdomain cookies:** `*.up.railway.app` works for modern browsers when served over HTTPS, OR for maximum cross-browser reliability (especially Safari/iOS!) attach a custom domain you own: e.g. `app.yourdomain.com` (frontend) and `api.yourdomain.com` (backend).

### 13. Verify Health Checks
`backend/railway.json` sets `healthcheckPath: "/api/health"` and `frontend/railway.json` sets `"/"`. After deploy, open:
- `https://<your-stratwise-api-domain>/api/health` → expect `{"status":"ok",...}`

### 14. Deploy & Create Your First Account
1. Trigger **Deploy** on `stratwise-api` first, confirm PostgreSQL schema creation succeeds cleanly in logs.
2. Trigger **Deploy** on `stratwise-web`.
3. Open `https://<your-stratwise-web-domain>`, create your private account, then immediately set `ALLOW_REGISTRATION=false` in `stratwise-api → Variables` so strangers cannot register.

### 15. Important Post-Deploy Smoke Test
Run through the acceptance checklist at the bottom of this guide from both desktop and your phone.

### 16. Verify Data Persistence Across Redeploy
Create a test business + upload a small file asset, trigger **Redeploy** on `stratwise-api`, and confirm both the business and file download still exist afterwards.

### 17. Configure Backups
- Enable **PostgreSQL scheduled backups / snapshots** inside Railway's PostgreSQL service **Backups** tab (and periodically run `pg_dump` to an offline backup if desired).
- Periodically back up files stored under `/data/storage` on the mounted volume.

### 18. Redeployment & Rollback
- **Redeploy:** Push a commit to `main` (auto-deploys) or click **Deployments → Redeploy**.
- **Rollback:** Open **Deployments**, click the previous healthy deployment menu (`...`), and select **Rollback**. Do not delete PostgreSQL volumes during rollbacks.

---

## Deployment Validation Checklist
- [ ] Homepage / Login screen loads over HTTPS without certificate warnings
- [ ] Account registration works initially, then `ALLOW_REGISTRATION=false` blocks new signups
- [ ] Login persists securely across refreshes (`HttpOnly`, `Secure` cookie; no token in `localStorage`)
- [ ] Business creation, editing, archiving, and safe `409` delete protection work
- [ ] Seven-agent analysis executes cleanly and persists results
- [ ] Live Gemini streaming Chat works and rejects unauthenticated/missing-CSRF calls
- [ ] Live Tavily refresh retrieves real sources in Market Watch
- [ ] Data Studio CSV/XLSX import, validation, duplicate detection, and rollback work
- [ ] Predictive Intelligence forecasting & saved `ForecastRun` history persist
- [ ] Network detail drawer, explicit verification states, and analysis links persist
- [ ] Insights, Performance, Revenue (runway & sensitivity), Pipeline, Assets, Action Center & Security work
- [ ] PDF and DOCX exports download cleanly against the separate backend origin
- [ ] Uploaded files and database rows survive a backend redeploy
- [ ] No API keys or `SESSION_SECRET` appear anywhere inside compiled frontend JS or browser console
- [ ] Zero critical browser console errors or unexpected 4xx/5xx API errors
