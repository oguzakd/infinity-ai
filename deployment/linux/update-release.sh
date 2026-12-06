#!/usr/bin/env bash
set -Eeuo pipefail
[[ "$(id -u)" -eq 0 ]] || { echo "sudo ile çalıştırın." >&2; exit 1; }
ID="${1:-}"
[[ "$ID" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$ ]] || { echo "Kullanım: sudo $0 <kurulmuş-release-id>" >&2; exit 2; }
TARGET="/opt/infinity-ai/releases/$ID"
[[ -d "$TARGET/backend/.venv" ]] || { echo "Kurulu release bulunamadı." >&2; exit 1; }
[[ -f /etc/infinity-ai/backend.env ]] || { echo "Özel ortam dosyası eksik." >&2; exit 1; }
sudo -u infinity-ai "$TARGET/deployment/linux/validate-env.sh" "$ID"
OLD="$(readlink -f /opt/infinity-ai/current 2>/dev/null || true)"
ln -sfn "$TARGET" /opt/infinity-ai/current.next
mv -Tf /opt/infinity-ai/current.next /opt/infinity-ai/current
if ! systemctl restart infinity-ai || ! curl --fail --silent --show-error --max-time 10 http://127.0.0.1:8000/health; then
  if [[ -n "$OLD" ]]; then
    ln -sfn "$OLD" /opt/infinity-ai/current.next
    mv -Tf /opt/infinity-ai/current.next /opt/infinity-ai/current
    systemctl restart infinity-ai || true
  fi
  echo "Yeni release sağlıklı değil. Kod bağlantısı eski release'e döndürüldü; veritabanı migration'ı otomatik geri alınmadı: ${OLD:-yok}" >&2
  exit 1
fi
printf '\nRelease etkin: %s. Önceki release saklandı: %s\n' "$ID" "${OLD:-yok}"
