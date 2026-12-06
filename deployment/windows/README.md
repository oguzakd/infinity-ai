# Windows Server deployment package

These scripts prepare a Windows Server 2022 demonstration installation. They have not been executed on the target VPS. Remote work requires confirmed operator access, a known hostname/HTTPS plan, and explicit deployment authorization. Do not use these files as evidence of a completed deployment.

## Release layout and invariants

Use a new, versioned, private release directory for each package. `install_backend.ps1` must run from that extracted source root and installs dependencies without copying or replacing source files, migrating, or seeding. Create the private `.env` in `backend\.env` from the placeholder-only `backend.env.example` with restrictive NTFS ACLs; never commit completed values. Put the SQLite database and reports under separate non-public data directories and configure absolute paths. Never put `.env`, SQLite files, logs, backups, or reports under Flutter Web static hosting.

The packaged `app.run_backend` starts one Uvicorn worker bound to `127.0.0.1`, with reload and access logs disabled; do not expose port 8000. Production startup runs an operator preflight, disables API docs, validates public origins/hosts and private storage, and requires every active demo account to have been individually rotated. `TRACKERS_ENABLED=true` is supported only with `DEMO_MODE=true` and this single-worker runner. Uvicorn uses `logging.ini`, which rotates the main log at 10 MiB and retains five files; launcher streams are separate and need operator retention/ACL review.

`install_service.ps1` registers a Windows Task Scheduler startup task running `monitor_backend.ps1` under an explicitly entered account. The monitor checks health every 15 seconds and restarts an absent backend; it does not replace an unhealthy process or an unknown process holding the port. Task Scheduler restarts the monitor if its own process exits. Use a dedicated low-privilege account with read access to the private config/data and write access only to logs/data. Validate the account's network access for Groq. The script does not change firewall rules, install a reverse proxy, enable IIS, issue certificates, or modify other services.

`stop_backend.ps1` pauses the monitor, verifies the PID command line, calls a loopback-only token-gated shutdown route, and allows Uvicorn up to 20 seconds to drain requests and cancel the tracker. A bounded force-stop fallback applies only after the shutdown request was accepted and the same runner PID is still present. The route is blocked by the public Caddy template. This Windows process behavior still needs target-host verification; SQLite transactions commit or roll back through normal request teardown.

## Local package checks

Run from an extracted release on the target Windows host:

```powershell
Set-ExecutionPolicy -Scope Process RemoteSigned
.\deployment\windows\preflight.ps1
.\deployment\windows\test_turkish_tts.ps1
```

