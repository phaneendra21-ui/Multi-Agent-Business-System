# Stratwise Deployment Readiness, Security & Operations Guide

## 1. Security Posture Summary
- **Authentication & Session Cookies**: Scrypt-hashed per-user passwords (`N=16384, r=8, p=1`), HttpOnly `SameSite=Lax` cookie sessions (`stratwise_session`), server-side session expiration (`SESSION_TTL_HOURS`), and CSRF header validation (`X-CSRF-Token`) on state-changing routes.
- **Session Secret**: Set `SESSION_SECRET` to a random 32+ byte secret in any non-local environment so token digests use keyed HMAC-SHA256 instead of unkeyed SHA-256.
- **CORS & Cookies**: `FRONTEND_ORIGINS` rejects wildcard credentials and accepts an explicit comma-separated origin list. Enable `COOKIE_SECURE=true` behind TLS/HTTPS.
- **Response & Correlation Headers**: Middleware adds `X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: strict-origin-when-cross-origin`, and redacts `GEMINI_API_KEY`, `TAVILY_API_KEY`, and `SESSION_SECRET` from stored/logged errors.
- **AI & Research Quota Protection**: Sliding-window per-user rate limit (`AI_RATE_LIMIT_ENABLED=true`, `AI_RATE_LIMIT_PER_MINUTE=15`) guards live Gemini/Tavily endpoints (`/api/analyses` in `gemini` mode, follow-ups, live chat messages, and intelligence refresh). Auth login rate limiting remains enforced (`5` failures / `900s` per IP+email).

## 2. Persistence & Database Reliability
- **SQLite Operational Settings**: Connections enable `PRAGMA foreign_keys=ON`, `PRAGMA busy_timeout=15000`, and `PRAGMA journal_mode=WAL` to support concurrent reads and specialist background writes safely.
- **Hosting Trade-offs**:
  - **Local / Single-Host Private Pilot**: SQLite + Uvicorn on a single VM/container with persistent disk volume works cleanly and preserves zero-setup portability.
  - **Multi-Worker / Autoscaling Cloud Hosting**: SQLite on ephemeral container filesystems risks data loss across redeploys, and separate containers cannot share local SQLite files. Migrate `DATABASE_URL` to managed PostgreSQL and use durable Redis/DB-backed rate limiting before horizontal scaling.
  - **Reverse Proxy**: Terminate TLS at Nginx/Caddy/ALB, forward `X-Forwarded-Proto` / host headers, set `COOKIE_SECURE=true`, and set `ALLOW_REGISTRATION=false` after creating authorized accounts in private pilots.

## 3. Backup & Restore Procedure (SQLite)
1. **Create an online backup** using SQLite's online backup API (safe under WAL mode without stopping reads):
   ```powershell
   .\backend\.venv\Scripts\python.exe -c "import sqlite3; src=sqlite3.connect(r'backend\business_strategy.db'); dst=sqlite3.connect(r'Stratwise_db_backup.db'); src.backup(dst); dst.close(); src.close()"
   ```
2. **Verify backup integrity**:
   ```powershell
   .\backend\.venv\Scripts\python.exe -c "import sqlite3; c=sqlite3.connect(r'Stratwise_db_backup.db'); print(c.execute('PRAGMA integrity_check').fetchall(), c.execute('PRAGMA foreign_key_check').fetchall())"
   ```
   Expected result: `[('ok',)] []`.
3. **Restore**: Stop the backend server, copy the verified backup (removing stale `-wal` / `-shm` sidecar files from the replaced target if any), run `PRAGMA integrity_check`, and restart the backend.

## 4. Environment Variables Checklist
| Variable | Local Default | Private / HTTPS Pilot |
|---|---|---|
| `GEMINI_API_KEY` | empty or local key | Required for live AI analysis/chat |
| `TAVILY_API_KEY` | empty or local key | Required for live web/competitor research |
| `SESSION_SECRET` | empty | Strong random 32+ char secret |
| `COOKIE_SECURE` | `false` | `true` (requires HTTPS) |
| `ALLOW_REGISTRATION` | `true` | `false` after initial account setup |
| `FRONTEND_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Exact HTTPS origin(s) |
| `AI_RATE_LIMIT_ENABLED` | `true` | `true` |
| `AI_RATE_LIMIT_PER_MINUTE` | `15` | Tuned to provider quota |
