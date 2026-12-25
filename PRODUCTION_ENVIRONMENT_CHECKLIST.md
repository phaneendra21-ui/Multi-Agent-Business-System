# Stratwise — Production Environment Variable Checklist

Never place real keys, passwords, or secrets in GitHub, Dockerfiles, source code, or chat messages. Enter all secret values directly inside **Railway Service → Variables**.

All variable names below are verified directly against `backend/app/config.py`, `backend/.env.example`, and `frontend/src/uiUtils.tsx`.

---

## Backend Service (`stratwise-api`)

| Variable | Required? | Production Value / Guidance | Secret? |
|---|---|---|---|
| `DATABASE_URL` | **Yes** | `${{Postgres.DATABASE_URL}}` (Railway auto-provides; app normalizes `postgres://` / `postgresql://` → `postgresql+psycopg://`) | **Yes** |
| `SESSION_SECRET` | **Yes** | Strong random string (48+ bytes). Generate locally: `python -c "import secrets; print(secrets.token_urlsafe(48))"` | **Yes** |
| `COOKIE_SECURE` | **Yes** | `true` (mandatory behind HTTPS) | No |
| `FRONTEND_ORIGINS` | **Yes** | Exact HTTPS origin of frontend, e.g. `https://stratwise-web.up.railway.app` (NO trailing slash; comma-separated for multiple) | No |
| `STORAGE_DIR` | **Yes** | `/data/storage` (matching mounted Railway Volume path) | No |
| `ALLOW_REGISTRATION` | **Yes** | `true` only while creating your initial account; switch to `false` immediately afterwards for private use | No |
| `DEMO_MODE` | Recommended | `false` for live-only production, or `true` if you want sample demo analyses available | No |
| `GEMINI_API_KEY` | For live AI | Your Google AI Studio / Gemini API key | **Yes** |
| `GEMINI_MODEL` | Optional | `gemini-3.5-flash-lite` (default in `config.py`) | No |
| `GEMINI_TIMEOUT_MS` | Optional | `45000` (default) | No |
| `GEMINI_MAX_ATTEMPTS` | Optional | `4` (default) | No |
| `TAVILY_API_KEY` | For live web research | Your Tavily Search API key | **Yes** |
| `SESSION_TTL_HOURS` | Optional | `72` (default) | No |
| `AI_RATE_LIMIT_ENABLED` | Recommended | `true` | No |
| `AI_RATE_LIMIT_PER_MINUTE` | Recommended | `15` (adjust up carefully if needed to control API costs) | No |
| `PORT` | Managed by Railway | Do not hardcode — Railway injects automatically | No |

---

## Frontend Service (`stratwise-web`)

| Variable | Required? | Production Value / Guidance | Secret? |
|---|---|---|---|
| `VITE_API_URL` | **Yes** | Exact HTTPS origin of `stratwise-api`, e.g. `https://stratwise-api.up.railway.app` (NO trailing slash). Baked in at Docker build time — redeploy frontend if changed. | **No** (never put API keys in `VITE_*` variables!) |
| `PORT` | Managed by Railway | Optional fallback is `8080` in `frontend/Dockerfile` | No |

---

## Pre-Deployment Security Checklist
- [ ] `backend/.env` and `backend/business_strategy.db` are **NOT** committed (`.gitignore` verified).
- [ ] Strong unique `SESSION_SECRET` configured (eliminates SHA-256 fallback warning).
- [ ] `COOKIE_SECURE=true` and HTTPS active on both frontend and backend domains.
- [ ] `FRONTEND_ORIGINS` restricted to exact production frontend origin (never `*`).
- [ ] `ALLOW_REGISTRATION=false` after initial owner account setup.
- [ ] Persistent Railway Volume mounted at `/data/storage` with `STORAGE_DIR=/data/storage`.
- [ ] PostgreSQL scheduled backups enabled and tested.
- [ ] `pip-audit` run in CI/Docker build environment against locked Python dependencies.
- [ ] `npm audit --omit=dev --audit-level=high` reports 0 vulnerabilities.
- [ ] No `GEMINI_API_KEY`, `TAVILY_API_KEY`, or `SESSION_SECRET` exposed in `VITE_*` or frontend `dist/`.
