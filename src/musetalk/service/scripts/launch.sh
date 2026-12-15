#!/usr/bin/env bash
# Runs the service in the foreground (start.sh runs this under a systemd user unit).
set -euo pipefail
cd -- "$(dirname -- "$(readlink -f -- "${BASH_SOURCE[0]}")")/.."
set -a; source ./config.env; set +a
export TORCH_HOME="$PWD/models/torch" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONUNBUFFERED=1
exec .venv/bin/python musetalk_service.py
