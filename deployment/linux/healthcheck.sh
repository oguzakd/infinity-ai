#!/usr/bin/env bash
set -Eeuo pipefail
URL="${1:-http://127.0.0.1:8000/health}"
curl --fail --silent --show-error --max-time 5 "$URL"
printf '\n'
