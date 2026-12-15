#!/usr/bin/env bash
# End-to-end test of the running service with MuseTalk's sample video and audio (start.sh first).
set -euo pipefail
cd -- "$(dirname -- "$(readlink -f -- "${BASH_SOURCE[0]}")")"
source ./config.env
exec .venv/bin/python scripts/smoke_test.py "http://127.0.0.1:$MUSETALK_PORT"
