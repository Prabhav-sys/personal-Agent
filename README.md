# PrabhavAI

PrabhavAI is an AI-powered career platform that helps users build resumes, get a
job-fit analysis against a job description, and practice mock interviews with an
adaptive AI interviewer. It also includes a credits/wallet system for
analyzing resumes and running interview sessions.

## Project structure

| Directory | Stack | Purpose |
|---|---|---|
| `client/` | React + Vite (TypeScript-aware JSX) | Frontend UI (Resume, Job Matching, Interviews, Credits, Dashboard, Auth) |
| `server/` | Node.js + Express | Main API: auth, credits, resume, job-match, interview, payments, dashboard |
| `ai-service/` | Python + FastAPI | AI service: PDF extraction, embeddings, vector search (Qdrant), LLM analysis |
| `backend/` | Python + FastAPI | **Editorial platform backend** — 5 AI agents, research, scheduler, REST/WS API (see below) |
| `frontend/` | Next.js (App Router) | **Editorial dashboard** — runs, script editor, copilot chat/voice |
| `documentation/` | Docs | Design/phase notes |
| `postman/` | Postman | API collection (`api-post-c-pm-prabhavai.json`) |

## Services & runtime

- **Client** — Vite dev server, production build (`npm run build`). Deployable
  on Vercel (`client/vercel.json` contains the SPA rewrites).
- **Server** — Express API on port `5000` (`/api/v1`). Deployable on Render
  (Dockerfile included).
- **AI service** — FastAPI on port `8001` (`/api/v1/health/ready`). Deployable
  on Render (Dockerfile included). Keep it private and key-protected.
- **MongoDB** — Persistence for users, credits, resumes, interviews, job-match
  reports. Replica set required for the credit wallet's transactions.

## Local development

### Prerequisites

- Node.js 18+, `npm`
- Python 3.12+ with `uv` (for the AI service)
- MongoDB 7 (or a connection string to a hosted instance)

### Setup

```bash
# 1. Copy environment templates (root and per-service)
cp .env.example server/.env  # and client/.env, ai-service/.env as needed

# 2. Install dependencies
cd client && npm install && cd ..
cd server && npm install && cd ..
cd ai-service && uv sync --group dev && cd ..
```

### Run

```bash
# client  (http://localhost:5173)
cd client && npm run dev

# server  (http://localhost:5000)
cd server && npm run dev

# ai-service  (http://127.0.0.1:8001)
cd ai-service && uv run --python 3.12 uvicorn app.main:app --host 127.0.0.1 --port 8001
```

Health checks: `http://localhost:5000/api/health` and
`http://127.0.0.1:8001/api/v1/health/ready`.

> Local sign-in uses Firebase. Use `http://localhost:5173` for local
> development (Firebase rejects `127.0.0.1` unless the domain is authorized).

### Full stack with Docker

```bash
docker compose up --build
```

This starts the client, server, ai-service, and MongoDB with the correct
health checks and wiring.

## Testing

```bash
# client
cd client && npm run build && npm run lint

# server
cd server && npm test

# ai-service
cd ai-service && uv run --python 3.12 --group dev python -m pytest
```

## Editorial platform (autonomous YouTube editorial team)

The `backend/` + `frontend/` directories implement an autonomous YouTube
editorial team: it discovers trending AI/cyber/tech news, selects the top 5
topics, deep-researches them into source-backed dossiers, writes
documentary-style scripts (Hindi/Hinglish/English), fact-checks and rewrites
them, emails a daily briefing at 07:00 IST, and provides a dashboard for
editing scripts and chatting with the agent.

- **Backend** → see `backend/README.md` (FastAPI, five agents, APScheduler).
- **Dashboard** → see `frontend/README.md` (Next.js).
- **Deploy it** → see **[`DEPLOYMENT.md`](DEPLOYMENT.md)** for the full
  Render (backend + PostgreSQL) + Vercel (dashboard) walkthrough. The repo
  includes `render.yaml` and `frontend/vercel.json` to make it one-click.

## Deployment (career platform: client/server/ai-service)

See [`DEPLOYMENT_READINESS.md`](DEPLOYMENT_READINESS.md) for the full release
status, the issues addressed, and the production checklist (Firebase domains,
MongoDB Atlas with replica set, Qdrant payload indexes, LLM/embedding keys,
Razorpay sandbox/live setup, CORS allow-list, monitoring, and smoke tests).

- **Frontend** → Vercel (build: `npm run build`, output: `dist`; SPA rewrites
  are configured in `client/vercel.json`).
- **Node API** → Render (Dockerfile, port 5000, keep AI-service URL internal).
- **AI service** → Render (Dockerfile, port 8001, keep private; protected by
  an internal API key).

## Important product limits

- Job Fit accepts selectable-text PDFs up to 5 MB (configurable via
  `MAX_RESUME_SIZE_MB`, capped at 10 due to MongoDB's 16 MB document limit).
  Scanned/image-only PDFs need OCR support before analysis.
- Job-fit percentages are evidence-weighted indicators, not interview/offer
  probabilities.
- Interview audio is turn-based browser speech playback/transcription, not a
  continuous full-duplex audio stream.
- Razorpay code is implemented but must be configured (merchant KYC, test/live
  keys, webhook) before real charges can be enabled.
