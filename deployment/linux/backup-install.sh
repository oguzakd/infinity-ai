#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
[[ "$(id -u)" -eq 0 ]] || { echo "sudo ile çalıştırın." >&2; exit 1; }
install -o root -g root -m 0644 "$SCRIPT_DIR/backup.service" /etc/systemd/system/infinity-ai-backup.service
install -o root -g root -m 0644 "$SCRIPT_DIR/backup.timer" /etc/systemd/system/infinity-ai-backup.timer
systemctl daemon-reload
systemctl enable --now infinity-ai-backup.timer
systemctl list-timers infinity-ai-backup.timer
