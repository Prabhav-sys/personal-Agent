# Deployment Guide — PrabhavAI Editorial Platform

Deploy the backend (FastAPI) on **Render** and the dashboard (Next.js) on
**Vercel**. The repo includes a `render.yaml` blueprint and a `vercel.json`
to make this quick.

```
personal-Agent/
├── render.yaml          # Render blueprint: backend + PostgreSQL
├── backend/             # FastAPI service (port 8000)
└── frontend/            # Next.js dashboard (port 3000) + vercel.json
```

## What runs where

| Component | Host | Config |
|---|---|---|
| Backend API + scheduler | Render | `render.yaml` |
| PostgreSQL database | Render | `render.yaml` (postgres service) |
| Dashboard | Vercel | `frontend/vercel.json` |

The backend runs the editorial pipeline and sends the daily 07:00 IST email.
The dashboard only talks to the backend over HTTP.

---

## 1. Prepare secrets

You'll need these before deploying. Keep them out of the repo — add them in
the Render/Vercel dashboards.

| Secret | Where to get it | Used by |
|---|---|---|
| `GROQ_API_KEY` (or OpenAI/Anthropic/Gemini) | provider dashboard | Backend (LLM) |
| `TAVILY_API_KEY` (or `SERPER_API_KEY`) | provider dashboard | Backend (research) |
| `RESEND_API_KEY` | resend.com | Backend (email) |
| `RECIPIENT_EMAIL` | your inbox | Backend (email recipient) |

## 2. Deploy the backend on Render

1. Sign in at **render.com** and create a new service from the repo:
   **New → Web Service → Connect repository** → `Prabhav-sys/personal-Agent`
   → branch `arena/7ca13f5e-personal-agent` (or `main`).
2. **Import the blueprint:** Render will detect `render.yaml` and create two
   services:
   - **editorial-backend** (web service, Python runtime)
   - **editorial-db** (PostgreSQL)
3. Wait for the backend to build and go **Live**. Check the logs for
   `Database schema ready`.
4. Open the **editorial-db** service → **Connection** panel → copy the
   connection string.
5. Open the **editorial-backend** service → **Settings → Environment** and
   add:

   **Database:**
   ```
   DATABASE_URL=postgresql+asyncpg://USER:PASSWORD@HOST:5432/editorial
   ```
   (replace with the values from the DB connection panel — keep the
   `postgresql+asyncpg://` prefix).

   **LLM:**
   ```
   LLM_PROVIDER=groq
   GROQ_API_KEY=gsk_xxxxxxxxxxxxxxxx
   LLM_MODEL=openai/gpt-oss-120b
   ```

   **Research:**
   ```
   TAVILY_API_KEY=tvly_xxxxxxxxxxxx
   ```

   **Email:**
   ```
   EMAIL_ENABLED=true
   RESEND_API_KEY=re_xxxxxxxxxxxx
   RECIPIENT_EMAIL=your@email.com
   EMAIL_FROM="Editorial AI <onboarding@resend.dev>"
   ```

   **Scheduler (already set in render.yaml, verify):**
   ```
   SCHEDULER_ENABLED=true
   CRON_SCHEDULE=0 7 * * *
   TIMEZONE=Asia/Kolkata
   ```

6. **CORS:** add the Vercel dashboard URL so the dashboard can call the API:
   ```
   CORS_ORIGINS=https://your-dashboard.vercel.app
   ```
7. Redeploy (or wait for autoDeploy). Verify:
   ```
   https://editorial-backend.onrender.com/api/v1/health
   ```
   returns `{"status":"ok"}`.

## 3. Deploy the dashboard on Vercel

1. Install the Vercel CLI (optional but simple):
   ```bash
   npm i -g vercel
   ```
2. From the repo root, deploy the frontend:
   ```bash
   cd frontend
   vercel
   ```
   Vercel detects Next.js automatically. When prompted, set the
   **project root** to `frontend/` (or run `vercel` inside `frontend/`).
3. Configure the environment variable:
   ```
   NEXT_PUBLIC_API_BASE_URL=https://editorial-backend.onrender.com/api/v1
   ```
   (Use your actual backend URL.)
4. Deploy to production:
   ```bash
   vercel --prod
   ```
5. Your dashboard is live at the Vercel URL.

## 4. Verify the full flow

1. **Dashboard loads** at the Vercel URL.
2. **Backend health:** `https://editorial-backend.onrender.com/api/v1/health`
   → `{"status":"ok"}`.
3. On the dashboard, click **▶ Run pipeline now**. Wait ~1–2 minutes and
   reload — the run should show **completed** with topics/scripts.
4. Open a **script**, edit it, click **Re-run fact-check** and **Rewrite**.
5. Open the **Copilot** tab and chat / use voice.
6. At **07:00 IST** (scheduler enabled), check `RECIPIENT_EMAIL` for the
   daily briefing.

## 5. Troubleshooting

| Symptom | Fix |
|---|---|
| Backend fails to start | Check `DATABASE_URL` format and that the Postgres service is healthy |
| Pipeline run `failed` | LLM or research key missing/wrong in backend env |
| Dashboard can't reach backend | `NEXT_PUBLIC_API_BASE_URL` wrong, or `CORS_ORIGINS` doesn't include the Vercel domain |
| Email not sent | `EMAIL_ENABLED=true` + `RESEND_API_KEY` set in backend env |
| Daily job doesn't run | `SCHEDULER_ENABLED=true` + correct `CRON_SCHEDULE`/`TIMEZONE` |
| FastEmbed model download slow/fails | Set `EMBEDDING_ENABLED=false` to use the token-similarity fallback (or keep enabled where HuggingFace is reachable) |

## 6. Local equivalent

Run everything locally with the included Docker Compose (starts client,
server, ai-service, MongoDB) — note that's for the *resume/interview* app
under `server/`, `client/`, `ai-service/`. For the editorial platform, run
the two services directly:

```bash
# backend
cd backend && pip install -r requirements.txt && uvicorn app.main:app --reload --port 8000

# dashboard
cd frontend && npm install && npm run dev
```
