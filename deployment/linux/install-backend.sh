#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd -- "$SCRIPT_DIR/../.." && pwd)"
[[ "$(id -u)" -eq 0 ]] || { echo "sudo ile çalıştırın." >&2; exit 1; }
[[ -f "$ROOT/backend/pyproject.toml" ]] || { echo "Backend proje dosyası bulunamadı." >&2; exit 1; }
RELEASE_ID="${1:-}"
[[ "$RELEASE_ID" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$ ]] || { echo "Kullanım: sudo $0 <release-id>" >&2; exit 2; }
BASE=/opt/infinity-ai
RELEASE="$BASE/releases/$RELEASE_ID"
[[ ! -e "$RELEASE" ]] || { echo "Release zaten var; üzerine yazılmadı: $RELEASE" >&2; exit 1; }
getent group infinity-ai >/dev/null || groupadd --system infinity-ai
id infinity-ai >/dev/null 2>&1 || useradd --system --gid infinity-ai --home-dir /nonexistent --no-create-home --shell /usr/sbin/nologin infinity-ai
install -d -o root -g infinity-ai -m 0750 "$BASE/releases" "$RELEASE" \
  /etc/infinity-ai /var/lib/infinity-ai/reports
install -d -o infinity-ai -g infinity-ai -m 0700 /var/backups/infinity-ai
install -d -o root -g root -m 0755 /var/www/infinity-ai /var/www/infinity-ai/releases
for item in backend infinity_app docs deployment scripts README.md AGENTS.md; do
  [[ -e "$ROOT/$item" ]] || continue
  rsync -a --include='.env.example' --exclude='.env*' --exclude='*.env' --exclude='*.env.*' \
    --exclude='.git' --exclude='.venv' --exclude='*.db' --exclude='*.db-*' \
    --exclude='*.sqlite*' --exclude='.private_reports' --exclude='reports' \
    --exclude='*.pdf' --exclude='*.xlsx' --exclude='*.csv' --exclude='*.docx' --exclude='*.log' \
    --exclude='*.zip' --exclude='*.tar' --exclude='*.gz' --exclude='*.7z' \
    --exclude='*.pem' --exclude='*.p12' --exclude='*.pfx' --exclude='*.key' --exclude='*.wav' \
    --exclude='.dart_tool' --exclude='build' --exclude='*.wav' \
    "$ROOT/$item" "$RELEASE/"
done
chown -R root:infinity-ai "$RELEASE"
find "$RELEASE" -type d -exec chmod 0750 {} +
python3.12 -m venv "$RELEASE/backend/.venv"
"$RELEASE/backend/.venv/bin/pip" install --disable-pip-version-check "$RELEASE/backend"
chmod -R a+rX "$RELEASE/backend/.venv"
if [[ ! -e "$BASE/current" && ! -L "$BASE/current" ]]; then
  ln -s "$RELEASE" "$BASE/current"
fi
printf 'Release hazırlanmış: %s\n' "$RELEASE"
printf 'Veri tabanı, raporlar, ortam dosyası veya servis bağlantısı değiştirilmedi.\n'
