#!/usr/bin/env bash
set -Eeuo pipefail
[[ -r /etc/infinity-ai/backend.env ]] || { echo "Özel ortam dosyası eksik." >&2; exit 1; }
set -a
# shellcheck disable=SC1091
. /etc/infinity-ai/backend.env
set +a
BASE=/opt/infinity-ai/current/backend
[[ -x "$BASE/.venv/bin/python" ]] || { echo "Aktif release venv bulunamadı." >&2; exit 1; }
[[ "${1:-}" == "--fresh-demo-database" ]] || { echo "Kullanım: sudo -u infinity-ai $0 --fresh-demo-database" >&2; exit 2; }
# Read DB path through Pydantic settings without sourcing the untrusted env file as shell.
DB_PATH="$(cd "$BASE" && "$BASE/.venv/bin/python" -c 'from app.config import get_settings; print(get_settings().database_url.removeprefix("sqlite:///"))')"
[[ "$DB_PATH" = /var/lib/infinity-ai/* ]] || { echo "Seed yalnızca /var/lib/infinity-ai altında izinli." >&2; exit 1; }
[[ ! -e "$DB_PATH" ]] || { echo "Veritabanı zaten mevcut; seed durduruldu ve veri korunuyor: $DB_PATH" >&2; exit 1; }
cd "$BASE"
"$BASE/.venv/bin/alembic" upgrade head
"$BASE/.venv/bin/python" scripts/seed_demo.py
"$BASE/.venv/bin/alembic" check
