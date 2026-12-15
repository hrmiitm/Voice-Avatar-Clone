#!/usr/bin/env bash
set -euo pipefail

repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd -- "$repo"
workspace=${1:?Provide the voice-avatar workspace path}
state=${2:?Provide the existing local run directory}
shift 2

export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 NO_ALBUMENTATIONS_UPDATE=1
export OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=2 TQDM_MININTERVAL=4
interpreter="$repo/.venv-cuda/bin/python"

"$interpreter" -u -m local.run_15 "$state/batch.json" "$@" &
worker=$!
trap 'kill -TERM "$worker" 2>/dev/null || true' TERM INT
last_count=0

while kill -0 "$worker" 2>/dev/null; do
    count=$(find "$state/rendered" -maxdepth 1 -type f -name '*.mp4' ! -name '*.partial.mp4' -printf '.' | wc -c)
    if (( count > last_count )); then
        if "$interpreter" -u local/voice_avatar.py publish-ready "$workspace" "$state"; then
            last_count=$count
        fi
    fi
    sleep 12
done

render_status=0
wait "$worker" || render_status=$?
publish_status=0
"$interpreter" -u local/voice_avatar.py publish "$workspace" "$state" || publish_status=$?
if (( render_status != 0 )); then
    exit "$render_status"
fi
exit "$publish_status"
