# Infinity AI Design System

Phase 05 uses a shared Material 3 theme from `infinity_app/lib/core/design/`. The visual language uses a deep navy base, restrained violet for primary actions, cyan for live/system information, and distinct warning/error colors. Spacing, surface, text, outline, typography, button, card, and breakpoint tokens live in `design_tokens.dart`; reusable section headers, state pills, KPI cards, empty/loading states, and the original vector infinity mark live in `components.dart`.

## Layout rules

- Mobile clients and narrow web views use a five-destination bottom navigation, one-column cards, and scrollable forms.
- Desktop windows use a compact icon rail, content header, and responsive content area.
- Wide web views use a Turkish executive workspace sidebar, page header, and optional assistant rail.
- The same routes and feature widgets serve each shell. Role-based navigation is a convenience; backend authorization remains authoritative.
- Large text and platform reduced-motion preferences are respected by standard Material controls and the avatar painter.

## Voice and state

The locally drawn assistant portrait has no external image/model asset. Its ring, color, and waveform reflect idle, listening, thinking, speaking, approval, alert, and error states. It has a semantic label and supports reduced-motion mode. Notification speech is opt-in, generic, and never reads notification bodies.

Voice playback, mute, and generic announcement preferences are saved in the device's local preference store and restored at app startup. They are not synchronized between devices.

## Product labels

All customer-facing text is Turkish. Local demo data is identified as simulated. Values shown in dashboards are scoped source records; order totals are not described as revenue or payments. Approval previews state the proposed action and integration mode before the user approves or rejects.
