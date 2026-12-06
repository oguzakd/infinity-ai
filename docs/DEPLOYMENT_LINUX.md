# Ubuntu 24.04 VPS deployment

## Target and boundary

The user reports the purchased Hostinger VPS as verified: `srv2245596`, Ubuntu 24.04.5 LTS, x86_64 AMD EPYC 9354P, 2 vCPU, 7.8 GiB RAM, about 95 GB available disk, Python 3.12.3, Git 2.43.0, UTC. Its approved public host is `infinity.orvantalaskir.com` at `189.105.53.68`. These are user-provided verification details; this task did not independently probe the host or DNS. Phase 06C prepares the Linux deployment path; it did not SSH to the VPS, change DNS/firewall, upload files, publish a release, or start any remote service.

Use one FastAPI process with one Uvicorn worker on `127.0.0.1:8000`. Keep SQLite and private reports outside Web static files. The app service has no login shell and is not root. Suggested paths:

```text
/opt/infinity-ai/releases/<release-id>/  immutable code and release-local Python 3.12 venv
/opt/infinity-ai/current                  symlink to the selected release
/etc/infinity-ai/backend.env              root-owned private configuration, mode 0640 (service group read)
/var/lib/infinity-ai/infinity.db          SQLite database including its WAL files
/var/lib/infinity-ai/reports/              private generated reports
/var/backups/infinity-ai/                  private local backups, mode 0700
/var/www/infinity-ai/releases/<release-id>/ versioned Flutter Web build
/var/www/infinity-ai/current               symlink to active Web build
```

Do not copy a developer `.env`, database, reports, backup, SSH private key, or credentials into a Flutter release or public tree. `install-backend.sh` excludes env files, local databases, report output, Flutter build output, and `.git` when staging source. It will not overwrite an existing release directory.

## First install

Review all scripts and the supplied hostname/DNS before changing the VPS. Transfer a private Git checkout with SSH deploy-key access or an encrypted archive. No remote is configured in this local checkout. Keep the private key on the operator workstation; never add it to this repository. From the staged release directory on the Ubuntu host:

```bash
sudo ./deployment/linux/preflight.sh
sudo ./deployment/linux/install-dependencies.sh
sudo ./deployment/linux/install-backend.sh 20261206-01
```

`install-dependencies.sh` installs Python 3.12, build prerequisites, `espeak-ng`, SQLite CLI, and UFW. It does not install Caddy or alter firewall rules. Prepare Caddy only after reviewing existing listeners/sites and a hostname. The Caddy project's [official Ubuntu installation instructions](https://caddyserver.com/docs/install#debian-ubuntu-raspbian) describe its package repository and key setup; verify those instructions at install time and do not pipe remote scripts into a root shell.

Create `/etc/infinity-ai/backend.env` from `deployment/linux/backend.env.example` using a secure editor, then set owner/mode:

```bash
sudo install -o root -g infinity-ai -m 0640 deployment/linux/backend.env.example /etc/infinity-ai/backend.env
sudoedit /etc/infinity-ai/backend.env
```

Replace all placeholder values with unique secrets generated on the host or operator workstation. Never put secrets in shell history or paste their values into a terminal transcript. Groq key is backend-only. Keep Gemini/OpenRouter credentials unset, `OLLAMA_ENABLED=false`, `ZERO_COST_MODE=true`, `ALLOW_PAID_MODELS=false`, `AI_PROVIDER=groq`, and `GROQ_MODEL=openai/gpt-oss-120b`. Groq STT uses `whisper-large-v3-turbo`; this does not imply the account has quota or the model will be available. Groq models remain subject to the provider's current zero-cost eligibility and account limits; verify before use.

Set the actual public domain consistently in `PUBLIC_FRONTEND_ORIGIN`, `PUBLIC_API_BASE_URL`, `CORS_ORIGINS`, `TRUSTED_HOSTS`, and the Caddy site label. `TRUSTED_PROXY_CIDRS` is the local proxy only (`127.0.0.1/32,::1/128`). Caddy overwrites forwarded peer headers. Keep `DEMO_EVENT_TRIGGERS_ENABLED=false`, both external-write flags false, and `OPENROUTER_FALLBACK_ENABLED=false`. After first seed/restore, list and rotate every active demo account through the environment-aware operator wrapper. It prompts for each new password without echo:

```bash
sudo -u infinity-ai ./deployment/linux/operator-cli.sh list-demo-users-needing-rotation
sudo -u infinity-ai ./deployment/linux/operator-cli.sh rotate-demo-password --organization-code <ORG_CODE> --email <ACCOUNT_EMAIL>
sudo -u infinity-ai ./deployment/linux/operator-cli.sh validate-deployment
```

