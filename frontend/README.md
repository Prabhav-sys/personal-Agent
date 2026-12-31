# Enterprise Editorial AI — Dashboard (frontend)

The dashboard for the autonomous YouTube editorial platform. It runs on
**Next.js (App Router)** and talks to the FastAPI backend in `backend/`.

## Features

- **Dashboard** — list pipeline runs, trigger a run on demand, and see run
  stats (topics selected / scripted).
- **Run detail** — browse the selected topics, their sources, niche and
  scoring, and the generated scripts.
- **Script editor** — edit the title, hook, and body of any script, save
  changes, re-run the fact-check, and trigger a rewrite. Review scores and
  rewrite instructions are shown per loop.
- **Editorial Copilot** — chat with the agent about any topic, dossier, or
  script. Voice input via the browser `SpeechRecognition` and spoken replies
  via `SpeechSynthesis` (server-side Whisper/TTS can be enabled by setting the
  backend speech keys).

## Setup

```bash
cd frontend
npm install
cp .env.example .env.local   # optional; sets NEXT_PUBLIC_API_BASE_URL
npm run dev
```

The dashboard expects the backend at `http://localhost:8000` by default. Point
it elsewhere with `NEXT_PUBLIC_API_BASE_URL`.

## Deployment

The dashboard deploys on **Vercel** — it's a standard Next.js app. Set
`NEXT_PUBLIC_API_BASE_URL` to the production backend URL (Render) so the
dashboard calls the deployed API.

## API surface

All endpoints are served under `/api/v1` by the backend:

| Endpoint | Purpose |
|---|---|
| `GET /api/v1/health` | Liveness |
| `GET/PUT /api/v1/settings`, `POST /api/v1/settings/sample-scripts` | Brand voice & niches |
| `POST /api/v1/pipeline/runs`, `GET /api/v1/pipeline/runs[/{id}]` | Run the editorial pipeline |
| `GET /api/v1/topics[/{id}]` | Topics, sources, dossiers |
| `GET /api/v1/scripts/{id}`, `PATCH`, `POST /review`, `POST /rewrite` | Script editing & fact-check |
| `POST /api/v1/chat`, `WS /api/v1/ws/chat` | Copilot chat & voice |
