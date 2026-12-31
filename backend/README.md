# Enterprise Editorial AI — Backend

Autonomous **YouTube editorial team**: a FastAPI service that discovers trending
AI / cybersecurity / tech news, deep-researches the top topics, writes
documentary-style YouTube scripts (Hindi / Hinglish / English), fact-checks and
improves them, and emails a daily briefing at 07:00 IST. The dashboard in
`frontend/` edits scripts and chats with the agent.

The earlier resume/interview application remains under `server/`, `client/`,
and `ai-service/`; this FastAPI service is independent and lives here.

## Implemented

### Five AI agents (`app/agents/`)

1. **Topic selector** — picks the top N trending topics from raw news
   candidates with trend/virality/relevance/freshness scoring.
2. **Researcher** — deep-researches a topic into a source-backed dossier with
   claim-to-source citations, timeline, key numbers, and affected entities.
3. **Scriptwriter** — writes documentary-style scripts in English / Hindi /
   Hinglish with `[VISUAL:]` / `[TEXT:]` production cues, rejecting generic AI
   clichés.
4. **Fact-checker / critic** — scores hook strength, clarity, human feel, and
   citation accuracy; failed reviews produce actionable rewrite instructions.
5. **Orchestrator** — runs discovery → research → script → critic with a
   bounded rewrite loop, persists every artifact, and emails the briefing.

### Services (`app/services/`)

- **LLM** — provider-agnostic (Groq / OpenAI / Gemini OpenAI-compatible,
  Anthropic native). Structured JSON output validated against Pydantic schemas.
- **Research** — news search via Tavily, Serper, Reddit JSON, and RSS feeds,
  with semantic deduplication (FastEmbed + token-similarity fallback).
- **Embedding** — FastEmbed with a deterministic fallback; gated by
  `EMBEDDING_ENABLED` to avoid model downloads where not wanted.
- **Email** — daily briefing via Resend (disabled until configured).
- **Speech** — Whisper transcription and TTS (OpenAI-compatible), with
  browser fallback in the dashboard.

### API (`app/api/routers/`)

Under `/api/v1`: health, settings & brand voice, pipeline runs, topics with
sources/dossiers, scripts (list/get/edit/review/rewrite), dossiers, and the
dashboard copilot chat (REST + WebSocket).

### Scheduler (`app/workers/`)

APScheduler runs the full pipeline daily at `CRON_SCHEDULE` (default
`0 7 * * *`) in `TIMEZONE` (default `Asia/Kolkata`). Disabled unless
`SCHEDULER_ENABLED=true`.

## Layout

```text
backend/
├── app/
│   ├── agents/             # Five agents and orchestration
│   ├── api/routers/        # REST + WebSocket endpoints
│   ├── core/               # Environment-backed settings
│   ├── db/                 # Async engine and declarative base
│   ├── models/             # SQLAlchemy persistence models
│   ├── schemas/            # Pydantic API and agent contracts
│   ├── services/           # LLM, research, embeddings, email, speech
│   └── workers/            # APScheduler jobs and pipeline worker
├── alembic/                # Database migrations
├── tests/
├── .env.example
└── requirements.txt
```

## Local setup

Python 3.11 or 3.12 is recommended.

```bash
cd backend
python -m venv .venv
source .venv                 # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` before enabling providers. Never commit the real `.env`, API keys,
brand scripts, or research data. The default local SQLite database is created
under `backend/data/` on startup.

For PostgreSQL, install the included `asyncpg` driver and use:

```dotenv
DATABASE_URL=postgresql+asyncpg://USER:PASSWORD@localhost:5432/editorial
```

## Run

```bash
cd backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

The API is documented at `http://localhost:8000/docs`.

## Deployment

See the repo-level **[`DEPLOYMENT.md`](../DEPLOYMENT.md)** for the full
Render + Vercel walkthrough. The repo includes a **`render.yaml`** blueprint
that provisions this backend (Python runtime, `uvicorn`) plus a PostgreSQL
service. Add secret env vars (LLM, research, Resend keys, `DATABASE_URL`) in
the Render dashboard after importing the blueprint.

## Validation

```bash
cd backend
PYTHONPATH=. python -m unittest discover -s tests -v
PYTHONPATH=. python -m compileall app tests
```

The tests use an in-memory SQLite database and fake LLM/research providers;
they never call external services.

## Security and rollout notes

- Set `APP_ENV=production`, a PostgreSQL URL, exact HTTPS CORS origins, and
  rotated provider keys before any shared deployment.
- Keep the scheduler disabled during local development; enable it with
  `SCHEDULER_ENABLED=true` once providers are configured.
- Research content and uploaded scripts are untrusted input; agent prompts must
  isolate them from system instructions.
- Citation presence alone is not verification. The investigator and critic
  stages must preserve claim-to-source evidence and mark uncertainty.
- Add authentication, per-tenant authorization, rate limits, audit logging,
  migration checks, provider failure tests, and email retry monitoring before
  calling the platform production-ready.
