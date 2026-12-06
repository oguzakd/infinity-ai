# Database setup

The application uses SQLAlchemy 2.x models and Alembic migrations. SQLite is the local demo database; the schema uses portable SQL types and string identifiers to ease a later PostgreSQL move. SQLite foreign keys are enabled, with a busy timeout and WAL mode for local concurrency. Tables are never created by application startup; apply versioned migrations explicitly.

## Initialize and inspect

From `backend/` with its virtual environment active:

```bash
alembic upgrade head
alembic current
alembic check
python scripts/seed_demo.py
```

`DATABASE_URL` defaults to `sqlite:///./infinity.db` (relative to the backend working directory). Use an absolute SQLite URL for an isolated test database, or a PostgreSQL URL with an appropriate SQLAlchemy driver in a later environment. Keep local database files out of version control.

## Demo seed and reset

The deterministic seed is idempotent. It creates only fictional Infinity demo organization data and hashes the configured demo password. Reset is never automatic and requires all of:

```bash
DEMO_MODE=true
APP_ENV=development
python scripts/seed_demo.py --reset --confirm-demo-reset
```

Reset deletes only the row-marked `INFINITY-DEMO` organization and its related records. It refuses to run without explicit confirmation or outside development/test demo mode. Back up any database before manually changing its content. Do not use demo credentials or reset behavior for production data.

## Demo user

`DEMO_USER_PASSWORD` configures the shared local seed password; if omitted, the development-only default is `InfinityDemo2026!`. Demo addresses are `ceo@infinity.demo`, `assistant@infinity.demo`, `director.marmara@infinity.demo`, `director.ege@infinity.demo`, and `rep.001@infinity.demo` through `rep.024@infinity.demo`. Set a different secret in local backend configuration before sharing the demo. Passwords are stored as Argon2 hashes, never as plaintext.

## Tables

Identity/access: `organizations`, `departments`, `users`, `auth_sessions`, `permission_policies`.

CRM: `customers`, `customer_assignments`, `contacts`, `crm_activities`, `sales_opportunities`, `sales_tasks`, `customer_visits`.

ERP: `products`, `stock_records`, `orders`, `order_items`, `invoices`.

Mail and tracking: `email_accounts`, `email_threads`, `email_messages`, `email_attachments`, `vehicles`, `vehicle_locations`, `shipments`, `managed_devices`.

Assistant and knowledge: `conversations`, `messages`, `agent_executions`, `tool_executions`, `pending_actions`, `notifications`, `provider_usage_events`, `voice_usage_events`, `reminders`, `audit_logs`, `report_artifacts`, `whatsapp_outbox`, `knowledge_documents`, `document_metadata`, `document_access_scopes`.

Notifications record source agent, event type, related record, severity, deduplication fingerprint, resolution state, integration mode, and structured event metadata. A unique organization/user/fingerprint key prevents duplicate tracker events. Provider usage rows store normalized, secret-free request outcomes; they do not contain prompts or raw provider bodies.

Migrations are in `migrations/versions/`; current head: `7c2f4b1a9d30` (reports, voice usage, reminder customer links, attachment metadata, and simulated WhatsApp outbox). The migrations are additive and fresh-DB plus configured local SQLite upgrades and Alembic drift checks passed. Seed implementation is in `app/db/seed.py` and CLI in `scripts/seed_demo.py`.
