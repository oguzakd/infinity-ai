#!/usr/bin/env bash
set -Eeuo pipefail
[[ "$(id -u)" -eq 0 ]] || { echo "sudo ile çalıştırın." >&2; exit 1; }
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
  ca-certificates curl git python3.12 python3.12-venv python3.12-dev \
  build-essential libsqlite3-dev espeak-ng sqlite3 ufw rsync
printf '\nBağımlılıklar kuruldu. Caddy deposu ve firewall kuralları bu betik tarafından değiştirilmedi.\n'
