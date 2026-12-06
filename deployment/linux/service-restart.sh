#!/usr/bin/env bash
set -Eeuo pipefail
sudo -u infinity-ai /opt/infinity-ai/current/deployment/linux/validate-env.sh
sudo systemctl restart infinity-ai
sudo systemctl --no-pager --full status infinity-ai
