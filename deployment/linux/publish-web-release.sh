#!/usr/bin/env bash
set -Eeuo pipefail
if [[ "$(id -u)" -ne 0 || $# -ne 3 ]]; then
  echo "Kullanım: sudo $0 <tar.gz> <release-id> <sha256>" >&2; exit 2
fi
ARCHIVE="$1"; ID="$2"; EXPECTED="$3"
[[ "$ID" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$ ]] || { echo "Release kimliği geçersiz." >&2; exit 2; }
[[ "$EXPECTED" =~ ^[a-fA-F0-9]{64}$ ]] || { echo "SHA-256 biçimi geçersiz." >&2; exit 2; }
[[ -f "$ARCHIVE" ]] || { echo "Web release arşivi bulunamadı." >&2; exit 1; }
ACTUAL="$(sha256sum -- "$ARCHIVE" | cut -d ' ' -f1)"
[[ "${ACTUAL,,}" == "${EXPECTED,,}" ]] || { echo "SHA-256 uyuşmuyor; dosya açılmadı." >&2; exit 1; }
BASE=/var/www/infinity-ai
TARGET="$BASE/releases/$ID"
[[ ! -e "$TARGET" ]] || { echo "Web release zaten var; üzerine yazılmadı." >&2; exit 1; }
install -d -o root -g root -m 0755 "$TARGET"
python3.12 - "$ARCHIVE" "$TARGET" <<'PY'
import pathlib, sys, tarfile
archive, destination = sys.argv[1:]
root = pathlib.Path(destination).resolve()
with tarfile.open(archive, "r:gz") as bundle:
    members = bundle.getmembers()
    if not members:
        raise SystemExit("Web arşivi boş.")
    forbidden = (".env", ".db", ".sqlite", ".pdf", ".xlsx", ".csv", ".pem", ".key", ".p12", ".pfx", ".zip", ".bak", ".backup")
    for member in members:
        relative = pathlib.PurePosixPath(member.name)
        if relative.is_absolute() or ".." in relative.parts or member.issym() or member.islnk() or not (member.isfile() or member.isdir()):
            raise SystemExit("Arşiv güvenli olmayan yol veya dosya türü içeriyor.")
        if any(member.name.lower().endswith(ext) for ext in forbidden):
            raise SystemExit("Arşivde özel dosya uzantısı bulundu.")
    bundle.extractall(root, filter="data")
for path in root.rglob("*"):
    if path.is_dir(): path.chmod(0o755)
    else: path.chmod(0o644)
root.chmod(0o755)
if not (root / "index.html").is_file():
    raise SystemExit("Flutter Web index.html bulunamadı.")
PY
chown -R root:root "$TARGET"
if [[ -e "$BASE/current" && ! -L "$BASE/current" ]]; then
  echo "Web current bir dizin; üzerine yazılmadı. Mevcut statik kurulumu elle taşıyın." >&2; exit 1
fi
ln -sfn "$TARGET" "$BASE/current.next"
mv -Tf "$BASE/current.next" "$BASE/current"
printf 'Flutter Web release etkin: %s (sha256 %s)\n' "$ID" "$ACTUAL"
