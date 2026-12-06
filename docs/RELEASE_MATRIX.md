# Platform release matrix

Build, runtime, provider and device checks are separate. A previous phase's build result does not imply this Phase 06 release was rebuilt.

| Platform | Phase 05 build evidence | Phase 06 build evidence | Runtime/device status | Distribution status / blocker |
| --- | --- | --- | --- | --- |
| Web | Release build passed | Phase 06C release build passed for `https://infinity.orvantalaskir.com`; 42 files, private extensions absent | No launch/browser regression or HTTPS deployment | Bundle: `infinity_app/build/infinity-ai-web-20261206.tar.gz`; not deployed |
| macOS | Debug build passed | Universal x86_64/arm64 release app built; ad hoc signature only | App not launched; physical microphone/audio/companion/tray unverified | Not notarized; upstream objective_c asset naming warning |
| iOS | Simulator debug build passed; min 13.4 | Simulator debug + unsigned device release builds passed; min 13.4 | Apps not launched; no physical device test | Device release is unsigned; Apple distribution not configured |
| Android | Not built | Not built | No device verification | Android SDK licenses not accepted |
| Windows desktop | Not built | Not built | No Windows desktop runtime | Requires authorized native Windows build host/toolchain |
| Linux desktop | Not built | Not built | No Linux desktop runtime | Requires native Linux build host/toolchain |
| Windows Server backend | Not deployed | Scripts prepared only | No server runtime check | Retained as optional target; no Windows host access or target checks |
| Ubuntu 24.04 backend | Not deployed | Phase 06C scripts and systemd/Caddy templates prepared | No Ubuntu service, TTS or VPS runtime check | Remote checks/deployment not authorized; DNS/TLS, actual eSpeak synthesis and Caddy validation pending |

Source revision is not available as a commit: checkout branch is `master`, but no Git remote was configured and the files are untracked. Build timestamp, artifacts and current test results are in `docs/PHASE-06-RELEASE-MANIFEST.json`.

## Runtime, device and packaging checks

Per-platform source revision and individual booleans are recorded in the JSON manifest. For every row in this phase, the app was **not launched**, authentication was **not verified**, and no Phase 06 remote backend connection was made. Physical microphone, audio playback, and notification delivery were **not verified**. Desktop native behavior was not verified for macOS/Windows/Linux and does not apply to Web/mobile.

- Web: static release directory and SHA-256 bundle built for the approved hostname; no deployment or browser authentication test.
- macOS: universal `.app` build only; no DMG or installer; ad hoc signature, not notarized.
- iOS simulator: debug `Runner.app` built but not installed/launched. iOS device: release `Runner.app` built unsigned and not installed.
- Android, Windows desktop, Linux desktop: no package artifact.
- Windows Server backend: scripts and environment template only; not installed or launched.
- Ubuntu 24.04 backend: scripts/templates only; not installed or launched. Target acceptance is in `docs/DEPLOYMENT_LINUX.md`.
