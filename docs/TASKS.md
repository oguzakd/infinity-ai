# Infinity AI Delivery Checklist

Status legend: `[x]` implemented and locally verified, `[~]` implemented but not verified or externally blocked, `[ ]` not started.

## Phase 01 — foundation and providers

- [x] Repository guidance, six-platform Flutter monorepo scaffold, safe env example, and secret exclusion verified.
- [x] FastAPI app, settings, health endpoint, loopback-only diagnostics, CORS, Turkish chat route.
- [x] Groq, Gemini, OpenRouter, Ollama, and deterministic Mock provider adapters; bounded fallback, sliding-window quota guard, zero-cost gates.
- [x] Flutter Riverpod/Dio/GoRouter client, environment API URL, health screen, and backend-connected Turkish chat.
- [x] Provider selection, free-tier gate, quota, fallback, API health/chat tests.
- [x] Python tests: 11 passed (one upstream Starlette deprecation warning from TestClient/httpx).
- [x] Flutter analyze: no issues; Flutter widget tests: 1 passed.
- [x] Live Groq Turkish completion, Groq mock customer lookup tool execution, Flutter-to-FastAPI-to-Groq chat and health screen verified.
- [~] OpenRouter `openrouter/free` returned HTTP success but an empty assistant text response; Gemini free-tier eligibility was not confirmed and remains disabled. See `docs/PHASE-01-REPORT.md`.

## Phase 02 — identity, persistence, and demo data

- [x] SQLAlchemy entities, versioned Alembic migrations, SQLite setup, deterministic fictional seed/reset command; fresh DB migration and Alembic drift check passed.
- [x] Argon2 password hashing, JWT access tokens, rotating/revocable refresh sessions, login/logout/me, and backend authorization for four roles with organization/department/ownership/customer scopes.
- [x] Persistent private conversations/messages, agent and tool executions, pending actions, approval state, and audit events; bounded LLM context.
- [x] Seed 24 representatives, 150 customers, 320 CRM activities, 48 opportunities, 250 email messages, 85 orders/invoices, 12 vehicles, shipments, 35 devices, products/stock, policies, and 20 knowledge documents. Seed is repeatable and reset requires explicit demo confirmation.
- [x] Six typed SQLite-backed CRM tools; activity creation is preview-only until authenticated approval, then writes once and records audit.
- [x] Turkish Flutter login, in-memory session, refresh/retry, private conversation switching, CRM list/detail, role-aware navigation, and approval UI.
- [x] Python: 24 passed. Flutter analyze: no issues. Flutter tests: 3 passed.
- [x] Platform check: macOS debug build and Flutter Web build passed; macOS and Chrome detected. Android SDK found but Android licenses are unaccepted; Android build not run. iPhone device is not available for pairing. Windows/Linux/iOS runtime not tested.
- [x] Live Groq `crm_search_customers` and `crm_get_open_opportunities` returned scoped fictional DB data; the live CUS-001 approval endpoint wrote exactly one activity and audit record, then rejected duplicate approval. The remaining 3 of 5 requested Groq chat prompts received safe 503 responses; no tool execution occurred for them. Full result and boundaries: `docs/PHASE-02-REPORT.md`.

## Phase 03 — orchestration, approvals, integrations

- [x] Registry/status and typed contracts for all 12 logical agents; permission-filtered tool selection inside a bounded sequential provider tool loop. Durable graph, parallel orchestration, and cancel endpoint remain future work.
- [~] Database-backed CRM and ERP reads; simulated mail search/reply preparation and approved local outbox. Location, vehicle, Arvato, SOTI, WhatsApp, and reporting agents have no dedicated user tools yet.
- [x] CRM activity/task and simulated mail approval flows recheck permission, expiry, payload hash, and idempotency, and persist an audit record.
- [~] Deterministic DB tracker scans, persistent notification deduplication, local WebSocket tickets/push, and executive demo triggers. No external webhook consumer; scheduler and ticket state are single-process.
- [x] Sanitized provider outcome persistence, local diagnostics, quota categorization, and opt-in OpenRouter fallback.
- [x] Flutter agent directory, execution list, unread notification badge, notification list, and reconnecting WebSocket client; analyze clean, 3 widget tests pass, Web release build passes.
- [x] Backend pytest suite: 36 passed; one upstream Starlette TestClient/httpx deprecation warning.

## Phase 04 — knowledge, reports, and voice

- [x] Permission-aware local text/Markdown knowledge retrieval with Turkish-aware chunk search, source references, bounded context, and authorization filtering before model access.
- [x] Turkish push-to-talk/hold UI, Groq Whisper adapter, upload/duration validation, configurable quotas, persistent usage, and temporary-file cleanup.
- [x] Deterministic scoped PDF/XLSX generation with private artifact metadata, real downloadable files, and attachment references.
- [x] macOS native Turkish TTS (`say`, Yelda), playable WAV endpoint, Flutter playback/stop/mute controls, and visible voice states.
- [x] Persisted reminder prepare/update/cancel through action approval; own reminder list, completion, Istanbul time previews, and tracker dedupe.
- [x] Live Groq CRM read, CRM+ERP query, CRM prepare→single approval→audit/duplicate rejection, simulated mail draft, and PDF+XLSX workflow. No external mail was sent.
- [x] Location, vehicle, shipment, MDM, and executive-only simulated WhatsApp tools against fictional records with permissions; report attachment validation on simulated mail/WhatsApp.
- [x] Flutter report list/create/authenticated download and source-referenced knowledge browser; Flutter analyze clean and five tests pass.
- [~] Flutter Web release and macOS debug builds pass (macOS minimum 10.15.4). Android/iOS/Windows/Linux builds and a physical-microphone Flutter session were not verified.
- [~] Real Windows Server Turkish TTS, SMTP, Meta WhatsApp, and external CRM/ERP connectors are not configured.
- [x] Backend test suite and Alembic checks passed; full results in `docs/PHASE-04-REPORT.md`.

