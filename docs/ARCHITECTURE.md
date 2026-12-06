# Infinity AI Architecture

## Phase 01 foundation

The Flutter client calls a centralized FastAPI backend. The backend owns provider credentials and routes requests through a normalized asynchronous interface (`complete`, `stream`). Groq and OpenRouter use OpenAI-compatible HTTP APIs; Gemini has a native adapter; Ollama uses its local OpenAI-compatible endpoint and stays disabled unless explicitly enabled. A deterministic mock adapter supports offline development and tests.

Provider selection is configuration driven. In zero-cost mode, Groq is restricted to the two requested GPT-OSS model IDs, Gemini is disabled until a free-tier model has been explicitly confirmed for the account, OpenRouter accepts `openrouter/free` or an explicit free model allowlist, and Ollama must be opted in. Fallback is bounded to configured providers and only occurs on retryable provider errors. No fallback occurs after a tool result is present in conversation history. Quota counters currently live in process memory and are intended as a local guard, not a distributed quota service.

## Phase 04 implementation status

`app/agents/registry.py` reports tool readiness for all 12 logical agents. `app/agents/runtime.py` builds a limited typed tool set from deterministic intent and the authenticated user's permissions. CRM, ERP, reports, knowledge, reminders, fleet, shipment, device, and simulated messaging use local database records. City coordinates are fictional estimates. No live CRM/ERP, SMTP, Meta WhatsApp, Arvato, or SOTI connector is enabled.

The chat request remains one bounded provider tool loop; tool execution is sequential and no durable workflow graph, parallel read scheduler, or user cancellation API is present. Provider failures are normalized into categories and sanitized `provider_usage_events` records. Voice usage has a separate persistent quota ledger. 429 responses are not retried automatically; OpenRouter is excluded as a fallback unless explicitly enabled. See [Phase 04 report](PHASE-04-REPORT.md) and [provider operations](PROVIDERS.md).

Trackers are deterministic database scans, not an external webhook consumer or APScheduler service. They run in one local development/demo process at the configured interval. Notification deduplication is persisted; the short-lived WebSocket ticket and connection registry are in memory and therefore require one process. Only notification events are currently broadcast.

## Phase 05 product surfaces

Flutter now has adaptive mobile, desktop, and wide-web shells over the same authenticated routes, plus an original vector avatar and shared tokens/components. Dashboard, ERP, unanswered-mail, and fleet surfaces call authenticated endpoints that reuse permission-scoped business helpers. No migration was required. A global in-app WebSocket coordinator refreshes unread state, deduplicates notifications, and shows generic optional TTS announcements without speaking private message bodies. Desktop window/tray features use conditional imports; host behavior still requires native verification. See `DESIGN_SYSTEM.md`, `PLATFORMS.md`, and `DESKTOP_COMPANION.md`.

## Target backend layout

- `api/`: versioned routes and schemas.
- `core/`: settings, auth, logging, permissions, and error handling.
- `domain/`: business entities and policy rules.
- `agents/`: 12 logical agents registered with schemas, permissions, adapters, status, and audit hooks.
- `orchestration/`: bounded multi-step workflows and approval gates.
- `providers/`: provider router and normalized provider adapters.
- `integrations/`: mail, CRM, ERP, WhatsApp, location, vehicle, Arvato, and SOTI adapters.
- `services/`: deterministic monitoring, reminders, report generation, and RAG ingestion/retrieval.
- `db/`: SQLAlchemy models, repositories, SQLite demo and PostgreSQL-compatible migrations.

## Agent boundaries

The 12 agents are Infinity Orchestrator, Mail Tracker, Mail Builder, CRM Tracker and Action, ERP Tracker, Location and Distance, Vehicle Tracker, Arvato, SOTI MDM, WhatsApp, Reporting, and Proactive Reminder. They share typed contracts and a registry. Implemented tool calls use allowlisted handlers and never execute arbitrary SQL, shell, or Python. See `docs/AGENTS.md` for per-agent status.

## Data, identity, and approvals

Phase 02 implements SQLite persistence using SQLAlchemy 2.x and versioned Alembic migrations, with a future PostgreSQL path. Four roles are enforced in backend services: Executive, Executive Assistant, Sales Director, and Sales Representative. Queries scope by organization, delegated policy, department, ownership, and customer assignment. Passwords use Argon2 hashes; short-lived JWT access tokens reference revocable server-side sessions, and refresh tokens rotate and are stored only as hashes. Conversations are private to their owner. CRM action previews are persisted with expiry, an integrity hash, idempotency key, and audit record; approval rechecks authorization and writes a single simulated CRM activity in the same transaction. Every demo integration is labeled simulated.

The implemented vertical slices include scoped CRM and ERP reads, prepared CRM tasks/activities, and prepared simulated email replies. A pending action cannot write until its authorized owner approves it; handlers recheck permissions, payload integrity, expiry, idempotency, and persist an audit record. See `docs/ACTION_ENGINE.md`, `docs/DATABASE.md`, and `docs/PERMISSIONS.md`.

## Flutter clients

One Flutter codebase shares models, Riverpod state, Dio API client, GoRouter routes, authentication, chat, approvals, and design tokens. Adaptive web dashboard, mobile sales shell, and desktop companion are separate shells over shared features. Platform-specific window, tray, voice, location, and notification capabilities sit behind adapters and are enabled only where supported.

## Security and cost controls

Secrets remain backend-only. External context is untrusted. Zero-cost mode defaults on; paid model selection fails closed. Provider retries have explicit bounds and must never replay uncertain external writes. Only fictional demo prompts/data may be sent to external model APIs. Ollama binds privately and is an opt-in low-risk fallback. HTTPS is required for eventual remote clients. No VPS deployment is part of Phase 01.

## Phase 06 Windows release boundary

Windows deployment preparation lives in `deployment/windows/`. The backend must use one Uvicorn worker on loopback because tracker, WebSocket ticket state, and login rate limits are process-local. `app.run_backend` fixes one worker and disables reload; an explicit production preflight gates trackers, public origins, trusted proxy/host settings, private storage, and individually rotated demo accounts. The Windows package never migrates/seeds automatically, uses SQLite online backup, and restores only to new paths. Public HTTPS, service identity, Caddy parsing and target-host behavior still require operator verification; scripts are not evidence of deployment.

## Phase 06C Ubuntu deployment boundary

The current prepared Linux target is Ubuntu 24.04 on a user-specified 2 vCPU / 8 GB Hostinger VM. `deployment/linux/` contains local-only systemd/Caddy/service/backup/release scripts. The target uses one Uvicorn worker on loopback, a dedicated unprivileged service user, release symlink, separate `/etc`, `/var/lib`, `/var/backups`, and Flutter static paths, SQLite, and a 2 GB process memory ceiling. It uses Groq GPT-OSS 120B and Whisper with Ollama disabled. No Linux VPS, DNS, TLS, firewall, service, or external provider check was performed. `docs/DEPLOYMENT_LINUX.md` is the operator guide.

## Knowledge and voice limits

Knowledge search is deterministic local lexical ranking over authorized text/Markdown documents; there is no embeddings service or PDF ingestion. Voice uses Turkish Groq Whisper, macOS `say` voice Yelda, Windows SAPI, and Linux `espeak-ng` with a synthetic Turkish voice. Linux voice quality and actual host WAV generation require review; no natural Turkish female voice is guaranteed. Flutter report/knowledge browsing screens exist; target-host behavior and platform builds remain subject to `PLATFORMS.md`.
