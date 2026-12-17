"""Lip-sync a speaker to a walkthrough's voice-over with MuseTalk 1.5, as src/run.py does.

    python3 demo/tools/lipsync.py demo/blog-1 --speaker anand

Reads <demo>/tour/<speaker>/narration.wav (from narrate.py) and the speaker's face video (src/speakers.json), cut to
the hand-free stretch in demo/tools/presenters.json. Starts the MuseTalk service if it isn't running and stops it
again afterwards. Writes <demo>/tour/<speaker>/face.mp4 (the face square, as in the circle layout, 400 x 400,
25 fps, with the voice-over as its sound) and face.jpg (its first frame). Only the standard library is needed.
"""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
import run  # noqa: E402  (src/run.py: the MuseTalk call)

SIZE = 400


def ffmpeg(*args):
    subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-y', *map(str, args)], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('demo', type=Path)
    parser.add_argument('--speaker', required=True)
    args = parser.parse_args()
    demo = args.demo.resolve()
    speaker = next(s for s in json.loads((ROOT / 'src/speakers.json').read_text())['speakers'] if s['id'] == args.speaker)
    footage = json.loads((ROOT / 'demo/tools/presenters.json').read_text()).get(args.speaker, {}).get('footage')
    out, work = demo / 'tour' / args.speaker, demo / 'build' / args.speaker
    (work / 'audio').mkdir(parents=True, exist_ok=True)
    face = ROOT / speaker['face']
    if footage:                                   # only the stretch without hands in frame
        start, end = footage
        face = work / 'footage.mp4'
        ffmpeg('-ss', start, '-i', ROOT / speaker['face'], '-t', end - start, '-an', '-c:v', 'libx264', '-preset', 'fast',
               '-crf', '14', '-pix_fmt', 'yuv420p', face)
    shutil.copy(out / 'narration.wav', work / 'audio' / f'{args.speaker}.wav')
    run.musetalk([{**speaker, 'face': str(face)}], work / 'audio', work / 'musetalk')
    if crop := speaker.get('circle', {}).get('crop'):
        size, x, y = crop
    else:                                         # no face square in speakers.json: the centre square
        w, h = map(int, subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                    'stream=width,height', '-of', 'csv=p=0', work / 'musetalk' / f'{args.speaker}.mp4'], text=True).split(','))
        size = min(w, h); x, y = (w - size) // 2, 0
    ffmpeg('-i', work / 'musetalk' / f'{args.speaker}.mp4', '-i', out / 'narration.wav', '-map', '0:v', '-map', '1:a',
           '-vf', f'crop={size}:{size}:{x}:{y},scale={SIZE}:{SIZE}:flags=lanczos,fps=25,format=yuv420p',
           '-c:v', 'libx264', '-preset', 'slow', '-crf', '22', '-c:a', 'aac', '-b:a', '128k', '-shortest',
           '-movflags', '+faststart', out / 'face.mp4')
    ffmpeg('-i', out / 'face.mp4', '-frames:v', '1', '-q:v', '3', out / 'face.jpg')
    print(f'{out.relative_to(ROOT)}/face.mp4 written')


if __name__ == '__main__':
    main()