Repeat rotation with a distinct password per account. Setting `DEMO_USER_PASSWORD` does not change existing hashes.

For a new fictional database only, run as the service user and explicitly request seed:

```bash
sudo -u infinity-ai ./deployment/linux/seed-demo.sh --fresh-demo-database
```

This command refuses any existing database path and only accepts `/var/lib/infinity-ai`. Never run it against a copied or existing customer/demo DB. For an existing DB, back it up, inspect revision and records, then run reviewed Alembic migrations explicitly. The setup does not reset, seed, or migrate by default.

Install the systemd unit and run preflight/migration before start:

```bash
sudo ./deployment/linux/service-install.sh
sudo -u infinity-ai ./deployment/linux/migrate.sh
sudo -u infinity-ai ./deployment/linux/validate-env.sh
sudo systemctl enable infinity-ai
sudo ./deployment/linux/service-start.sh
sudo ./deployment/linux/healthcheck.sh
sudo journalctl -u infinity-ai --since today --no-pager
```

For a fresh demo database, the explicit seed command performs the initial migration. For an existing/restored database, run the migration after a verified backup. Then run `validate-env.sh`; it requires the database to exist. It verifies unique non-placeholder secrets, HTTPS origins/hosts, local proxy, absolute SQLite/report paths, write access, zero-cost settings, and rotated demo users. Do not enable a second worker: tracker scheduling and WebSocket tickets are process-local.

## Caddy, TLS and Flutter Web

