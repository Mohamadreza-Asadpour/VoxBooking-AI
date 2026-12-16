# VoxBooking AI — Voice AI Engineering

## Pipeline overview

```
Customer voice ──► capture (browser MediaDevices / LiveKit room)
                    │
                    ├── STT: browser SpeechRecognition (client, feature-detected)
                    │        or OpenAI transcription (server, whisper-1)
                    ▼
        transcript → VoiceEngine.handle_transcript()
                    │
        ┌───────────▼────────────┐
        │ Orchestrator           │  "demo"  → DemoOrchestrator (bilingual state machine)
        │                        │  "live"  → LLMOrchestrator (OpenAI function calling)
        └───────────┬────────────┘
                    │ tool calls (validated, audited)
                    ▼
        BookingToolRegistry → BookingService / CustomerService / settings
                    │
                    ▼
        assistant message (+ tool events + booking updates)
                    │
                    ├── TTS: ElevenLabs → OpenAI → (demo: browser SpeechSynthesis)
                    └── audio streamed to client as base64 MP3 chunks
```

## Modes — and how the platform stays honest

| Mode | Brain | STT | TTS | Requires |
| --- | --- | --- | --- | --- |
| **Demo Voice** (default) | `DemoOrchestrator` / `XBDemoBrain` | typing or browser SpeechRecognition | browser SpeechSynthesis | nothing |
| **Live Voice** | `LLMOrchestrator` (OpenAI tools) | browser SpeechRecognition → transcript events, or server-side OpenAI STT | ElevenLabs or OpenAI TTS | `VOXBOOKING_OPENAI_API_KEY` |
| **Realtime (advanced)** | OpenAI Realtime model | realtime WebSocket | realtime WebSocket | OpenAI key; ephemeral token minted by `/voice/sessions` |
| **LiveKit production** | same orchestrator via LiveKit Agents worker | Silero VAD + OpenAI STT | ElevenLabs/OpenAI | LiveKit credentials + `livekit-agents` package |

The `/api/v1/health` payload, the settings page and the Assistant Studio all
read the same `integration_flags()` so the UI can **never** claim a provider is
connected when it is not. Without credentials, `POST /api/v1/voice/sessions`
with `mode: "live"` returns HTTP 422 `live_voice_not_configured`.

## The demo brain

`DemoOrchestrator` (Python) and `XBDemoBrain` (JS port) implement the same
deterministic state machine:

```
idle ──intent──► booking_collect ──details──► [availability tool]
                     │ name → contact            │ free → ask name
                     │                           └ taken → booking_alternatives
                     ▼
               booking_confirm ──yes──► create_reservation(confirmed=true) → VX-ref
                     │
        modify_find → modify_collect → modify_confirm
        cancel_find → cancel_confirm
```

* Intent detection and parsing are bilingual: English and Persian keywords,
  Persian digits (۰-۹ / ٠-٩), day-part words (صبح/ظهر/عصر/شب), relative dates
  (امروز/فردا/پس‌فردا), weekday names in both languages.
* Every external effect goes through a tool (`check_availability`,
  `create_reservation`, `get_reservation`, `update_reservation`,
  `cancel_reservation`, `search_customer`, `create_customer`,
  `get_business_hours`, `get_booking_policy`) and is echoed as a `tool.call`
  event so the UI can show exactly what the assistant did.
* Language mirroring: the language is re-detected **per turn**; replies never
  mix languages. Persian replies use Persian digits and proper RTL text.

## Tool registry contract

```python
ToolSpec(name, description, parameters_json_schema, handler, destructive)
```

* Arguments are validated with pydantic models declared `extra="forbid"` —
  hallucinated fields are rejected before any service code runs.
* Handlers return `{"ok": True, ...}` or
  `{"ok": False, "error": {"code", "message"}}` — identical payloads serve the
  LLM loop, the WebSocket UI and the audit trail.
* Destructive tools (`create_reservation`, `update_reservation`,
  `cancel_reservation`) refuse to run unless `confirmed=true`, which the
  orchestrator sets **only after the customer verbally agrees** to the exact
  details read back to them.

## WebSocket protocol (`/api/v1/voice/ws/{session_id}`)

Client → server:
`ping`, `greeting`, `transcript {text}`, `interrupt`, `end {outcome?}`

Server → client:
`session.ready`, `state {listening|processing|speaking}`, `assistant.message`,
`tool.call {name, arguments, result}`, `booking.update {reference, status, action}`,
`audio.delta {audio(base64 mp3), format, provider}`, `audio.unavailable {reason}`,
`conversation.summary {outcome, turns}`, `pong`, `error {code, message}`

* Sessions are validated against `VoiceSessionManager`; unknown ids get a
  4404 close code.
* DB work runs on the threadpool (`run_in_threadpool`); the socket stays
  responsive.
* Reconnection: the client retries twice with backoff and surfaces honest
  status (`reconnecting…`, `connection failed`) instead of pretending.

## VAD

`voice/vad.py` implements an energy VAD with attack/release hysteresis
(speech requires `start_frames` loud frames; silence ends after
`end_frames` quiet frames). It is used by the LiveKit pipeline and tested
offline (`detect_speech_segments`). Browsers do client-side VAD naturally via
SpeechRecognition turn detection. The interface accepts additional providers
(e.g. Silero) without touching callers.

## Adding a provider

1. Implement the module-level protocol (`STTProvider`, `TTSProvider`,
   `RealtimeProvider`).
2. Register it in the resolver chain (e.g. `get_tts_provider`).
3. Add a flag in `Settings.integration_flags()` so the UI reflects reality.
4. Cover it with tests using mocked HTTP (`httpx` monkeypatching) — the
   existing OpenAI/ElevenLabs tests show the pattern.

## LiveKit worker

`python -m app.voice.livekit_agent` (after `pip install livekit-agents[openai,silero,elevenlabs]`).

`describe_setup()` reports exactly what is missing (credentials and/or the
package). The worker wires Silero VAD → OpenAI STT → the same tool registry →
ElevenLabs/OpenAI TTS into a LiveKit room, creating a `Conversation` row per
room. Without credentials, the module imports safely and refuses to run with a
clear error — it never fakes a connection.


## Provider failover & offline mode (production)

* Slots are stored in `ai_provider_configurations` — Fernet-encrypted with
  `VOXBOOKING_SECRET_ENCRYPTION_KEY` (PBKDF2-390k). Production refuses to store
  credentials without a real key; dev uses a clearly-logged development key.
* Failure classes that trigger failover: auth (401/403), rate limit (429),
  quota (402), timeout, network, provider 5xx. HTTP 400/422 (our bug or caller's
  bug) never switch keys.
* Health per slot: `last_success_at`, `last_error_code`, consecutive failures,
  cooldown (exponential 30s..600s). `usable_slots()` skips disabled/empty/cooling
  slots. Every turn reports `mode`: `online` (primary), `backup` (secondary or
  tertiary) or `offline` (local deterministic engine).
* Persian: STT = Groq `whisper-large-v3` (recommended) or OpenAI `whisper-1`;
  TTS Persian = ElevenLabs multilingual or OpenAI tts. Groq TTS is English-only and
  the WS reports `audio.unavailable` honestly if it is asked for Persian audio.

## Chat + voice share one engine

`ChatService` (app/services/chat.py) persists dialog state in
`conversations.metadata` with typed sentinels for date/time, so multi-worker
deployments never lose a booking flow. The voice engine keeps in-memory handles
(WebSocket lifetime). Both use the same `BookingToolRegistry` (booking + FAQ +
support-ticket tools) and the same `Conversation`/`ConversationMessage` tables.
