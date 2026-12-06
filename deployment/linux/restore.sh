#!/usr/bin/env bash
set -Eeuo pipefail
if [[ "${1:-}" != "--confirm-new-path" || $# -ne 4 ]]; then
  echo "Kullanım: sudo -u infinity-ai $0 --confirm-new-path <yedek-dizini> <yeni-db-yolu> <yeni-rapor-dizini>" >&2
  exit 2
fi
BACKUP="$2"; TARGET_DB="$3"; TARGET_REPORTS="$4"
[[ -d "$BACKUP" && -f "$BACKUP/manifest.json" && -f "$BACKUP/infinity.db" && -d "$BACKUP/reports" ]] || { echo "Yedek yapısı eksik." >&2; exit 1; }
[[ "$TARGET_DB" = /var/lib/infinity-ai/* && "$TARGET_REPORTS" = /var/lib/infinity-ai/* ]] || { echo "Hedefler yalnızca /var/lib/infinity-ai altında olabilir." >&2; exit 1; }
[[ ! -e "$TARGET_DB" && ! -e "$TARGET_REPORTS" ]] || { echo "Hedeflerden biri zaten var; mevcut veriye dokunulmadı." >&2; exit 1; }
python3.12 - "$BACKUP" <<'PY'
import hashlib, json, sqlite3, sys
from pathlib import Path
root = Path(sys.argv[1]); manifest = json.loads((root / "manifest.json").read_text())
for rel, expected in manifest["files_sha256"].items():
    path = root / rel
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise SystemExit(f"Checksum uyuşmuyor: {rel}")
with sqlite3.connect(f"file:{root / 'infinity.db'}?mode=ro", uri=True) as db:
    if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise SystemExit("SQLite integrity_check başarısız.")
print("Manifest, checksum ve SQLite bütünlüğü doğrulandı.")
PY
install -d -m 0700 "$(dirname "$TARGET_DB")"
cp -- "$BACKUP/infinity.db" "$TARGET_DB"
cp -a -- "$BACKUP/reports" "$TARGET_REPORTS"
chmod 0600 "$TARGET_DB"
printf 'Yeni konumlara geri yüklendi: %s ve %s. Canlı ayarlar değiştirilmedi.\n' "$TARGET_DB" "$TARGET_REPORTS"