Use the reviewed template at `deployment/linux/caddy/Caddyfile`, already set to `infinity.orvantalaskir.com`. After installing the official Caddy package and reviewing existing sites, `sudo ./deployment/linux/caddy-install.sh` stages only a new `/etc/caddy/Caddyfile` and validates it without reloading or starting Caddy. It aborts if a Caddyfile already exists. The template serves the Flutter SPA from `/var/www/infinity-ai/current`, routes `/api/*` including WebSocket upgrades to loopback, permits the generic `/api/v1/health` used by the Flutter status screen, keeps the more detailed `/health` route private, caps bodies at 25 MB, overwrites forwarded-IP headers, disables the Caddy admin API, and denies private/operator routes. Its `request_body` directive is experimental and documented for Caddy 2.10+; check the installed version and validate the exact file first ([directive reference](https://caddyserver.com/docs/caddyfile/directives/request_body)). Caddy handles TLS and HTTP redirects when the approved domain resolves to the host and its chosen challenge can complete; current DNS records and certificates have not been checked here. Review the current [automatic HTTPS requirements](https://caddyserver.com/docs/automatic-https).

Flutter currently treats `API_BASE_URL` as the **origin** and appends `/api/v1/...` on requests. Therefore configure `API_BASE_URL=https://infinity.orvantalaskir.com`, which produces the requested API path `https://infinity.orvantalaskir.com/api/v1/...`. Its WebSocket adapter changes HTTPS to WSS and sets `/api/v1/events`, giving `wss://infinity.orvantalaskir.com/api/v1/events`.

Build Flutter Web from the trusted checkout, providing the approved public origin:

```bash
cd infinity_app
flutter pub get
flutter build web --release --dart-define=API_BASE_URL=https://infinity.orvantalaskir.com
```

The prepared Web build is `infinity_app/build/web/`; its transfer bundle is `infinity_app/build/infinity-ai-web-20261206.tar.gz`, with a SHA-256 file alongside it. It contains static Web files and was built for the approved origin. The bundle hash is `a4f18382fe1d5fdd7931253845e51885008394bf7d578bdacfaac0ff91c636e3`. After deployment is separately authorized, an operator may transfer it over an approved SSH account:

```bash
scp infinity_app/build/infinity-ai-web-20261206.tar.gz \
  infinity_app/build/infinity-ai-web-20261206.tar.gz.sha256 \
  <ssh-user>@189.105.53.68:/tmp/
```

On the VPS, verify the sidecar with `cd /tmp && sha256sum -c infinity-ai-web-20261206.tar.gz.sha256`, then run `sudo /opt/infinity-ai/current/deployment/linux/publish-web-release.sh /tmp/infinity-ai-web-20261206.tar.gz phase06c-web-20261206 a4f18382fe1d5fdd7931253845e51885008394bf7d578bdacfaac0ff91c636e3`. This command has not been run. The script validates the hash and archive paths/types, rejects private extensions, extracts to a new versioned directory, then switches `/var/www/infinity-ai/current` atomically. It never overwrites an existing release. `rollback-web-release.sh <release-id>` switches to an existing static release. No SSH user was supplied and no connection was made. Never put backend source, `.env`, DB, reports, backups, logs or credentials in the Web archive. Same-origin API/WebSocket routing must be verified on the selected domain before demo acceptance. Firewall changes are not automated: inspect existing rules and retain SSH access before permitting only the approved public HTTP/HTTPS traffic.

## Update and rollback

Create a new, uniquely named release and venv using `install-backend.sh`, then copy/verify the release and install dependencies. Before schema changes, create and verify a backup. Apply and review Alembic migrations against that release with `sudo -u infinity-ai ./deployment/linux/migrate.sh <release-id>`, then validate that release with `sudo -u infinity-ai ./deployment/linux/validate-env.sh <release-id>`. Migration is explicit; a code rollback cannot reverse a schema migration or restore business data. Activate the prepared release with:

```bash
sudo ./deployment/linux/update-release.sh <release-id>
```

This atomically changes `current`, restarts systemd, and checks local `/health`; if health fails, it reconnects the previous code release and tries to restart it. It never rolls back database changes. Keep old release directories until the new deployment has passed acceptance. To select a known installed release:

```bash
sudo ./deployment/linux/rollback-release.sh /opt/infinity-ai/releases/<previous-id>
```

## Backups and restore

`backup.sh` uses SQLite's online backup API so WAL data is captured consistently, checks `PRAGMA integrity_check`, records Alembic revision and file checksums, copies private reports, and refuses symlinks. The systemd timer runs daily at about 02:20 UTC and expires local backup directories according to `INFINITY_AI_BACKUP_RETENTION_DAYS` (default 30, bounded 1–3650). Install/enable it only after checking paths and permissions:

```bash
sudo ./deployment/linux/backup-install.sh
sudo systemctl start infinity-ai-backup.service
sudo systemctl status infinity-ai-backup.service
```

Backups on the same VPS are not disaster recovery. Before public use, configure an operator-approved encrypted off-host copy with a free self-hosted or existing storage destination; no paid backup service is selected here. Do not put remote-storage credentials into the application `.env`.

Restore is deliberately restricted to new targets under `/var/lib/infinity-ai`; it verifies manifest checksums and SQLite integrity and never replaces an existing path:

```bash
sudo install -d -o infinity-ai -g infinity-ai -m 0700 /var/lib/infinity-ai/restore-check
sudo -u infinity-ai ./deployment/linux/restore.sh --confirm-new-path \
  /var/backups/infinity-ai/<backup-dir> \
  /var/lib/infinity-ai/restore-check/infinity.db \
  /var/lib/infinity-ai/restore-check/reports
```

Rehearse an isolated restore and compare Alembic revision, fictional record counts, report metadata, and authenticated downloads before changing production paths. Do not delete source files during restore.

## Turkish TTS

Linux `VOICE_TTS_PROVIDER=linux_espeak` invokes the Ubuntu `espeak-ng` executable with a fixed argument vector, a timeout, a configurable locale/variant, and PCM WAV validation. `espeak-ng` is available in Ubuntu 24.04's Universe repository ([package record](https://packages.ubuntu.com/noble/espeak-ng)). `VOICE_TTS_ESPEAK_VOICE=tr+f2` requests Turkish with the eSpeak female variant; this voice remains synthetic and should be listened to on the actual host before enabling in a customer demo. It is not equivalent to a natural Turkish female voice and no quality promise is made. Run `deployment/linux/test-turkish-tts.sh` on Ubuntu for real synthesis and playback review.

Piper is not the selected Linux fallback. Its engine is GPL-3.0-or-later and its upstream license guidance says voices carry separate model/data licensing terms. The current official commercial-use list does not establish a commercially cleared Turkish female voice. Review [Piper licensing](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/LICENSING.md), [voice documentation](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/VOICES.md), and [commercial voice list](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/COMMERCIAL_USE.md) before selecting a model. Windows SAPI and macOS Yelda remain intact.

## Resource profile and acceptance

The deployment uses one Uvicorn worker, bounded request/provider timeouts and existing SQLite WAL settings, no Ollama daemon, no multi-process tracker, and a 2 GB systemd process memory ceiling. Caddy compresses static/API responses. On 2 vCPU/8 GB, do not add model serving or workers without measurements. Review Groq quotas and tune tracker cadence/voice limits from logs. systemd sends logs to journald; configure host journald retention and disk monitoring as part of operations.

Before marking the VPS ready, verify service identity and permissions; TLS renewal; login and password rotation; scoped demo access; a single Groq response and Whisper transcription; real Linux Turkish WAV synthesis and listening review; PDF/XLSX generation and private downloads; WebSocket reconnect; tracker behavior; reboot persistence; backup checksums/integrity and isolated restore; disk/RAM/journald limits. No external write or message delivery is part of the demo acceptance.
