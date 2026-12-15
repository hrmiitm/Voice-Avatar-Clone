#!/usr/bin/env bash
# Starts the MuseTalk service as a transient systemd user unit and waits until the models are loaded.
# start.sh --foreground runs it attached to this terminal instead (Ctrl+C stops it).
set -euo pipefail
cd -- "$(dirname -- "$(readlink -f -- "${BASH_SOURCE[0]}")")"
if [[ ${1:-} == --foreground ]]; then exec ./scripts/launch.sh; fi
[[ $# == 0 ]] || { echo "Usage: $0 [--foreground]" >&2; exit 2; }
source ./config.env
[[ -x .venv/bin/python && -s models/musetalkV15/unet.pth ]] || { echo "Run $PWD/setup.sh first." >&2; exit 1; }
unit=musetalk.service
if ! systemctl --user is-active --quiet "$unit"; then
    systemd-run --user --quiet --collect --unit="$unit" \
        --property=Restart=on-failure --property=RestartSec=3 --property=StartLimitBurst=3 --property=StartLimitIntervalSec=120 --property=TimeoutStopSec=20 --property=KillMode=mixed \
        --property=MemoryHigh=5G --property=MemoryMax=7G --property=MemorySwapMax=1G \
        --working-directory="$PWD" "$PWD/scripts/launch.sh"
fi
url="http://127.0.0.1:$MUSETALK_PORT"
for ((i = 0; i < 180; i++)); do
    health=$(curl --noproxy '*' -fsS --max-time 2 "$url/health" 2>/dev/null) || health=
    if [[ $health == *'"ready":true'* ]]; then echo "MuseTalk is ready at $url (API docs: $url/docs)"; exit 0; fi
    if [[ $health == *'"error":"'* ]]; then echo "MuseTalk failed to load: $health" >&2; exit 1; fi
    systemctl --user is-active --quiet "$unit" || [[ $(systemctl --user show -p ActiveState --value "$unit") == activating ]] || break
    sleep 1
done
echo "MuseTalk did not become ready. Check: journalctl --user -u $unit -n 100 --no-pager" >&2
exit 1
