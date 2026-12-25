# Windows setup guide

1. Install Python 3.11+ and Node.js 20+.
2. Open PowerShell in the repository root.
3. Create the backend environment and install dependencies:

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload --port 8000
```

4. In another terminal, start the frontend:

```powershell
cd frontend
npm install
npm run dev
```

5. Open <http://localhost:5173>. SQLite initializes automatically at first backend startup. For Gemini mode, set `GEMINI_API_KEY` and `GEMINI_MODEL` in `backend/.env`, then restart FastAPI. Demo mode needs no API key.

If PowerShell blocks activation, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` in a user-owned terminal, or invoke the environment executable directly with `backend\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000`.
