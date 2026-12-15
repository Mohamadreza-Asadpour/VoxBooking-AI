# VoxBooking AI — Deployment Guide

## 1. Local development (no Docker)

Requirements: **Python 3.10+** (3.10 supported; 3.11/3.12 also run the suite),
any static file server for the frontend.

```bash
# Backend
cd backend
python3.10 -m venv .venv && source .venv/bin/activate   # or python3 -m venv
pip install -r requirements.txt
cp ../.env.example ../.env        # optional; defaults boot in Demo Mode
python -m uvicorn app.main:app --reload --port 8000
# → http://localhost:8000 serves the API, /docs and the bundled frontend

# Optional: seed realistic demo data into the local database
python -m app.demo_seed            # add --reset to regenerate

# Tests & linting
python -m pytest -q
python -m ruff check .
python -m ruff format --check .
```

The frontend is also standalone: open `frontend/index.html` through any static
server (e.g. `python3 -m http.server 5500 --directory frontend`) and it runs in
browser-local Demo Mode with no backend.

## 2. Docker Compose

```bash
docker compose up --build
# API + frontend: http://localhost:8000   ·   API docs: /docs
```

Services: PostgreSQL 16, Redis 7 (rate limiting), API container (Python 3.10).
The container runs `alembic upgrade head` before serving. To start with seeded
demo data, uncomment the `command:` line in `docker-compose.yml`.

## 3. GitHub Pages (frontend)

1. Push the repository to GitHub.
2. **Settings → Pages → Build and deployment → Source: GitHub Actions.**
3. `.github/workflows/deploy-pages.yml` deploys **only the `frontend/`
   directory** on every push to `main`.
4. The site is served at `https://<username>.github.io/<repository>/`.
   Relative asset paths and `XB.base()` make the project-subpath work out of
   the box — no configuration for the repository name is required.

The Pages deployment contains no backend. The demo runs fully client-side
(localStorage), with every demo surface labelled. To connect the live backend,
continue with section 4.

## 4. Backend on Render

One-click via blueprint:

```bash
# from a clone of your repository
render blueprint launch     # or: New → Blueprint → select the repo
```

`render.yaml` provisions:

* `voxbooking-api` — Python 3.10 web service, `alembic upgrade head` +
  `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, health check
  `/api/v1/health`.
* `voxbooking-db` — managed PostgreSQL (connection string auto-injected as
  `VOXBOOKING_DATABASE_URL`).
* `voxbooking-redis` — internal Redis for rate limiting.

Set these environment variables in the Render dashboard (never commit them):

| Variable | Value |
| --- | --- |
| `VOXBOOKING_ADMIN_API_TOKEN` | `openssl rand -hex 32` — **required** in production |
| `VOXBOOKING_CORS_ORIGINS` | `https://<username>.github.io` |
| `VOXBOOKING_OPENAI_API_KEY` | optional — enables the live LLM voice mode |
| `VOXBOOKING_ELEVENLABS_API_KEY` | optional premium TTS |
| `VOXBOOKING_LIVEKIT_URL` / `_API_KEY` / `_API_SECRET` | optional realtime transport |
| `VOXBOOKING_HUBSPOT_API_TOKEN` | optional CRM mirror |

Any other Python host works the same way: build `backend/requirements.txt`
(+ `psycopg[binary]`), run `alembic upgrade head`, start
`uvicorn app.main:app --host 0.0.0.0 --port $PORT`.

## 5. Connecting the Pages frontend to the backend

On the deployed frontend (or locally), open **Settings → Backend connection**:

1. Set *Data mode* to **Live API**.
2. Set *API base URL* to the backend origin, e.g.
   `https://voxbooking-api.onrender.com` (no trailing `/api/v1` — the client
   appends it).
3. Press **Test connection** — it calls `/api/v1/health` and reports the
   backend's mode. The choice persists in `localStorage`.

Programmatically, the same can be configured before scripts load:

```html
<script>window.VOXBOOKING_CONFIG = { mode: "api", apiBaseUrl: "https://your-api.example.com" };</script>
```

CORS on the backend must include the Pages origin
(`VOXBOOKING_CORS_ORIGINS=https://<username>.github.io`).

## 6. Production checklist

- [ ] `VOXBOOKING_ADMIN_API_TOKEN` set (backend refuses to boot without it)
- [ ] `VOXBOOKING_DEBUG=false`, `VOXBOOKING_ENVIRONMENT=production`
- [ ] PostgreSQL in use (SQLite is rejected at startup in production)
- [ ] `VOXBOOKING_CORS_ORIGINS` lists the frontend origin only
- [ ] Alembic migration runs on deploy (`alembic upgrade head`)
- [ ] `/api/v1/health` wired to the platform health check
- [ ] API keys only as environment variables; `.env` untracked
- [ ] Optional: Redis for rate limiting across workers
- [ ] Optional: `python -m app.voice.livekit_agent` on a worker for LiveKit

## 7. Troubleshooting

| Symptom | Likely cause / fix |
| --- | --- |
| `refusing to start with unsafe production configuration` | missing admin token / debug on / SQLite URL in production |
| Browser calls fail with CORS errors | add the frontend origin to `VOXBOOKING_CORS_ORIGINS` |
| Live mode returns `live_voice_not_configured` | no provider credentials on the backend — that is honest behaviour, not a bug |
| `TTS provider error` toasts | check `VOXBOOKING_ELEVENLABS_API_KEY` / `VOXBOOKING_OPENAI_API_KEY`; text replies still work |
| Speech button warns about unsupported recognition | Safari/Firefox lack the Web Speech API — text input remains available |
| Pages 404s for assets | verify the Pages source is GitHub Actions and the workflow deployed `frontend/` |
| Duplicate booking errors in demo | the demo store enforces the same rules as the backend — intended |
