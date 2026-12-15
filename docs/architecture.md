# VoxBooking AI — Architecture

## Overview

VoxBooking AI is a single-tenant SaaS application: one deployment serves one
business (a restaurant in the demo). The system is split into an explicitly
layered backend and a zero-build static frontend.

```
┌────────────────────────────── Browser ──────────────────────────────┐
│  Landing / Dashboard / Assistant Studio / Reservations / CRM / …    │
│  Vanilla JS · Chart.js · Web Audio · WebSocket · localStorage demo  │
└───────────────┬─────────────────────────────────────┬───────────────┘
                │ REST + WebSocket (/api/v1/*)         │
┌───────────────▼─────────────────────────────────────▼───────────────┐
│ FastAPI application (backend/app)                                   │
│                                                                     │
│  api/          routers, admin auth, rate limiting, error envelope   │
│  voice/        sessions, STT/TTS/VAD/realtime providers, engine     │
│  ai/           orchestrators (demo brain + LLM), tool registry, NLU │
│  booking/      availability, policies, conflicts, BookingService    │
│  services/     customers, analytics, settings, activity             │
│  crm/          provider abstraction (internal + HubSpot) + retries  │
│  models/       SQLAlchemy 2.x entities                              │
│  core/         settings, logging (secret redaction), security       │
└──────────────────────────────┬──────────────────────────────────────┘
                               │ SQLAlchemy 2.x (UTC-normalised)
              ┌────────────────▼─────────────────┐
              │ PostgreSQL (prod) · SQLite (dev) │
              └──────────────────────────────────┘
```

## Core flows

### 1. Voice booking turn (live mode)

1. Client opens `WS /api/v1/voice/ws/{session_id}` after creating a session.
2. A final user transcript arrives (`{"type": "transcript", …}`).
3. `VoiceEngine.handle_transcript` builds a `TurnContext` (business, settings,
   dialog state, recent history) and dispatches to the orchestrator.
4. `LLMOrchestrator` prompts OpenAI with the tool registry; every tool call is
   executed against **real services** and echoed to the UI (`tool.call`).
5. The final assistant message is persisted (user / tool / assistant rows) and
   returned; TTS audio is synthesised when a provider is configured.

### 2. Voice booking turn (demo mode)

Identical structure, but the orchestrator is `DemoOrchestrator` — a
deterministic bilingual state machine (see [voice-ai.md](voice-ai.md)). It
uses the same tool registry, so demo bookings are **real database rows**
(or real localStorage rows in the browser-only frontend demo), never canned
responses.

### 3. Booking transaction

`BookingService.create`:

1. Validate customer identity (name, phone/email normalisation).
2. `BookingPolicyService.check` — party size, notice, horizon, slot alignment,
   opening hours (business timezone via `zoneinfo`, never server time).
3. Take a row lock on the business (`SELECT … FOR UPDATE` on PostgreSQL — a
   serialised write transaction on SQLite) and evaluate conflicts:
   customer duplicates (±60 min), identity duplicates, per-slot capacity.
4. Insert reservation + history entry, update CRM interaction timestamps.
5. Single `commit()` — everything or nothing.
6. After commit, CRM sync runs **out of the critical path**: failures are
   recorded on the `integrations` row with retries; bookings are never lost.

## Data model

| Table | Purpose | Notable constraints |
| --- | --- | --- |
| `businesses` | Tenant | seeded automatically in dev/test |
| `business_settings` | Hours, policies, AI config | unique per business, JSON hours |
| `users` | Admin accounts | unique email, PBKDF2 hashes |
| `customers` | CRM profiles | per-business indexes on name/phone/email |
| `customer_notes` | CRM notes | author (admin / ai_agent) |
| `reservations` | Bookings | unique `reference` (VX-XXXXXX), indexes on (business, reserved_at) and (business, status) |
| `reservation_history` | Audit trail | cascade delete with reservation |
| `conversations` | Voice sessions | unique `session_id`, outcome + duration |
| `conversation_messages` | Turns | role, tool name/args/result, latency |
| `voice_sessions` | Transport metadata | mode/provider/locale/status |
| `integrations` | External status | metadata only — **no secrets** |
| `activity_log` | Dashboard feed | category + (business, created_at) index |

All timestamps use a `UTCDateTime` `TypeDecorator`: naive-UTC in the database,
tz-aware UTC in Python — portable across SQLite and PostgreSQL.

## Security architecture

* **Configuration** — everything via `VOXBOOKING_*` env vars; production
  refuses to boot without `VOXBOOKING_ADMIN_API_TOKEN`, with debug off and a
  real database.
* **Admin API** — mutations (`POST/PATCH/cancel`) require `Authorization:
  Bearer <token>` or `X-Admin-Token` when a token is configured. Without a
  token, dev/test allow anonymous admin (documented; blocked in production).
* **Errors** — one JSON envelope `{"error": {code, message, details}}`; stack
  traces stay in server logs, never in responses.
* **Rate limiting** — in-memory sliding window per IP; switches to Redis
  fixed-window when `VOXBOOKING_REDIS_URL` is set (fails open, logged).
* **LLM containment** — the model never touches SQL: 10 tools with strict
  pydantic schemas (`extra="forbid"`), destructive ones gated by an explicit
  `confirmed=true` argument the orchestrator sets only after the customer
  agrees verbally.
* **Secrets** — redaction filter on every log record; `integrations.config`
  stores metadata only; `.env` is git-ignored; frontend config never holds
  credentials.
* **CORS** — explicit allow-list (`VOXBOOKING_CORS_ORIGINS`).

## Frontend architecture

* No build step: plain ES5-compatible scripts with an `XB` namespace,
  GitHub Pages–safe relative paths (`XB.base()` resolves the project subpath).
* `api/client.js` is a single abstraction with two honest backends:
  `XB.api.*` → FastAPI when `mode: "api"`, or `XBDemo` (localStorage engine
  with the same booking rules) when `mode: "demo"`.
* `voice/demo-brain.js` is the browser port of `DemoOrchestrator` so the
  Assistant Studio works fully offline; the backend WebSocket path is used
  automatically when a backend is connected.
* i18n: EN/FA dictionaries with `data-i18n` attributes; `dir="rtl"` and the
  Vazirmatn font activate for Persian.
