# Phase 05 Demo Script

Phase 06 acceptance is tracked in `FINAL_DEMO_CHECKLIST.md`. This script describes intended flows; it is not proof that current HTTPS, devices, providers, desktop behavior, or VPS deployment have been verified. Record actual results in `PHASE-06-REPORT.md`.

Use only the seeded fictional demo organization and local services. Never use customer production records or real credentials in a demo.

1. Start the backend and Flutter Web client using the local steps in `README.md`; confirm `/health` is ready.
2. Sign in with the local Executive demo account. Confirm the Turkish overview loads and its KPI cards show source availability and simulated-data labels.
3. Open the assistant. Ask: “Geciken siparişleri ve kritik stoğu özetle.” Point out that the response shows actual tool/agent metadata returned by the backend. If the model provider is unavailable, use a deterministic demo trigger instead of claiming a live response.
4. From “Demo Kontrolü”, trigger a delayed shipment or offline-device scenario. Read the confirmation. Show the returned notification count and live WebSocket delivery count; these are response values, not assumed outcomes.
5. Open notifications and confirm the new event appears without navigating to the notifications page before it was created. Enable generic voice announcements only if the local TTS service is verified.
6. Open an unanswered fictional email, prepare a reply, and show that it appears in the approval center. Reject or approve the preview and confirm it creates only a local simulated outbox record; do not claim external email delivery.
7. Show CRM, ERP, report, knowledge, and fleet screens. Explain that the sample data is fictional and filtered by the signed-in role. Do not describe order value as recognized revenue.
8. On a desktop host with native runtime verification, enter companion mode, minimize to tray, use a tray shortcut, restore the full window, and quit from the tray.
9. If the live model or TTS is unavailable, state the limitation clearly and keep the deterministic screens/API demo. Never paste API credentials into the customer UI.
