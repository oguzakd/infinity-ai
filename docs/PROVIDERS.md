# AI Providers

## Adapter contract

All adapters expose normalized completion and async text streaming, with provider/model, content, tool calls, token usage, latency, and finish reason. Provider errors identify retryability/status without copying upstream response bodies or secrets into client output. Tool handlers are application-registered async functions; arguments must be schema validated before execution. Tool loop bounds come from `MAX_TOOL_ITERATIONS`.

## Selection and free-tier policy

- Groq: primary configured by default only when explicitly set. Allowed zero-cost models are `openai/gpt-oss-120b` and `openai/gpt-oss-20b`; RPM/RPD/TPM/TPD limits are configurable with user-provided ceilings. HTTP 429 is recorded as a quota failure and is not automatically retried.
- Gemini: disabled until an account owner confirms free-tier eligibility (`GEMINI_FREE_TIER_CONFIRMED=true`) and selects a model. Merely listing a model is not confirmation.
- OpenRouter: `openrouter/free` is the default route; other models require explicit `OPENROUTER_FREE_MODELS` allowlisting. No automatic paid model selection.
- Ollama: local endpoint and model are configurable; disabled by default, use only when explicitly enabled and suitable for low-risk tasks.
- Mock: deterministic offline mode for tests and UI development.

`AI_PROVIDER` selects the primary; `AI_FALLBACK_PROVIDERS` defines a bounded ordered fallback list. Only configured, eligible, zero-cost providers enter the candidate list. OpenRouter is excluded from automatic fallback unless `OPENROUTER_FALLBACK_ENABLED=true`; default is false. Retries/fallback do not occur on non-retryable errors or after tool output is already in the message history. The local quota ledger is process-memory only and resets on restart; deployable quota accounting requires persistent shared storage in a later phase.

Every chat provider attempt writes a sanitized `provider_usage_events` row, including provider/model, status, category, safe error code, HTTP status, latency, usage tokens, tool iterations, and available rate-limit/retry metadata. Voice usage is tracked separately in `voice_usage_events`, without transcript/audio content. Raw upstream error bodies and credentials are not persisted or returned. The loopback-only `/api/v1/providers/diagnostics` endpoint displays recent rows and readiness without making an upstream call.

Paid model IDs require both `ZERO_COST_MODE=false` and `ALLOW_PAID_MODELS=true`; both default to false/strict zero-cost behavior. No provider automatically changes model IDs to a paid option.

## Operations

`python -m app.scripts` is not required. Run `python scripts/provider_smoke.py [groq|gemini|openrouter|ollama|mock]` from `backend/`. It sends only a short fictional Turkish prompt and prints provider response/latency. It does not change billing or disclose credentials. Test live providers only after account free eligibility and a safe fictional test prompt are confirmed.

## Voice

Groq Whisper model defaults to `whisper-large-v3-turbo`, with Turkish language fixed in the request. RPM/RPD, hour/day audio seconds, upload bytes, duration and timeout are configurable; configured ceilings are guards and do not imply provider account quota. STT requests are not automatically retried. TTS adapters use OS-provided macOS `say`/Yelda, Windows SAPI, or Linux `espeak-ng` with a synthetic Turkish voice; engines/voices are not bundled. The Linux adapter verifies PCM WAV and bounds process execution; host voice quality and legal conditions require review. Full configuration and caveats: [VOICE.md](VOICE.md).

## Controlled live verification — 2 Dec 2026

With zero-cost mode enabled and only Groq in fallback candidates, `openai/gpt-oss-120b` completed CRM read, CRM+ERP, one CRM prepare/approval, simulated email draft, and PDF+XLSX report requests. The live CRM write created one activity and one audit row; duplicate approval returned 409. The first mail sample was denied because its customer thread was outside the representative's scope (`resource_unavailable`), then a permitted fictional thread produced a pending simulated draft. Whisper transcribed a short locally synthesized Turkish WAV with `whisper-large-v3-turbo`. No credentials or raw upstream payloads were printed. Results and caveats are in `PHASE-04-REPORT.md`.