## Phase 05 — cross-platform product and demo hardening

- [x] Shared design tokens/components, Turkish responsive executive web/mobile/desktop shells, scoped dashboard and business screens, avatar states, chat Markdown/agent metadata/retry and approval preview.
- [x] Global WebSocket notifications with bounded reconnect, unread refresh, deduplication, generic opt-in voice announcement, and desktop companion/tray adapters.
- [x] Turkish Windows SAPI adapter and local voice verification script; target Windows voice availability and licensing remain unverified.
- [x] Phase 05 design/platform/desktop/demo docs, API routes and acceptance checklist.
- [x] Backend pytest: 54 passed. Alembic check: no new schema operations.
- [x] Flutter analyzer: no issues. Flutter unit/widget tests: 8 passed.
- [x] Flutter Web release and macOS debug builds passed after the final changes.
- [x] iOS simulator debug build passed; deployment target is 13.4 to satisfy `file_saver_ffi`.
- [~] Android SDK licenses are unaccepted. Windows/Linux builds and all physical microphone/tray/TTS behavior require target-host verification.
- [~] Manual GitHub CI workflows were not enabled: this checkout has no configured Git remote/account context to verify the user's free Actions allowance.
- [x] No VPS deployment, database reset, or external delivery. Deployment remains out of Phase 05.

## Local commands

Backend: see `README.md` for the complete setup. Apply schema with `alembic upgrade head` and seed using `python scripts/seed_demo.py`; reset is opt-in and demo-only.

Flutter Web: from `infinity_app/`, `flutter pub get && flutter run -d chrome --web-port 8080 --dart-define=API_BASE_URL=http://127.0.0.1:8000`. The fixed port is in local CORS allowlist. macOS desktop: `flutter run -d macos --dart-define=API_BASE_URL=http://127.0.0.1:8000`.

## Phase 06 — release preparation and Windows deployment

- [x] Audited repository state, branch/remotes, ignored secrets/data, Python package, Flutter lockfile, settings, database/report paths, and existing Windows script. No Git remote is configured; no secret values were printed.
- [x] Added idempotent Windows preflight, backend install/start/stop/restart/status/health, a Task Scheduler monitor that retries an absent process, SQLite online backup/restore, and Turkish SAPI verification instructions. Scripts are prepared only; none ran on a Windows host.
- [x] Reviewed current Caddy Windows service, HTTPS challenge, request-size and license documentation; created a placeholder-only reverse-proxy template. No Caddy binary/config was applied.
- [x] Documented deployment, security boundary, backup/restore, honest platform matrix, final demo checklist, and Phase 06 status.
- [~] Remote deployment is not authorized by available host inputs and has not been attempted. VPS hostname/access, public IP/DNS, reverse proxy, certificate plan, and deployment account are not available in this checkout.
- [x] Phase 06B added explicit production tracker startup through the single-worker runner, operator-only Argon2 demo-password rotation, account/source login throttling, trusted proxy parsing, and production configuration preflight.
- [x] Caddy template now denies provider diagnostics, internal shutdown, health/docs, demo-event routes and private/source paths; the template is not yet validated on Windows.
- [~] Groq credentials/account quota, target Windows Turkish voice availability, and runtime service identity remain unverified.
- [ ] Windows remote smoke tests, HTTPS, firewall, service startup, backup/restore rehearsal, desktop builds, physical device checks, and live end-to-end acceptance require target hosts/operator inputs.
- [x] Phase 06B regression results and the remaining target-host acceptance checklist are recorded in `docs/PHASE-06B-REPORT.md`; no Windows runtime result is inferred from local work.

## Phase 06C — Ubuntu Linux deployment migration

- [x] Added Ubuntu 24.04 / Python 3.12 release, service, preflight, dependency, migration, explicit seed, health, backup/restore, update/rollback, Caddy, and systemd timer artifacts under `deployment/linux/`.
- [x] Added dedicated unprivileged service identity, persistent private data/config/report/backup paths, hardened single-worker unit, local-only API listener, and resource limits for the user-specified 2 vCPU / 8 GB VM.
- [x] Added Linux `espeak-ng` TTS provider with bounded subprocess, argument validation and PCM WAV validation; macOS and Windows adapters are retained.
- [x] Built the Flutter Web release for `https://infinity.orvantalaskir.com`, packaged 42 static files with SHA-256, and added safe versioned Web publish/rollback scripts.
- [x] Audited the working tree plus all Git object blobs, including Codex snapshot refs and unreachable objects, before any push. Ignored local credential/data files remain unstaged.
- [x] Updated Linux deployment, architecture, API/provider, platform, backup, task, and release docs. Added mocked adapter coverage.
- [~] No VPS, SSH/Git push, DNS, TLS, firewall, Caddy service, or live Groq connection was accessed. Ubuntu shell/systemd/Caddy runtime validation remains pending.
- [~] Real `espeak-ng` synthesis cannot be verified on this Mac because `espeak-ng` is not installed; the Ubuntu target script generates and validates a real WAV. The selected voice is synthetic, not a verified natural Turkish female voice.
