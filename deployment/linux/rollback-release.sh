#!/usr/bin/env bash
set -Eeuo pipefail
[[ "$(id -u)" -eq 0 ]] || { echo "sudo ile çalıştırın." >&2; exit 1; }
TARGET="${1:-}"
[[ -n "$TARGET" && -d "$TARGET/backend/.venv" ]] || { echo "Kullanım: sudo $0 /opt/infinity-ai/releases/<önceki-id>" >&2; exit 2; }
case "$TARGET" in /opt/infinity-ai/releases/*) ;; *) echo "Yalnızca kurulu release dizinine dönülebilir." >&2; exit 1;; esac
ln -sfn "$TARGET" /opt/infinity-ai/current.next
mv -Tf /opt/infinity-ai/current.next /opt/infinity-ai/current
systemctl restart infinity-ai
curl --fail --silent --show-error --max-time 10 http://127.0.0.1:8000/health
printf '\nRelease geri alındı: %s\n' "$TARGET"
