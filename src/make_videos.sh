#!/usr/bin/env bash
# One command from script to published MuseTalk videos:
#   src/make_videos.sh environment            # all speakers
#   src/make_videos.sh motivation anand jk    # some speakers
# Steps: OmniVoice narration -> MuseTalk lip sync -> (motivation only) quote-image layout -> <theme>-videos/.
# Needs: the MuseTalk service running (src/musetalk/service/start.sh) and a Python with omnivoice.
# For LatentSync videos (<theme>-videos-2/) see src/latentsync/README.md.
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd -- "$root"
theme=${1:?Usage: src/make_videos.sh environment|motivation [speaker ids...]}
shift
[[ -f $theme-script.md ]] || { echo "Missing $theme-script.md in $root" >&2; exit 1; }

# Python with the omnivoice package. Default: VoiceStudio's own runtime.
omnivoice_python=${OMNIVOICE_PYTHON:-$HOME/.config/VoiceStudio/runtime/project/.venv/bin/python}
[[ -x $omnivoice_python ]] || { echo "Set OMNIVOICE_PYTHON to a Python that has omnivoice (see src/voicestudio/README.md)." >&2; exit 1; }
work=${WORK_DIR:-$(mktemp -d "${TMPDIR:-/tmp}/voice-avatar-$theme-XXXXXX")}
mkdir -p "$work"
echo "Working folder: $work"

echo "1/4 Narration (OmniVoice)"
"$omnivoice_python" -u src/voicestudio/generate_narration.py --theme "$theme" --out "$work/narration" "$@"

echo "2/4 Lip sync (MuseTalk service)"
curl --noproxy '*' -fsS --max-time 5 "${MUSETALK_URL:-http://127.0.0.1:8766}/health" >/dev/null \
    || { echo "MuseTalk service is not running: src/musetalk/service/start.sh" >&2; exit 1; }
python3 -u src/musetalk/musetalk_jobs.py --theme "$theme" --narration "$work/narration" --out "$work/native" "$@"

echo "3/4 Layout"
mkdir -p "$work/exports"
if [[ $theme == motivation ]]; then
    # face in a raised circle over clip/motivation-image.png (needs Pillow; crops per speaker are in the script)
    python3 -u src/common/motivation_layout.py "$work" full "$@"
    cp "$work"/native/*-motivation.wav "$work/exports/"
else
    cp "$work"/native/*-"$theme".{mp4,wav} "$work/exports/"
fi

echo "4/4 Publish"
python3 -u src/common/publish.py --theme "$theme" --from "$work/exports" --to "$theme-videos" "$@"
echo "Done. Open index.html to check."