Use the latest Python 3.14.x (3.14.9 at this report date) as the Windows target; it remains in bugfix support through 2030 and has a Windows installer. Python 3.12 is the runtime used for development verification. Python 3.15 is not tested and package metadata rejects it. Verify the selected runtime, disk space, listeners, Ollama loopback reachability, Windows Server version, and SAPI under the service identity. Install dependencies and smoke-test 3.14 on target before acceptance. See the [Python 3.14.9 Windows release](https://www.python.org/downloads/release/python-3149/) and [version status](https://devguide.python.org/versions/). Do not install a voice binary from an unverified source.

## Installation and startup

Extract each source package into a new versioned release directory first. Pass that same existing directory as `InstallRoot`; the script installs the venv under its backend folder and does not copy or replace application files.

```powershell
.\deployment\windows\install_backend.ps1 -InstallRoot 'C:\InfinityAI\releases\phase06-<release-id>'
# Securely create backend\.env from .env.example and edit it locally on the server.
# Set exact public origin/host and trusted proxy fields; set absolute DATABASE_URL and REPORT_STORAGE_PATH.
# Keep database/report locations outside public web roots and create them with service identity ACLs.
& '.\deployment\windows\healthcheck.ps1' -BaseUrl 'http://127.0.0.1:8000'
```

Create a fresh fictional DB only after reviewing current data paths and confirming the target is empty. Commands are run in `backend`:

```powershell
Set-Location 'C:\InfinityAI\releases\phase06-<release-id>\backend'
$env:APP_ENV = 'test' # one-time seed guard only; backend service remains stopped
$env:TRACKERS_ENABLED = 'false'
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe scripts\seed_demo.py
Remove-Item Env:APP_ENV, Env:TRACKERS_ENABLED
```

Run these only for a confirmed new empty database. Never seed/reset an existing database. Changing `DEMO_USER_PASSWORD` does not rotate existing hashes. Before exposure, run `python -m app.operator_cli rotate-demo-password --organization-code <DEMO_ORG_CODE> --email <ACCOUNT_EMAIL>` once per active demo account. The command prompts with hidden input and revokes active refresh sessions. Run `python -m app.operator_cli validate-deployment` after rotations and before service startup.

```powershell
Set-Location 'C:\InfinityAI\releases\phase06-<release-id>\backend'
& '.\.venv\Scripts\python.exe' -m app.operator_cli list-demo-users-needing-rotation
& '.\.venv\Scripts\python.exe' -m app.operator_cli rotate-demo-password --organization-code INFINITY-DEMO --email ceo@infinity.demo
& '.\.venv\Scripts\python.exe' -m app.operator_cli validate-deployment
```

Repeat the rotate command for each account printed by the list command. Each invocation prompts twice with hidden input. Do not add a password command-line option or redirect prompt input to a file.

```powershell
.\deployment\windows\start_backend.ps1 -InstallRoot 'C:\InfinityAI\releases\phase06-<release-id>'
.\deployment\windows\status.ps1 -InstallRoot 'C:\InfinityAI\releases\phase06-<release-id>'
.\deployment\windows\stop_backend.ps1 -InstallRoot 'C:\InfinityAI\releases\phase06-<release-id>'
.\deployment\windows\restart_backend.ps1 -InstallRoot 'C:\InfinityAI\releases\phase06-<release-id>'
```

Set up startup only after account ACLs and runtime are verified:

```powershell
.\deployment\windows\install_service.ps1 -InstallRoot 'C:\InfinityAI\releases\phase06-<release-id>' -TaskName 'InfinityAI-Backend-phase06-<release-id>'
Get-ScheduledTask -TaskName 'InfinityAI-Backend-phase06-<release-id>'
.\deployment\windows\uninstall_service.ps1 -InstallRoot 'C:\InfinityAI\releases\phase06-<release-id>' -TaskName 'InfinityAI-Backend-phase06-<release-id>' -WhatIf
```

## Backups and recovery

The backup uses Python SQLite's online backup API (safe with WAL and active writes), runs `PRAGMA integrity_check`, records the Alembic revision, and copies private report files. Store destination on a protected volume and retain copies off-host according to the operator's policy.

```powershell
.\deployment\windows\backup.ps1 -DatabasePath 'C:\InfinityAI\data\infinity.db' -ReportsPath 'C:\InfinityAI\reports' -Destination 'D:\InfinityAI-backups\backup-<timestamp>'
```

Restore only to new empty target paths. The script refuses overwrite and checks integrity. Stop the app before switching the environment to restored paths, then verify migration revision, report metadata, authentication, and health. Preserve the current database until acceptance.

```powershell
.\deployment\windows\restore.ps1 -BackupDirectory 'D:\InfinityAI-backups\backup-<timestamp>' -TargetDatabase 'C:\InfinityAI\restore-check\infinity.db' -TargetReports 'C:\InfinityAI\restore-check\reports' -ConfirmRestore -WhatIf
```

## Public HTTPS boundary

No domain, DNS name, public IP, existing reverse proxy, or certificate was supplied. Therefore this package does not expose public ports. `Caddyfile.example` is a placeholder-only candidate; validate it against the installed Caddy version and actual Web root before use. Official Caddy documentation describes Windows service options and Apache-2.0 licensing. Default ACME HTTP/TLS-ALPN validation needs external ports 80/443; DNS challenge requires provider credentials/configuration. Before remote release, inspect existing listeners and websites, confirm the operator's HTTPS hostname and DNS control, configure SPA fallback and `/api` plus `/api/v1/events` WebSocket proxying, and block `/api/v1/providers/diagnostics` and all private paths at the public edge. Keep Ollama `11434`, Uvicorn `8000`, RDP, and existing firewall rules untouched. Do not use public HTTP for authentication.

## Windows TTS under the service identity

Use the Task Scheduler UI to run `deployment\windows\test_turkish_tts.ps1` once as the exact backend service identity, with a new protected output path in a private diagnostics directory. Review the Turkish WAV, then delete it. The script only enumerates enabled `tr-TR` SAPI voices and generates a short test file; it does not install voices. If the identity has no usable Turkish voice, set `VOICE_TTS_ENABLED=false`; text chat and reports remain available. See `docs/TURKISH_TTS_WINDOWS.md` for the UI sequence.

## Remaining Windows-specific checks

- The Caddyfile has not been parsed by a Windows Caddy binary; matcher compatibility and TLS need target testing.
- NTFS ACLs and scheduled-task identity behavior require Windows verification.
- No Windows Server, service-account, Turkish SAPI voice, HTTPS, firewall, or remote smoke test has been performed.
- Do not set report paths relative to the static Web directory. API URL is compiled into Flutter with `--dart-define=API_BASE_URL=https://<approved-host>`; same-origin-relative API URL behavior is not implemented/verified.

For exact status and remaining operator inputs see `docs/DEPLOYMENT_WINDOWS.md`, `docs/SECURITY_CHECKLIST.md`, and `docs/PHASE-06-REPORT.md`.
