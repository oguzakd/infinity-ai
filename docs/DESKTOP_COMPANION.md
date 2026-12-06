# Desktop Companion

On macOS, Windows, and Linux, the authenticated desktop app has a companion mode that resizes the main window to a narrow always-on-top assistant panel. The panel keeps the assistant portrait and state, mute toggle, notification badge, and an expand action visible. The system tray offers shortcuts to the dashboard, assistant, notifications, mute, and quit.

The native adapter is conditional: Web and mobile builds use a no-op implementation. If tray initialization is unsupported, the app keeps the regular window usable. Closing the window hides it only when the tray is ready; the tray Quit action destroys the window. Linux tray support depends on the host environment and is not guaranteed by the adapter alone.

The companion is a compact view of the same authenticated app and backend session, not a separate process or independent assistant. Notification details remain in the app; voice announcements, when enabled, only say that a new notification arrived. Companion mode and tray behavior still need interactive runtime verification on each desktop OS.
