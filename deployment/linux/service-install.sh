#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
[[ "$(id -u)" -eq 0 ]] || { echo "sudo ile çalıştırın." >&2; exit 1; }
install -o root -g root -m 0644 "$SCRIPT_DIR/systemd/infinity-ai.service" /etc/systemd/system/infinity-ai.service
systemctl daemon-reload
printf 'Unit kuruldu; servis başlatılmadı. Önce /etc/infinity-ai/backend.env ve migration/preflight adımlarını tamamlayın.\n'
