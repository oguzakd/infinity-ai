# Windows Turkish SAPI check

Infinity AI keeps its existing Windows SAPI adapter. Voice availability is per Windows installation and per security identity, so the interactive administrator's voice list does not prove that the scheduled backend identity can synthesize Turkish.

1. In Task Scheduler, create a one-time diagnostic task that runs as the same account configured for `InfinityAI-Backend-*`. Do not put an account password in a command or script.
2. Set the action to `powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File <release>\deployment\windows\test_turkish_tts.ps1 -OutputPath <private-diagnostics-dir>\tts-check-<unique-id>.wav`.
3. Set the task's start-in directory to the release root and restrict the diagnostics directory ACL to the service identity and administrators.
4. Run the task, inspect its exit code and generated WAV, and remove the one-time task and WAV after review.
5. If no enabled `tr-TR` SAPI voice is listed, or the generated audio is unusable, set `VOICE_TTS_ENABLED=false` and restart the backend. Text chat and reports do not depend on TTS.

The script only enumerates installed voices and synthesizes one short phrase. It does not download or install a voice package. Voice package installation requires a separate operator decision and a verified Windows source. No SAPI result is claimed until this procedure is run on the target host under the scheduled-task identity.
