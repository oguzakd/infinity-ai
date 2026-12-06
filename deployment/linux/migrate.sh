#!/usr/bin/env bash
set -Eeuo pipefail
[[ -r /etc/infinity-ai/backend.env ]] || { echo "Özel ortam dosyası eksik." >&2; exit 1; }
set -a
# shellcheck disable=SC1091
. /etc/infinity-ai/backend.env
set +a
RELEASE_ID="${1:-current}"
if [[ "$RELEASE_ID" == current ]]; then
  BASE=/opt/infinity-ai/current/backend
else
  [[ "$RELEASE_ID" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$ ]] || { echo "Release kimliği geçersiz." >&2; exit 2; }
  BASE="/opt/infinity-ai/releases/$RELEASE_ID/backend"
fi
[[ -x "$BASE/.venv/bin/alembic" ]] || { echo "Aktif release Alembic kurulumu bulunamadı." >&2; exit 1; }
cd "$BASE"
"$BASE/.venv/bin/alembic" upgrade head
"$BASE/.venv/bin/alembic" current
"$BASE/.venv/bin/alembic" check
