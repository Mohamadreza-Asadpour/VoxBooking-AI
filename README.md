<div align="center">

# 🎙️ VoxBooking AI

### Intelligent Real-Time Voice Booking & CRM Platform

**Your Business. Your AI Voice Assistant.**

Automate reservations, manage customer conversations, and deliver exceptional
booking experiences with intelligent real-time voice AI.

`Python 3.10` · `FastAPI` · `SQLAlchemy 2.x` · `Vanilla JS ES6+` · `OpenAI` · `LiveKit` · `ElevenLabs`

**[Live Demo](#-live-demo)** · **[Architecture](docs/architecture.md)** · **[Voice AI](docs/voice-ai.md)** · **[Deployment](docs/deployment.md)**

</div>

---

> ⚠️ **Honesty note:** this project never pretends an external service is
> connected. Without provider credentials the platform runs in a fully
> functional **Demo Mode** (clearly labelled), where every booking, CRM and
> analytics surface works against real, validated local data — and every live
> integration status reads `not_configured` until *you* configure it.

## 📌 Live demo

| Surface | URL |
| --- | --- |
| Frontend (GitHub Pages) | `https://<USERNAME>.github.io/<REPOSITORY>/` |
| Assistant Studio (voice demo, no keys needed) | `https://<USERNAME>.github.io/<REPOSITORY>/assistant.html` |
| Backend API (Render, after deploy) | `https://voxbooking-api.onrender.com/api/v1/health` |
| API docs | `https://voxbooking-api.onrender.com/docs` |

The frontend deploys itself to GitHub Pages on every push to `main`
(`.github/workflows/deploy-pages.yml`); the backend is prepared for Render via
`render.yaml`. Replace the placeholders after you push — see
[docs/deployment.md](docs/deployment.md).

## 🧭 Product vision

Customers talk to a professional booking assistant — in **English or Persian
(فارسی)** — that checks real availability, books, modifies and cancels real
reservations, captures contact details into a CRM, and confirms with a booking
reference. The assistant acts only through **validated backend tools**: it
cannot invent availability, cannot claim a booking succeeded before the
database confirms it, and cannot perform destructive actions without explicit
verbal confirmation.

## ✨ Main features

- **Voice conversations** — streaming STT, turn-taking, interruption handling,
  VAD, WebSocket transport, reconnection logic (see [docs/voice-ai.md](docs/voice-ai.md))
- **AI function calling** — 10 validated tools; the LLM never touches SQL
- **Real booking engine** — opening hours, notice rules, party limits, slot
  capacity, duplicate protection, transactional writes, tz-aware datetimes
- **CRM** — customer profiles, history, notes, interactions + HubSpot-ready
  provider abstraction with retryable sync
- **Dashboards** — booking trends, status distribution, conversion analytics,
  intent bucketing, language distribution (all computed from real rows)
- **Bilingual + RTL** — per-turn language mirroring, Persian digits, RTL layout,
  Vazirmatn typography
- **Honest Demo Mode** — full browser-local demo (localStorage) *and* a
  server-side demo brain; both create real bookings under the same rules
- **Production posture** — Alembic migrations, rate limiting (memory/Redis),
  admin token auth, structured errors, secret redaction in logs, Docker,
  GitHub Actions

## 🖼️ Screenshots

> Screenshots are captured from the running application into
> [`docs/screenshots/`](docs/screenshots) (landing, dashboard, assistant studio,
> reservations, CRM, analytics, settings). If you clone the repo before running
> the app, generate the same views locally:
> `docker compose up` → `http://localhost:8000`.

| | |
| --- | --- |
| ![Landing](docs/screenshots/landing.png) | ![Dashboard](docs/screenshots/dashboard.png) |
| ![Assistant](docs/screenshots/assistant.png) | ![Reservations](docs/screenshots/reservations.png) |

*(If screenshots are absent in a fresh clone, the placeholder files note how to
reproduce them — no fabricated imagery.)*

## 🏗️ Architecture

```mermaid
flowchart TB
    subgraph Browser["Browser (static, GitHub Pages)"]
        UI["Vanilla JS UI<br/>7 pages + 404 · Chart.js · i18n EN/FA"]
        DEMO["Demo engine<br/>localStorage + demo brain"]
        WAVE["Web Audio waveform<br/>SpeechRecognition / SpeechSynthesis"]
    end

    subgraph Backend["FastAPI backend (Python 3.10)"]
        API["REST + WebSocket API<br/>rate limiting · admin auth · error envelope"]
        ENGINE["VoiceEngine<br/>session manager · conversation store"]
        ORCH["Orchestrators<br/>Demo brain | LLM (OpenAI tools)"]
        TOOLS["BookingToolRegistry<br/>10 validated tools"]
        VOICE["Providers<br/>STT · TTS (ElevenLabs/OpenAI) · VAD · Realtime"]
        BOOKING["Booking engine<br/>policies · availability · conflicts · service"]
        CRM["CRM<br/>internal store · HubSpot sync (retryable)"]
        ANALYTICS["Analytics service"]
    end

    DB[("PostgreSQL / SQLite<br/>SQLAlchemy 2.x + Alembic")]

    UI -- "REST / WS /api/v1" --> API
    UI -. "offline demo" .-> DEMO
    WAVE -- "transcript events" --> API
    API --> ENGINE --> ORCH --> TOOLS
    TOOLS --> BOOKING
    TOOLS --> CRM
    API --> ANALYTICS
    ORCH -.-> VOICE
    BOOKING --> DB
    CRM --> DB
    ENGINE --> DB
    ANALYTICS --> DB
```

Details: [docs/architecture.md](docs/architecture.md).

## 🧰 Technology stack

| Layer | Technology |
| --- | --- |
| Backend | Python 3.10, FastAPI, Pydantic v2, Uvicorn, WebSockets |
| Database | SQLAlchemy 2.x, PostgreSQL (prod), SQLite (dev/tests), Alembic |
| AI / Voice | OpenAI Chat Completions + transcription + TTS, ElevenLabs, OpenAI Realtime, LiveKit Agents, custom energy VAD |
| Frontend | HTML5, CSS3, Vanilla JavaScript (ES6+), Chart.js, Lucide icons — **no build step** |
| Infra | Docker, Docker Compose, Render blueprint, GitHub Actions (Pages) |
| Quality | Pytest (130 tests), Ruff (lint + format), httpx-mocked provider tests |

## 📁 Project structure

```
VoxBooking-AI/
├── backend/
│   ├── app/
│   │   ├── api/          # routers, deps, rate limiting, error handlers, voice WS
│   │   ├── core/         # config, logging (secret redaction), security
│   │   ├── database/     # engine/session, UTC datetime handling
│   │   ├── models/       # 12 SQLAlchemy entities
│   │   ├── schemas/      # pydantic v2 request/response models
│   │   ├── services/     # customers, analytics, settings, activity
│   │   ├── booking/      # availability, policies, conflicts, validation, service
│   │   ├── voice/        # engine, sessions, stt, tts, vad, realtime, livekit
│   │   ├── ai/           # orchestrators, tools, llm client, nlu, templates
│   │   ├── crm/          # provider contract, internal CRM, hubspot, sync
│   │   ├── demo_seed.py  # realistic demo fixtures (tagged, never production)
│   │   └── main.py       # app factory + lifespan
│   ├── migrations/       # Alembic (0001 initial schema)
│   ├── tests/            # unit / booking / api / voice / crm
│   ├── requirements.txt
│   ├── pytest.ini
│   └── Dockerfile deps   # (Dockerfile lives at repo root)
├── frontend/             # GitHub Pages static site (no build step)
│   ├── index.html  dashboard.html  assistant.html  reservations.html
│   ├── customers.html  analytics.html  settings.html  404.html
│   └── assets/
│       ├── css/base.css          # design system
│       └── js/
│           ├── config.js         # window.VOXBOOKING_CONFIG + runtime overrides
│           ├── api/client.js     # one API, two honest backends
│           ├── api/demo-data.js  # localStorage booking engine
│           ├── ui.js             # chrome + EN/FA i18n + toasts/modals
│           ├── charts.js         # Chart.js wrappers
│           ├── voice/voice.js    # WS client · waveform · speech IO
│           ├── voice/demo-brain.js  # bilingual demo orchestrator (JS)
│           └── pages/*.js        # page controllers
├── docs/                 # architecture · voice-ai · deployment · screenshots
├── .github/workflows/deploy-pages.yml
├── Dockerfile  docker-compose.yml  render.yaml
├── .env.example  .gitignore  ruff.toml  LICENSE
└── README.md
```

## 🚀 Installation

### Requirements

- Python **3.10** (3.11/3.12 also verified by the test suite)
- No Node.js build, no frontend toolchain
- Optional: Docker, PostgreSQL for production

### Python 3.10 setup

```bash
git clone https://github.com/<username>/<repository>.git
cd <repository>

cd backend
python3.10 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### Running the backend

```bash
python -m uvicorn app.main:app --reload --port 8000
```

- API base: `http://localhost:8000/api/v1`
- Swagger UI: `http://localhost:8000/docs`
- The bundled frontend is served at `http://localhost:8000/`

First start creates the SQLite database and seeds a default business
(dev/test only — production requires PostgreSQL + Alembic migrations).

### Running the frontend (standalone)

```bash
python3 -m http.server 5500 --directory frontend
# → http://localhost:5500  (browser-local Demo Mode)
```

### Database configuration

| Environment | `VOXBOOKING_DATABASE_URL` |
| --- | --- |
| Dev / tests | `sqlite:///./voxbooking.db` (default) |
| Production | `postgresql+psycopg://user:pass@host:5432/voxbooking` |

Migrations (always from `backend/`):

```bash
alembic upgrade head      # apply
alembic downgrade base    # roll back
```

### Docker

```bash
docker compose up --build
```

## 🔐 Environment variables

Copy [`.env.example`](.env.example) → `.env` and fill in what you have.
**Every variable is optional**; with none set, the app boots in honest Demo
Mode. Never commit a real `.env`.

| Variable | Purpose |
| --- | --- |
| `VOXBOOKING_ENVIRONMENT` | `local` \| `test` \| `staging` \| `production` |
| `VOXBOOKING_DEBUG` | verbose logging + docs (must be `false` in production) |
| `VOXBOOKING_DATABASE_URL` | SQLAlchemy connection string |
| `VOXBOOKING_CORS_ORIGINS` | comma-separated browser origins |
| `VOXBOOKING_ADMIN_API_TOKEN` | shared secret for admin mutations (**required in production**) |
| `VOXBOOKING_RATE_LIMIT_*` | in-memory/Redis rate limiting |
| `VOXBOOKING_REDIS_URL` | optional Redis backend for the rate limiter |
| `VOXBOOKING_OPENAI_API_KEY` | live LLM orchestrator + STT + TTS + Realtime |
| `VOXBOOKING_OPENAI_MODEL` | default `gpt-4o-mini` |
| `VOXBOOKING_ELEVENLABS_API_KEY` / `_VOICE_ID` | premium TTS (takes priority) |
| `VOXBOOKING_LIVEKIT_URL` / `_API_KEY` / `_API_SECRET` | LiveKit realtime worker |
| `VOXBOOKING_HUBSPOT_API_TOKEN` | CRM mirror |
| `VOXBOOKING_BUSINESS_NAME` / `_TIMEZONE` | defaults for the seeded business |

## 🧪 Running tests

```bash
cd backend
python -m pytest -q                # 130 tests
python -m ruff check .             # lint
python -m ruff format --check .    # formatting
```

Coverage of the suites: booking rules (duplicate, capacity, hours, policy,
transactions), API surface (reservations, customers, conversations, analytics,
settings, health), the voice WebSocket protocol, both orchestrators (demo
brains + a scripted LLM client), NLU parsing in EN/FA, providers (mocked HTTP,
no paid keys), CRM retry/failure isolation, config safety and the demo seeder.

## 🎬 Demo mode

Three honest demo surfaces, all clearly labelled:

1. **GitHub Pages demo** — the whole app runs in the browser; bookings live in
   `localStorage` under the same business rules (hours, notice, capacity,
   duplicates). The Settings page can reset or export state.
2. **Server demo brain** — `POST /api/v1/voice/sessions {"mode":"demo"}` runs
   the deterministic bilingual orchestrator against the real database.
3. **Seeded demo data** — `python -m app.demo_seed` fills a live backend with
   tagged (`demo_seed`) customers/reservations/conversations for realistic
   dashboards.

Demo mode never calls paid APIs and never fakes a provider connection — audio
availability is stated plainly (`audio.unavailable` events, `not_configured`
integration rows).

## 🎙️ Live voice configuration

| Capability | Env vars | Notes |
| --- | --- | --- |
| LLM orchestrator (function calling) | `VOXBOOKING_OPENAI_API_KEY` | tool loop over the 10 booking tools |
| Server STT | `VOXBOOKING_OPENAI_API_KEY` | whisper-1 transcription endpoint |
| TTS | `VOXBOOKING_ELEVENLABS_API_KEY` (priority) or `VOXBOOKING_OPENAI_API_KEY` | MP3 streamed to the client |
| OpenAI Realtime (browser-direct) | `VOXBOOKING_OPENAI_API_KEY` | ephemeral tokens minted by `/voice/sessions` |
| LiveKit production pipeline | `VOXBOOKING_LIVEKIT_*` + `pip install livekit-agents[openai,silero,elevenlabs]` | `python -m app.voice.livekit_agent` |

### ElevenLabs setup

1. Create an API key (Profile → API Keys).
2. Optional: pick a voice id from your Voice Library.
3. `export VOXBOOKING_ELEVENLABS_API_KEY=...` and restart; the health endpoint
   flips `elevenlabs_tts` to `true` and the assistant starts streaming MP3s.

### OpenAI setup

1. Create an API key with access to `gpt-4o-mini` (+ optionally
   `gpt-4o-realtime-preview`, `whisper-1`, `tts-1`/`gpt-4o-mini-tts`).
2. `export VOXBOOKING_OPENAI_API_KEY=...` and restart.
3. Verify: `/api/v1/business/integrations` → `openai: configured`.

## 🌐 GitHub Pages deployment

1. Push to GitHub; in **Settings → Pages** choose **Source: GitHub Actions**.
2. `.github/workflows/deploy-pages.yml` publishes **only `frontend/`** on
   pushes to `main`.
3. The site works at `https://<username>.github.io/<repository>/` — relative
   paths and `XB.base()` handle the project subpath automatically; nothing is
   hard-coded to a repository or user name.

## 🚢 Backend deployment

```bash
render blueprint launch
```

`render.yaml` provisions the API service (Python 3.10, Alembic on deploy,
health check), managed PostgreSQL and internal Redis. Set
`VOXBOOKING_ADMIN_API_TOKEN` and `VOXBOOKING_CORS_ORIGINS` in the dashboard.
Full instructions incl. connecting the Pages frontend to the backend:
[docs/deployment.md](docs/deployment.md).

## 🔒 Security considerations

- Secrets only via environment variables; `.env` git-ignored; logs redact them
- Production boot guard (admin token, no debug, no SQLite)
- Admin auth on mutating endpoints; constant-time token comparison
- Strict input validation (pydantic v2, `extra="forbid"` on tool arguments)
- SQL injection protection via SQLAlchemy bound parameters everywhere
- Rate limiting per IP (memory → Redis), WebSocket session validation
- Structured errors without stack traces; LLM sandboxed behind tools with
  confirmation gates on destructive actions
- CRM sync is failure-isolated: a broken integration never corrupts bookings

## 🩺 Troubleshooting

| Symptom | Fix |
| --- | --- |
| Backend refuses to boot in production | set `VOXBOOKING_ADMIN_API_TOKEN`, `DEBUG=false`, PostgreSQL URL |
| CORS errors from the Pages site | add `https://<username>.github.io` to `VOXBOOKING_CORS_ORIGINS` |
| `live_voice_not_configured` | expected without provider keys — set `VOXBOOKING_OPENAI_API_KEY` or use demo mode |
| No assistant audio | demo mode has no TTS provider by design; configure ElevenLabs/OpenAI for streamed MP3 |
| Speech button disabled | Web Speech API unsupported (Firefox/Safari) — text input always works |
| Demo data looks stale | Settings → *Reset demo data* |

## 🗺️ Roadmap

- [x] Core booking engine, CRM, analytics, bilingual voice assistant
- [x] Demo Mode with real rules on every surface
- [x] Live LLM + STT/TTS integrations with honest status
- [x] Docker, Render blueprint, GitHub Pages pipeline
- [ ] Multi-tenant support (business onboarding + per-tenant admin)
- [ ] Full OpenAI Realtime audio path (server-side tool bridge over realtime)
- [ ] Phone numbers via Twilio/SIP trunks through LiveKit
- [ ] Outbound confirmation calls and WhatsApp follow-ups
- [ ] Staff accounts with roles + audit UI
- [ ] WebSocket streaming TTS chunks (sentence-level)

## 📄 License

[MIT](LICENSE)
