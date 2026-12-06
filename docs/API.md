# API

Deployment note: `/health` is reserved for local operator health checks and the supplied public Caddy template denies it. `/api/v1/providers/diagnostics` is restricted by the app to loopback peers and is also blocked at the example edge. Do not expose Uvicorn directly; route HTTPS and WebSocket upgrades through a verified reverse proxy. Login failures are limited in-process by bounded source and account windows; production must use the single-worker runner and explicitly configure trusted proxy CIDRs.

Local base URL: `http://127.0.0.1:8000`. Business routes require a bearer access token. `/health` is reserved for local operator checks and returns service/environment details; the public Flutter status card uses `GET /api/v1/health`, which returns only `{"status":"ok"}`. Provider diagnostics remain loopback-only.

## Authentication

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/auth/login` | Email/password login; returns access token, rotating refresh token, expiry, and current user. |
| POST | `/api/v1/auth/refresh` | Rotates a valid refresh token and revokes its predecessor. |
| POST | `/api/v1/auth/logout` | Revokes the authenticated session. |
| GET | `/api/v1/auth/me` | Returns identity and role from the authenticated session. |

Tokens are carried in `Authorization: Bearer <access_token>`. The API derives user and role from the verified session; it does not accept client-supplied identity for authorization.

## Conversations and chat

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/conversations` | Create a private conversation. Body: `{"title":"Yeni konuşma"}`. |
| GET | `/api/v1/conversations` | List the caller's non-archived conversations (`include_archived=true` includes archived). |
| GET | `/api/v1/conversations/{id}` | Retrieve the caller's conversation and messages. |
| PATCH | `/api/v1/conversations/{id}` | Rename with `title`, archive/restore with `archived`. |
| POST | `/api/v1/chat` | Persist a user message, route to configured provider/tools, persist the assistant result. Optional `conversation_id`; otherwise creates a conversation. |

Chat context is bounded by `CONVERSATION_CONTEXT_MESSAGES` and a character budget. Each message records provider/model and usage metadata when available. Only the authenticated user's conversations are accessible.

## Simulated CRM

All responses identify the mode as `SIMULATED CRM — DATABASE BACKED`.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/crm/customers?q=&limit=&offset=` | List only customers visible to the caller. |
| GET | `/api/v1/crm/customers/{customer_id}` | Customer detail, by internal or demo external ID. |
| GET | `/api/v1/crm/customers/{customer_id}/activities?limit=` | Permission-filtered activity history. |
| GET | `/api/v1/crm/opportunities/open?limit=` | Visible open opportunities. |
| GET | `/api/v1/crm/tasks/my?overdue_only=&limit=` | Caller-owned tasks. |
| GET | `/api/v1/crm/actions?include_completed=` | Caller's pending actions, or all their action states. |
| POST | `/api/v1/crm/actions/{id}/approve` | Rechecks permission and integrity, then atomically records the simulated CRM activity and audit event. |
| POST | `/api/v1/crm/actions/{id}/reject` | Rejects the caller's pending action without a CRM write. |

The registry exposes scoped CRM customer/activity/opportunity/task reads, overdue tasks, upcoming visits, sales pipeline, and prepare-only task/activity writes. Approval is required before a task or activity is written. Repeated or concurrent approvals cannot create a second record.

## Reports, knowledge, voice, and reminders

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/reports?report_type=sales` | Generate a scoped PDF or XLSX using `file_format`, `date_from`, and `date_to`. |
| GET | `/api/v1/reports` | List the caller's generated report artifacts. |
| GET | `/api/v1/reports/{id}` | Retrieve caller-owned report metadata. |
| GET | `/api/v1/reports/{id}/download` | Authenticated, owner-scoped download; storage remains outside static paths. |
| GET | `/api/v1/knowledge?q=&limit=` | List only authorized knowledge documents. |
| GET | `/api/v1/knowledge/search?q=&limit=` | Local permission-filtered lexical retrieval with source references. |
| GET | `/api/v1/knowledge/{id}` | Retrieve one authorized document. |
| POST | `/api/v1/voice/transcribe` | Authenticated multipart PCM WAV upload; returns Turkish text/provider/mode. |
| POST | `/api/v1/voice/synthesize` | Authenticated JSON `{"text":"..."}`; returns playable WAV. |
| GET | `/api/v1/reminders` | List caller's open reminders (`include_completed=true` includes terminal rows). |
| POST | `/api/v1/reminders/prepare` | Prepare a reminder with `title`, offset-bearing ISO `due_at`, and optional `customer_id`; approval required. |
| POST | `/api/v1/reminders/{id}/complete` | Mark the caller's reminder complete. |

