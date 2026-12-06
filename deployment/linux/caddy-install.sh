#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
[[ "$(id -u)" -eq 0 ]] || { echo "sudo ile çalıştırın." >&2; exit 1; }
command -v caddy >/dev/null || { echo "Caddy kurulu değil; resmi Ubuntu kurulum adımını izleyin." >&2; exit 1; }
[[ -d /etc/caddy ]] || { echo "/etc/caddy bulunamadı." >&2; exit 1; }
[[ ! -e /etc/caddy/Caddyfile ]] || { echo "Mevcut Caddyfile korunuyor. Var olan siteleri inceleyip birleştirmeyi elle planlayın." >&2; exit 1; }
install -o root -g root -m 0644 "$SCRIPT_DIR/caddy/Caddyfile" /etc/caddy/Caddyfile
caddy validate --config /etc/caddy/Caddyfile
printf 'Caddyfile staged and validated for infinity.orvantalaskir.com; Caddy was not started or reloaded.\n'
