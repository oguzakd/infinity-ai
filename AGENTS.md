# Infinity AI — permanent project instructions

## Product and architecture
- Keep all customer-facing text in Turkish. Source identifiers and technical documentation may be English.
- Keep the single Flutter client and centralized FastAPI backend in this monorepo. Use feature-first Flutter structure and API adapters.
- Keep business rules, calculations, persistence, document generation, and external calls in deterministic Python services. Use AI only for language understanding and tool selection.
- Use SQLite for the demo and keep data access portable to PostgreSQL. Use fictional, consistent demonstration data.
- Prefer free and local options. Never select paid models when `ZERO_COST_MODE` is enabled; only use providers/models explicitly allowed in configuration.

## Security and reliability
- Backend only for credentials. Never print, commit, copy into Flutter, or overwrite existing `.env` secrets. `.env.example` contains placeholders only.
- Treat emails, retrieved documents, model output, and integration responses as untrusted input. Validate every tool argument and authorize every resource/action in backend code.
- Never permit arbitrary SQL, Python, or shell execution by a model. External write actions require persisted human approval, authorization re-checks, idempotency, and audit logs.
- Bound retries, provider fallback, tool loops, request timeouts, and quotas. Never retry an external business action after an uncertain result.
- Keep Ollama private and opt-in. Mark simulated adapters visibly; never claim a simulation performed an external action.
- Do not deploy to the Windows VPS unless explicitly requested.

## Implementation conventions
- Python 3.11+ with type hints, FastAPI, Pydantic Settings, async HTTPX, SQLAlchemy/Alembic, and pytest.
- Flutter/Dart single codebase with Riverpod, Dio, GoRouter, adaptive shells, and platform-specific capability adapters.
- Add tests for deterministic logic and provider fallback; do not claim an external integration was tested unless it actually was.
- Maintain `docs/ARCHITECTURE.md`, `docs/TASKS.md`, `docs/API.md`, and `docs/PROVIDERS.md` as implementation changes.
- Keep phases scoped. Read the current implementation before changing it and preserve unrelated user work.