The existing `/api/v1/crm/actions/{id}/approve` endpoint also approves reminder and simulated WhatsApp actions, with current authorization, expiry, integrity, and idempotency checks. A generated report can be attached to an approval-gated simulated mail reply or WhatsApp document preview; neither sends externally.

TTS provider is selected on the backend (`macos_say`, `windows_sapi`, or `linux_espeak`); on Linux, `espeak-ng` generates a synthetic local PCM WAV with a bounded process timeout. Provider availability and voice quality depend on the server OS and installed voice data. Never expose the private report directory to static hosting.

## Phase 05 dashboard, ERP, email, and fleet reads

These authenticated read routes reuse existing permission-scoped fictional records; they do not add tables or connect external systems.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/dashboard/summary` | Role-scoped order/opportunity/task/mail/stock/shipment/device and own pending-approval summary; sections report availability and simulation mode. |
| GET | `/api/v1/erp/summary` | Existing simulated ERP summary. |
| GET | `/api/v1/erp/orders?status=&limit=` | Visible fictional orders. |
| GET | `/api/v1/erp/critical-stock` | Visible fictional low-stock rows. |
| GET | `/api/v1/erp/receivables?overdue_only=&limit=` | Visible fictional invoice rows. |
| GET | `/api/v1/mail/unanswered` | Permission-filtered unanswered fictional threads. |
| GET | `/api/v1/mail/threads/{thread_id}` | One visible fictional thread. |
| POST | `/api/v1/mail/replies/prepare` | Prepare an approval-gated simulated reply; no SMTP call. |
| GET | `/api/v1/fleet/customers` | Visible customer names with fictional city-center map anchors. |
| GET | `/api/v1/fleet/vehicles` | Authorized simulated vehicle/location rows. |
| GET | `/api/v1/fleet/shipments` | Authorized simulated shipment rows. |
| GET | `/api/v1/fleet/devices/offline` | Authorized simulated offline device rows. |

Dashboard order totals are not recognized revenue or payments. Fleet coordinates are approximate fictional anchors, not GPS or road routing.

## Agents, ERP, email, and notifications

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/agents` | Return the 12 registered logical agents, actual tool availability, integration mode, permissions, and real execution counts. |
| GET | `/api/v1/agents/executions?limit=` | Return the caller's own persisted agent execution history. |
| GET | `/api/v1/notifications?unread_only=&limit=` | List the caller's organization scoped notifications and unread count. |
| PATCH | `/api/v1/notifications/{id}/read` | Mark the caller's notification read. |
| POST | `/api/v1/events/ticket` | Issue a one-use, short-lived, in-memory WebSocket ticket bound to the authenticated user and organization. |
| WS | `/api/v1/events?ticket=` | Receive user-scoped `new_notification` events. Reconnect by requesting a fresh ticket. |
| POST | `/api/v1/demo/events/{event_type}` | Executive-only deterministic demo trigger (`overdue_task`, `critical_stock`, `delayed_shipment`, `offline_device`, `customer_email`). Development/test demo mode; production additionally requires `DEMO_EVENT_TRIGGERS_ENABLED=true`, and the supplied public Caddy template denies this path by default. |
| GET | `/api/v1/providers/diagnostics` | Loopback diagnostics plus recent sanitized provider usage/error events. Does not make provider calls. |

The ERP tools read local fictional stock, order, receivables, and sales data. Mail tools read scoped local fictional threads and prepare replies only to `.invalid` demo senders. Approving a prepared reply writes a simulated local outbox record; it never sends email externally. See [agent catalog](AGENTS.md), [action engine](ACTION_ENGINE.md), and [tracker engine](TRACKER_ENGINE.md).

## Platform endpoints

- `GET /health`: service status.
- `GET /api/v1/providers/diagnostics`: local loopback diagnostics, never returns credentials or makes provider calls. If configured, requires `X-Diagnostics-Token`.

See [database setup](DATABASE.md), [permissions](PERMISSIONS.md), and the [Phase 03 report](PHASE-03-REPORT.md). No external CRM, ERP, mail, or WhatsApp writes are implemented.
