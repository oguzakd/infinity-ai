# Phase 06C — Ubuntu Linux deployment migration

## Implemented locally

- Added a deployment path for the user-reported Hostinger KVM 2 / Ubuntu 24.04.5 target (`srv2245596`, 2 vCPU, 7.8 GiB RAM, ~95 GB available, Python 3.12.3) with one loopback Uvicorn worker, SQLite, no Ollama, Groq GPT-OSS 120B and Groq Whisper configuration.
- Added Linux preflight, dependency/release setup, env validation, migration, explicit fresh-demo seed, service operations, local health, systemd, Caddy, backup/restore, TTS verification, release switch/rollback, and daily backup timer files under `deployment/linux/`.
- Added a Linux `espeak-ng` TTS adapter using argument-list subprocess invocation, bounded timeout, settings-validated voice id and PCM WAV validation. Existing macOS `say` and Windows SAPI adapters are retained. Added mocked adapter tests.
- Documented private code transfer, permanent data/config paths, release and restore steps, proxy/TLS setup, security limits, cost policy, and target-host acceptance in `docs/DEPLOYMENT_LINUX.md`.
- Updated project architecture, API, provider, platform, voice, backup, task, release and README documentation.
- Configured `infinity.orvantalaskir.com` in backend and Caddy templates and documented the Flutter origin/API/WebSocket conventions.
- Prepared read-only SSH Deploy Key instructions for the new private GitHub repository; no key or remote was created and no commit/push occurred.
- Built and packaged the Flutter Web release for the approved HTTPS origin. Archive: `infinity_app/build/infinity-ai-web-20261206.tar.gz`; SHA-256: `a4f18382fe1d5fdd7931253845e51885008394bf7d578bdacfaac0ff91c636e3`. The Caddy static root uses an atomic versioned Web release symlink with publish/rollback scripts.

## Deployment boundary

No VPS, DNS, firewall, Caddy, systemd service, remote package registry or live Groq endpoint was accessed. No deployment, upload, Git push, DB migration/seed, or credential creation occurred. Hostinger specs were supplied as verified by the user but were not independently probed. Caddy and TTS templates still require validation on Ubuntu 24.04 before public use.

## Pre-push artifact audit

The working tree has zero tracked/staged project files and zero conventional commits. Two Codex snapshot refs and all reachable/unreachable Git blobs were scanned; no provider-token pattern or private-key block was found in Git blobs. Credential-like assignments were confined to templates/test fixtures. The working tree contains an ignored local `backend/.env` with a credential-like value, SQLite files, private PDF/XLSX reports and a diagnostics ZIP. Current ignore rules exclude these, and the Linux source staging script excludes them. Nothing was staged or pushed. Rerun a full scan after staging and before any future push.

## TTS decision and limitation

Ubuntu 24.04 provides the `espeak-ng` package. Linux uses its Turkish voice with `tr+f2` as a configurable female voice variant. This is clearly marked synthetic and is not a verified natural Turkish female voice. No Piper model was bundled: Piper's upstream engine license and each model's separate data license require review, and the upstream commercial-use list does not establish a cleared Turkish female model. The current Mac lacks `espeak-ng`, so actual Linux WAV synthesis cannot be truthfully reported from this host; run `deployment/linux/test-turkish-tts.sh` on the VPS and listen to the output before enabling it.

## Verification

Local verification completed:

- Backend pytest: 66 passed; one upstream Starlette/httpx deprecation warning.
- Alembic upgrade to head and `alembic check` passed against a temporary SQLite DB; no model drift was reported. No project DB was changed.
- Flutter Web release build passed for the approved origin; 42 files. Flutter analyze passed and all 8 Flutter tests passed.
- Public `/api/v1/health` for the Flutter status screen returns only generic status; local `/health` remains blocked at the public edge.
- Web archive checksum matched; generated static tree had no private file extensions.
- `bash -n` passed all Linux shell scripts.
- Linux TTS unit tests use a fake executable to validate bounded invocation/WAV handling; they do not claim actual eSpeak NG synthesis.

Target-only verification remains: Caddy config parsing, systemd unit verification, real Ubuntu eSpeak synthesis/listening, service-account permissions, HTTPS/WSS, backups/restore, and VPS runtime. Caddy/systemd/espeak-ng binaries are not installed on this Mac. No remote verification is implied.
