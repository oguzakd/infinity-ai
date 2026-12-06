# Deployment security checklist

Status describes local evidence available through Phase 06C; it does not imply a Windows or Ubuntu server review.

## Secrets and release contents

- [x] Env files, database/WAL files, private reports, logs, backups, virtual environments and build artifacts are ignored by Git patterns. Local secret values were not displayed.
- [x] Flutter API URL is compile-time configurable; provider credentials are backend settings.
- [ ] Review actual source bundle and built Web directory on the release host for `.env`, keys, databases, private reports, logs, and backups.
- [ ] Configure private server `.env` ACLs and rotate all remote credentials.
- [ ] Verify release manifest contains no secrets.

## Authentication and authorization

- [x] Backend session and resource authorization exists and was covered by earlier test reports.
- [x] Interactive operator CLI rotates a single explicitly scoped demo identity with Argon2, audit metadata and refresh-session revocation; production startup blocks on unrotated active demo users.
- [x] Bounded source/account sliding-window login limiter returns 429 with `Retry-After`; arbitrary forwarding headers are ignored unless the direct peer matches configured trusted proxy CIDRs.
- [x] Demo-event route keeps executive authorization; production requires explicit setting and the public Caddy template blocks the route by default.
- [ ] Verify anonymous denial and cross-user conversation, report, and WebSocket isolation on the deployed host.

## Network and TLS

- [x] Deployment script binds Uvicorn to `127.0.0.1`, one worker, without reload.
- [x] Placeholder Caddy template blocks diagnostics, internal shutdown, health/docs, demo events and private/source paths; it overwrites forwarded IP and limits request bodies. It was not parsed/applied on Windows.
- [ ] Confirm domain, DNS, certificate, renewal, TLS settings, redirect, security headers and reverse proxy.
- [ ] Expose only approved HTTPS; do not expose port 8000, Ollama 11434, database/report/config paths, or diagnostics.
- [ ] Preserve RDP and existing sites/firewall rules.
- [ ] Test API, WSS and SPA fallback externally; verify forwarded headers and request limits.

## Data and provider controls

- [x] Script never migrates/seeds automatically; backup uses SQLite online backup API and integrity check; restore refuses existing targets.
- [ ] Confirm production paths, NTFS ACLs, backup destination and a successful restore rehearsal.
- [ ] Keep `ZERO_COST_MODE=true`, `ALLOW_PAID_MODELS=false`; verify selected Groq quota and avoid unverified fallback.
- [ ] Keep Ollama private/opt-in and diagnostics restricted.
- [ ] Keep real mail, WhatsApp, CRM, ERP and other external writes disabled.
- [x] Uvicorn logging uses a rotating handler (10 MiB, five backups) and access logging is disabled by default.
- [ ] Verify log redaction, ACLs, launcher stream retention, and service-account access on the Windows host.

## Runtime

- [x] Start script runs a production preflight; packaged runner fixes one worker, no reload and bounded graceful timeout.
- [x] Uvicorn logging is bounded by rotation; access log output is disabled by default.
- [ ] Configure dedicated low-privilege service identity and verify startup/restart/shutdown.
- [ ] Verify graceful request drain and SQLite recovery when stopping/restarting the Windows process on target.
- [ ] Verify Turkish SAPI voice and license under that identity; no voice is assumed installed.
- [x] Production tracker lifecycle requires explicit demo config and starts one loop in the single-worker runner; dedupe remains persistent in SQLite.
- [ ] Verify service identity ACLs, Windows signals/drain, Caddy matching/TLS, SAPI, DNS and firewall on target before demo acceptance.
- [x] Phase 06C adds a dedicated Linux system account, hardened single-worker systemd service, separate private data/config paths, release symlink, new-path restore, checksum/integrity validation, loopback backend, and Caddy route-deny/static/proxy template.
- [~] Linux Caddy/systemd files, env parsing, backup timer and service-user permissions have not been validated on Ubuntu 24.04. The Caddy body-size directive is experimental in Caddy 2.10+.
- [ ] Verify actual Linux TTS synthesis/listening, HTTPS/WSS, private static-path denial, file ownership, firewall preservation, backup/restore, systemd resource limits, and journald retention on the target before acceptance.
- [ ] Re-run release tests and the final demo matrix on actual presentation devices.
