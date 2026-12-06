#!/usr/bin/env bash
set -Eeuo pipefail
[[ -r /etc/infinity-ai/backend.env ]] || { echo "Özel ortam dosyası eksik." >&2; exit 1; }
[[ $# -gt 0 ]] || { echo "Kullanım: $0 <rotate-demo-password|list-demo-users-needing-rotation|validate-deployment> [argümanlar]" >&2; exit 2; }
set -a
# shellcheck disable=SC1091
. /etc/infinity-ai/backend.env
set +a
BASE=/opt/infinity-ai/current/backend
cd "$BASE"
exec "$BASE/.venv/bin/python" -m app.operator_cli "$@"
