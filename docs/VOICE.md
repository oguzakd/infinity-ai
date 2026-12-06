# Voice

Phase 06/06C deployment status: Windows SAPI and Linux eSpeak checks are prepared but neither has run on its target host. Verify WAV generation, playback quality, license and cleanup on the target before claiming server voice acceptance.

## Speech recognition

Authenticated `POST /api/v1/voice/transcribe` accepts PCM WAV only. It fixes language to Turkish and uses `GroqSpeechToTextProvider` with default `whisper-large-v3-turbo`. The adapter returns normalized errors without provider response bodies. Temporary uploads are removed in `finally`; audio and transcript are not persisted or logged.

Configuration in `backend/.env` (see `.env.example`):

- `VOICE_STT_PROVIDER=groq` (`mock` is test-only)
- `GROQ_STT_MODEL=whisper-large-v3-turbo`
- `VOICE_STT_TIMEOUT_SECONDS`, `VOICE_MAX_UPLOAD_BYTES`, `VOICE_MAX_AUDIO_SECONDS`
- `VOICE_STT_RPM_LIMIT`, `VOICE_STT_RPD_LIMIT`, `VOICE_STT_AUDIO_SECONDS_HOUR_LIMIT`, `VOICE_STT_AUDIO_SECONDS_DAY_LIMIT`
- `VOICE_TTS_ENABLED`, `VOICE_TTS_PROVIDER=auto|macos_say|windows_sapi|linux_espeak|mock`, `VOICE_TTS_ESPEAK_VOICE`, `VOICE_TTS_COMMAND_TIMEOUT_SECONDS`, `VOICE_TTS_MAX_CHARS`

Voice usage events persist provider/model, result category, audio seconds, bytes, duration, and timestamp. They never store speech content. Quota limits are configurable local guards and may be lower/higher than actual account capacity.

## Speech synthesis

`TextToSpeechProvider` supports installed macOS `say -v Yelda` with `afconvert`, Windows SAPI via `System.Speech`, and Linux `espeak-ng`. Linux invokes the system executable with an argument list, bounded timeout and validated WAV. `VOICE_TTS_ESPEAK_VOICE=tr+f2` selects Turkish plus an eSpeak voice variant; this remains synthetic/robotic and is not a verified natural Turkish female voice. Use `deployment/linux/test-turkish-tts.sh` on Ubuntu to create and validate a real WAV, then listen to it under the service account. Use `deployment/windows/test_turkish_tts.ps1` to inspect installed voice culture/gender and synthesize a local test WAV. An installed female `tr-TR` voice is not guaranteed on Windows Server 2022.

Yelda is supplied by macOS and is not bundled; use is subject to the installed OS voice/software terms. The Windows SAPI voice and Linux eSpeak NG package are provided by host software; check their license obligations for distribution. Piper was not selected: its upstream engine and each voice/model have separate license requirements, and no commercially cleared Turkish female voice was confirmed in the upstream list. Client playback receives one server-generated WAV, so clients sharing a backend receive the same configured voice. Windows Server, Linux target-host playback and voice quality, and platform client behavior still need verification.

## Flutter

The Flutter chat uses `record` PCM16 mono/16 kHz push-to-talk/hold recording and `audioplayers` WAV playback. The interface shows Turkish voice state, timer, editable transcription, stop/cancel, voice playback toggle, and speech stop. Audio is sent to the authenticated API and the transcript is sent through the same chat endpoint as typed text. A spoken confirmation can approve only the sole visible pending action, for the exact phrase `Bu işlemi onaylıyorum`; backend authorization/integrity/idempotency checks still run. This is not biometric authentication.

## Verification

On 2 Dec 2026, a short Turkish WAV generated locally with macOS Yelda was transcribed by live Groq Whisper as `Merhaba, bu, Türkçe konuşma tanıma denemesidir.` A separate Yelda-generated explicit approval sentence was transcribed exactly; with exactly one pending visible CRM preview, authenticated approval created one action result. The `/synthesize` WAV was accepted by macOS `afplay` with exit code 0. These tests did not exercise a physical microphone or Flutter playback hardware. Linux adapter unit tests use a controlled fake executable; actual eSpeak NG WAV synthesis remains unverified on this Mac and must be checked on Ubuntu. The Windows PowerShell check is also not target-verified.
