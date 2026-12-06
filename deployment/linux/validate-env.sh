#!/usr/bin/env bash
set -Eeuo pipefail
[[ -r /etc/infinity-ai/backend.env ]] || { echo "Özel ortam dosyası eksik." >&2; exit 1; }
set -a
# The environment file is root-owned operator configuration.
# shellcheck disable=SC1091
. /etc/infinity-ai/backend.env
set +a
[[ "${APP_ENV:-}" == production && "${AI_PROVIDER:-}" == groq ]] || { echo "Linux VPS yalnızca APP_ENV=production ve AI_PROVIDER=groq destekler." >&2; exit 1; }
[[ "${GROQ_MODEL:-}" == openai/gpt-oss-120b && "${AI_FALLBACK_PROVIDERS:-}" == "" ]] || { echo "Groq GPT-OSS 120B seçilmeli ve otomatik AI fallback kapalı olmalı." >&2; exit 1; }
[[ "${VOICE_STT_PROVIDER:-}" == groq && "${GROQ_STT_MODEL:-}" == whisper-large-v3-turbo ]] || { echo "Linux voice STT Groq Whisper ile sabitlenmeli." >&2; exit 1; }
[[ "${OLLAMA_ENABLED:-}" == false && "${ZERO_COST_MODE:-}" == true && "${ALLOW_PAID_MODELS:-}" == false ]] || { echo "Ollama kapalı ve zero-cost ilkeleri açık olmalı." >&2; exit 1; }
[[ "${OPENROUTER_FALLBACK_ENABLED:-}" == false && -z "${GEMINI_API_KEY:-}" && -z "${OPENROUTER_API_KEY:-}" ]] || { echo "Gemini/OpenRouter kimlik bilgisi ve fallback Linux hedefinde kapalı olmalı." >&2; exit 1; }
[[ "${VOICE_TTS_PROVIDER:-}" == linux_espeak ]] || { echo "Linux TTS sağlayıcısı linux_espeak olmalı." >&2; exit 1; }
RELEASE_ID="${1:-current}"
if [[ "$RELEASE_ID" == current ]]; then
  BASE=/opt/infinity-ai/current/backend
else
  [[ "$RELEASE_ID" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$ ]] || { echo "Release kimliği geçersiz." >&2; exit 2; }
  BASE="/opt/infinity-ai/releases/$RELEASE_ID/backend"
fi
[[ -x "$BASE/.venv/bin/python" ]] || { echo "Aktif release venv bulunamadı." >&2; exit 1; }
cd "$BASE"
exec "$BASE/.venv/bin/python" -m app.operator_cli validate-deployment
