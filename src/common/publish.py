"""Copy finished videos and their narration into the folders the demo page reads.

    python3 src/common/publish.py --theme motivation --from /tmp/exports --to motivation-videos [ids]

Copies <from>/<id>-<theme>.mp4 and .wav to <to>/, after checking each MP4 is 30 s with video and audio.
Folders the page knows: <theme>-videos (MuseTalk 1.5) and <theme>-videos-2 (LatentSync 1.5); see VERSIONS
in index.html to add another.
"""
import argparse
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--theme', required=True)
    parser.add_argument('--from', dest='source', type=Path, required=True)
    parser.add_argument('--to', type=Path, required=True, help='e.g. environment-videos (relative to the project root)')
    parser.add_argument('ids', nargs='*')
    args = parser.parse_args()

    target = args.to if args.to.is_absolute() else ROOT / args.to
    target.mkdir(parents=True, exist_ok=True)
    videos = sorted(args.source.glob(f'*-{args.theme}.mp4'))
    if args.ids:
        videos = [v for v in videos if v.name.removesuffix(f'-{args.theme}.mp4') in args.ids]
    if not videos:
        raise SystemExit(f'No *-{args.theme}.mp4 in {args.source}')
    for video in videos:
        meta = json.loads(subprocess.check_output([
            'ffprobe', '-v', 'error', '-show_entries', 'format=duration:stream=codec_type', '-of', 'json', video]))
        kinds = {s['codec_type'] for s in meta['streams']}
        if kinds != {'audio', 'video'} or abs(float(meta['format']['duration']) - 30) > .1:
            raise ValueError(f'{video}: expected 30 s with video and audio, got {meta}')
        for file in (video, video.with_suffix('.wav')):
            if file.exists():
                shutil.copy2(file, target / file.name)
        print(f'{video.name} -> {target}', flush=True)


if __name__ == '__main__':
    main()
