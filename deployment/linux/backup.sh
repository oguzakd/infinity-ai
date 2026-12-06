#!/usr/bin/env bash
set -Eeuo pipefail
BASE=/opt/infinity-ai/current/backend
BACKUP_ROOT=/var/backups/infinity-ai
[[ -x "$BASE/.venv/bin/python" ]] || { echo "Aktif release Python ortamı bulunamadı." >&2; exit 1; }
[[ -d "$BACKUP_ROOT" ]] || { echo "Yedek kök dizini yok; kurulum adımını kontrol edin." >&2; exit 1; }
chmod 0700 "$BACKUP_ROOT"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
DEST="$BACKUP_ROOT/infinity-ai-$STAMP"
RETENTION_DAYS="${INFINITY_AI_BACKUP_RETENTION_DAYS:-30}"
[[ "$RETENTION_DAYS" =~ ^[0-9]{1,4}$ && "$RETENTION_DAYS" -ge 1 && "$RETENTION_DAYS" -le 3650 ]] || { echo "INFINITY_AI_BACKUP_RETENTION_DAYS 1 ile 3650 arasında olmalı." >&2; exit 1; }
install -d -o infinity-ai -g infinity-ai -m 0700 "$DEST"
cd "$BASE"
"$BASE/.venv/bin/python" - "$DEST" <<'PY'
import hashlib, json, os, shutil, sqlite3, sys
from pathlib import Path
from app.config import get_settings

destination = Path(sys.argv[1])
settings = get_settings()
source_db = Path(settings.database_url.removeprefix("sqlite:///"))
reports = Path(settings.report_storage_path)
if source_db.is_symlink() or not source_db.is_file() or not reports.is_dir():
    raise SystemExit("DB veya özel rapor dizini bulunamadı; yedek oluşturulmadı.")
if any(path.is_symlink() for path in reports.rglob("*")):
    raise SystemExit("Rapor dizininde sembolik bağ bulundu; yedek güvenle alınamadı.")
db_copy = destination / "infinity.db"
with sqlite3.connect(f"file:{source_db}?mode=ro", uri=True) as src, sqlite3.connect(db_copy) as dst:
    src.backup(dst)
    integrity = dst.execute("PRAGMA integrity_check").fetchone()[0]
    revision_row = dst.execute("SELECT version_num FROM alembic_version").fetchone()
if integrity != "ok":
    raise SystemExit("SQLite integrity_check başarısız; yedek geçersiz.")
report_copy = destination / "reports"
shutil.copytree(reports, report_copy, symlinks=False)
files = {str(p.relative_to(destination)): hashlib.sha256(p.read_bytes()).hexdigest()
         for p in sorted(destination.rglob("*")) if p.is_file()}
manifest = {"format": 1, "integrity": integrity,
            "alembic_revision": revision_row[0] if revision_row else None,
            "files_sha256": files}
(destination / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
for path in destination.rglob("*"):
    if path.is_file(): os.chmod(path, 0o600)
    elif path.is_dir(): os.chmod(path, 0o700)
print(f"Yedek doğrulandı: {destination}; Alembic={manifest['alembic_revision']}")
PY
find "$BACKUP_ROOT" -mindepth 1 -maxdepth 1 -type d -name 'infinity-ai-*' -mtime "+$RETENTION_DAYS" -exec rm -rf -- {} +
