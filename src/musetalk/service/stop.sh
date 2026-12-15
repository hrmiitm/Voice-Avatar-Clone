#!/usr/bin/env bash
set -euo pipefail
unit=musetalk.service
if [[ $(systemctl --user show -p LoadState --value "$unit") == loaded ]]; then systemctl --user stop "$unit"; fi
echo "MuseTalk service stopped."
