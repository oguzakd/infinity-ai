# Infinity AI — Phase 02 report

Tarih: 2 Aralık 2026

## Sonuç

Phase 02 implementation is complete locally: versioned SQLite persistence, four-role authentication/authorization, deterministic fictional enterprise data, durable private conversations and execution records, and a database-backed simulated CRM approval flow. Phase 01 provider routing and Flutter chat were retained. No VPS deployment, paid provider, or real CRM/mail/WhatsApp/ERP integration was introduced.

## Veritabanı ve örnek veri

34-table initial Alembic revision is `471d203b25d8`; revisions `c7f5406e4029` and `8b1e2c7a9d45` add the tool/action association and normalize legacy enum values (current head). A fresh SQLite database upgraded successfully through all three revisions; `alembic check` reported no new upgrade operations. SQLite foreign keys, busy timeout, and WAL are enabled. App startup does not auto-create schema. The latest migration corrected enum strings in preexisting local demo activity rows without deleting them.

The deterministic, idempotent seed contains: 1 organization, 2 departments, 1 executive, 1 assistant, 2 directors, 24 sales representatives, 150 customers/contacts, 320 CRM activities, 48 opportunities, 60 tasks, 30 visits, 250 email messages, 85 orders and invoices, 20 products, 12 vehicles, 40 shipments, 35 devices, and 20 knowledge documents, plus stock, email threads/accounts, policies, and related records. Seeded scenarios include overdue tasks/invoices, upcoming visit, critical stock, delayed shipment, unanswered email, opportunity follow-up, and offline device. All names/content/addresses are fictional; external email domains use `.invalid`.

Reset is explicit: `DEMO_MODE=true`, `APP_ENV=development` (or test), and `python scripts/seed_demo.py --reset --confirm-demo-reset`; it targets only the marked demo organization. It never runs at startup.

## Kimlik ve izinler

Argon2 password hashes, short-lived JWT access tokens, database-backed refresh sessions with hashed opaque refresh tokens, single-use rotation, revocation, expiration, and authenticated `/me` are implemented. Login failure uses a uniform credential error. Chat, CRM, actions, and conversation endpoints require authentication. Backend permission functions constrain by organization, delegated policy, department, assignment, ownership, and conversation/action owner. Detailed matrix: `docs/PERMISSIONS.md`.

Demo login: `rep.001@infinity.demo`; local default seed password `InfinityDemo2026!`, configurable with `DEMO_USER_PASSWORD`. This is a development-only shared demo credential; change it before sharing and never reuse it in production.

## CRM, onay ve kalıcılık

Six typed tools (`crm_search_customers`, `crm_get_customer`, `crm_get_customer_activities`, `crm_get_open_opportunities`, `crm_get_my_tasks`, `crm_prepare_create_activity`) query SQLite and enforce caller scope. The activity prepare tool creates an expiring pending action and preview only; approval checks the current authorization and immutable payload hash, then writes one `CRMActivity` and an audit event in a database transaction. Repeated approvals return conflict and do not duplicate the record. The integration is labeled `SIMULATED CRM — DATABASE BACKED`.

Conversations, user/assistant messages, provider/model/usage data, agent/tool executions, pending actions, and audit events are persisted. LLM context is bounded by settings. Messages remain private to the authenticated owner. Flutter session tokens are kept in memory (including Web); app reload requires logging in again.

## Test and platform results

- Backend automated suite: **24 passed**, one upstream Starlette `TestClient`/httpx deprecation warning.
- Migration: fresh database `alembic upgrade head` passed through `8b1e2c7a9d45`; `alembic current` reports that head. `alembic check`: no drift. Existing seeded CRM activity query also passed after enum normalization.
- Flutter `analyze`: no issues. Flutter widget tests: **3 passed**.
- Flutter Web: `flutter build web` passed; Chrome detected. Served the built app locally, signed in as the demo representative, confirmed the role label and persisted Groq conversation history rendered.
- macOS desktop: `flutter build macos --debug` passed using Xcode 26; one Xcode script-phase dependency warning remains.
- Android: SDK 36 and Java 17 detected, but Android licenses are not accepted. `flutter doctor` requests `flutter doctor --android-licenses`; Android build was not run.
- iPhone: a wireless iPhone appears in discovery but is not available for connection (device unavailable/Developer Mode or network pairing condition); no iOS run was claimed. Windows/Linux not run.
- Live Groq: `crm_search_customers` and `crm_get_open_opportunities` completed through `openai/gpt-oss-120b` against SQLite; the model returned scoped fictional customer/opportunity results. The other three of five requested chat prompts returned the API's safe HTTP 503 and produced no tool executions; the underlying task, activity, and prepare tools have local automated tests. No provider cause is asserted because the API intentionally returns a generic error.
- Approval flow: prepared a fictional `CUS-001` visit using the same CRM prepare service as the tool, verified activity count unchanged (3), approved it through the authenticated API (200), verified exactly one new SQLite activity (4 total) and one audit row, then repeated approval (409). This live approval smoke did not originate from a successful Groq prepare call.

## Çalıştırma

```bash
# Backend terminali
cd /Users/oguzhan/Desktop/infinity-ai/backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
alembic upgrade head
python scripts/seed_demo.py
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

```bash
# Flutter Web terminali
cd /Users/oguzhan/Desktop/infinity-ai/infinity_app
flutter run -d chrome --web-port 8080 --dart-define=API_BASE_URL=http://127.0.0.1:8000
```

## Bilinen sınırlar ve Phase 03

Provider quota counters remain process-local. Flutter stores the session only in memory and asks for sign-in after restart. Assistant grants and executive-only capabilities are limited to the included policy model; user administration and WhatsApp are not yet implemented. Tool execution currently uses the compact CRM registry, not the full 12-agent orchestration system. Integrations are demo-only. Android is blocked on SDK license acceptance; iOS device connectivity is unavailable. Gemini eligibility remains unconfirmed, OpenRouter's earlier free route returned empty assistant text, and Ollama remains disabled. The final Groq prompt set partially completed (2 successful tool calls, 3 safe 503 responses); repeat the remaining end-to-end prompts only when provider quota/availability permits. See `docs/PROVIDERS.md`.

Recommended Phase 03: build a typed agent registry and bounded orchestration around the existing execution records; add simulated ERP/mail/vehicle/device adapters; extend approvals and notifications using the existing persistence; keep external writes disabled and cost limits unchanged.
