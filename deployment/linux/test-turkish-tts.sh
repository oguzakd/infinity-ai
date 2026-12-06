#!/usr/bin/env bash
set -Eeuo pipefail
OUT="${1:-/tmp/infinity-ai-tts-check.wav}"
command -v espeak-ng >/dev/null || { echo "espeak-ng kurulu değil." >&2; exit 1; }
umask 077
espeak-ng -v "${VOICE_TTS_ESPEAK_VOICE:-tr+f2}" -s 165 -w "$OUT" "Merhaba. Infinity AI Türkçe ses denemesi."
python3.12 - "$OUT" <<'PY'
import pathlib, sys, wave
path = pathlib.Path(sys.argv[1])
with wave.open(str(path), "rb") as wav:
    assert wav.getcomptype() == "NONE" and wav.getnframes() > 0
    print(f"WAV doğrulandı: {wav.getnchannels()} kanal, {wav.getframerate()} Hz, {wav.getnframes()} kare")
PY
printf 'Ses dosyası: %s\n' "$OUT"
