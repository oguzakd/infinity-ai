# Platform Support Matrix

Phase 06 release evidence is tracked separately in `RELEASE_MATRIX.md`. Windows Server backend scripts are prepared, but no server deployment/build/runtime is verified. Do not infer Phase 06 builds from earlier phase results.

The shared Flutter client targets Web, Android, iOS, Windows, macOS, and Linux. A target is not considered verified solely because Flutter lists it as supported.

| Target | Phase 05 status | Notes |
| --- | --- | --- |
| Web | Build and analyzer verified on this Mac | Browser microphone requires secure context or localhost. Web uses no native window/tray adapter. |
| macOS | Phase 05 debug build verified on this Mac | Native window/tray adapter uses `window_manager` and `tray_manager`. TTS uses installed macOS Yelda in backend. |
| iOS | Simulator debug build verified on this Mac | iOS minimum target is 13.4 because `file_saver_ffi` requires 13.4. Physical-device run, microphone permission, and recording/playback remain unverified. |
| Android | Not verified | Android SDK licenses are not accepted in this environment; this task does not accept them. |
| Windows | Not buildable on this Mac | Manual Windows build and Turkish voice checks are pending. SAPI adapter uses only installed enabled `tr-TR` voices. |
| Linux | Not buildable on this Mac | Desktop tray availability depends on host tray protocol packages (including Ayatana AppIndicator on Linux). Backend TTS uses host `espeak-ng` if explicitly selected; actual Linux synthesis is not verified here. |

## Permissions and packaging

Microphone access is requested at runtime through the Flutter recording plugin. macOS/iOS permission descriptions are in the native project configuration. iOS 13.0–13.3 are outside the supported range because `file_saver_ffi` requires 13.4. Physical iOS device testing, Windows and Linux desktop builds, signing, installer packaging, and their native microphone behavior are not verified. The app does not bundle a TTS voice. Android build requires the user to accept Android SDK licenses on a machine where they have reviewed those terms.

## Turkish TTS

Backend `VOICE_TTS_PROVIDER=auto` selects Windows SAPI on Windows, `say`/Yelda on macOS, and Linux `espeak-ng` on Linux. The Linux default `tr+f2` is synthetic and does not guarantee natural female Turkish speech. Windows reports an explicit error if no enabled Turkish `tr-TR` voice is installed; it does not silently switch to English. An installed female voice is preferred, with any installed Turkish voice as a fallback. The available voice quality, license, and server runtime require verification on the actual host. No voice model is redistributed. See [VOICE](VOICE.md).
