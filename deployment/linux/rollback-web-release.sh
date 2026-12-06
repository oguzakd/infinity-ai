#!/usr/bin/env bash
set -Eeuo pipefail
[[ "$(id -u)" -eq 0 && $# -eq 1 ]] || { echo "Kullanım: sudo $0 <release-id>" >&2; exit 2; }
ID="$1"
[[ "$ID" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$ ]] || { echo "Release kimliği geçersiz." >&2; exit 2; }
TARGET="/var/www/infinity-ai/releases/$ID"
[[ -f "$TARGET/index.html" ]] || { echo "Web release bulunamadı." >&2; exit 1; }
ln -sfn "$TARGET" /var/www/infinity-ai/current.next
mv -Tf /var/www/infinity-ai/current.next /var/www/infinity-ai/current
printf 'Flutter Web release geri alındı: %s\n' "$ID"
