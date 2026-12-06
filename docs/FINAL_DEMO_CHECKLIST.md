# Final customer demo checklist

Use only fictional records and accounts. Each step must be observed on the actual presentation device; mark results in the Phase 06 report instead of inferring from source code.

- [ ] Confirm API host uses valid HTTPS; login with rotated demo identity; show role-scoped dashboard.
- [ ] Ask for CRM opportunities plus ERP stock/shipment status; inspect actual provider/tool execution metadata.
- [ ] Record a fresh Turkish microphone prompt, transcribe it through permitted Groq Whisper, send authenticated chat, and play the returned Turkish audio.
- [ ] Prepare one CRM customer visit; show the pending preview; approve explicitly; verify one persisted activity and audit event and reject duplicate approval.
- [ ] Generate and download actual PDF and Excel through authenticated report routes.
- [ ] Trigger one authorized fictional event; verify persistent notification, then repeat scan and confirm no duplicate.
- [ ] On the tested desktop, verify sticky mode, always-on-top, dragging, tray/hide/restore, and quit.
- [ ] Sign in on two connected clients; confirm conversation, approval and notification state synchronization.
- [ ] Ask about a fictional policy; show source reference.
- [ ] Show simulated message/report operation and local outbox. State clearly that no real message was sent.
- [ ] Exercise fallback without the provider; show actual error and independently working deterministic workflows. Never play prerecorded AI output as live.
- [ ] Capture build, runtime, provider and physical-device verification separately for Web, Android, iOS, Windows, macOS and Linux.

Current readiness is **not accepted** until remote HTTPS/security, authentication, live AI, PDF/XLSX, notification tracking, approval, avatar, actual voice on a presentation device or a disclosed limitation, desktop verification or disclosed limitation, platform records, simulated integration labeling and a backup demo path have been completed.

For the Ubuntu VPS target, also complete `docs/DEPLOYMENT_LINUX.md`: validate the systemd and Caddy units on Ubuntu 24.04, confirm the single worker and unprivileged identity, exercise actual eSpeak WAV synthesis/listening, validate same-origin HTTPS/WSS, and perform an isolated checksummed backup restore. Linux desktop build status is separate from Linux backend deployment.
