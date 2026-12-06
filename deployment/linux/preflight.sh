#!/usr/bin/env bash
set -Eeuo pipefail

fail() { printf 'Ön kontrol başarısız: %s\n' "$*" >&2; exit 1; }
[[ "$(id -u)" -eq 0 ]] || fail "sudo ile çalıştırın."
[[ -r /etc/os-release ]] || fail "/etc/os-release okunamıyor."
# shellcheck disable=SC1091
. /etc/os-release
[[ "${ID:-}" == ubuntu && "${VERSION_ID:-}" == 24.04 ]] || fail "Ubuntu 24.04 LTS gerekiyor; bulunan: ${PRETTY_NAME:-bilinmiyor}."
command -v python3.12 >/dev/null || fail "python3.12 bulunamadı."
python3.12 -c 'import sys; assert sys.version_info[:2] == (3, 12)' || fail "Python 3.12 gerekli."
command -v systemctl >/dev/null || fail "systemd bulunamadı."
[[ -d /opt && -d /etc && -d /var/lib ]] || fail "Beklenen sistem dizinleri yok."
if id infinity-ai >/dev/null 2>&1; then
  [[ "$(id -u infinity-ai)" -ne 0 ]] || fail "infinity-ai hesabı root olamaz."
fi
printf 'Ön kontrol başarılı: %s; Python %s; systemd mevcut.\n' "$PRETTY_NAME" "$(python3.12 --version 2>&1)"
printf 'Bu kontrol ağ bağlantısı kurmaz, paket yüklemez ve mevcut veriye dokunmaz.\n'
