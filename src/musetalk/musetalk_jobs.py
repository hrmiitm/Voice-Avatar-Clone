"""Lip-sync narration WAVs onto each speaker's face with the local MuseTalk service (src/musetalk/service).

Start the service first (service/start.sh), then:
    python3 src/musetalk/musetalk_jobs.py --theme environment --narration /tmp/narration --out /tmp/native

For each speaker in src/speakers.json it sends the face (video or photo) and <narration>/<id>-<theme>.wav to
POST /v1/lipsync with the settings we used (full frame, 25 fps, MP4), waits, checks the result is 30 s / 750
frames with audio, and saves <out>/<id>-<theme>.mp4 plus a copy of the WAV. Job ids are kept in
<out>/jobs-<theme>.json, so running it again resumes instead of starting over. Standard library only.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
from time import sleep
from urllib.request import ProxyHandler, Request, build_opener
import wave

ROOT = Path(__file__).resolve().parents[2]
http = build_opener(ProxyHandler({}))


def call(base, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {'Content-Type': 'application/json'} if data is not None else {}
    return http.open(Request(base + path, data=data, headers=headers), timeout=30)


def read_json(base, path, payload=None):
    with call(base, path, payload) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--theme', required=True)
    parser.add_argument('--narration', type=Path, required=True, help='folder with <id>-<theme>.wav')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--speakers', type=Path, default=ROOT / 'src' / 'speakers.json')
    parser.add_argument('--url', default=os.environ.get('MUSETALK_URL', 'http://127.0.0.1:8766'))
    parser.add_argument('ids', nargs='*')
    args = parser.parse_args()

    config = json.loads(args.speakers.read_text(encoding='utf-8'))
    seconds, fps = config['seconds'], 25
    speakers = [s for s in config['speakers'] if not args.ids or s['id'] in args.ids]
    args.out.mkdir(parents=True, exist_ok=True)
    manifest = args.out / f'jobs-{args.theme}.json'
    jobs = json.loads(manifest.read_text()) if manifest.exists() else {}

    # submit: the service runs one job at a time and queues the rest
    for speaker in speakers:
        name = speaker['id']
        output = args.out / f'{name}-{args.theme}.mp4'
        if name in jobs or output.exists():
            continue
        narration = args.narration / f'{name}-{args.theme}.wav'
        with wave.open(str(narration)) as wav:
            if wav.getnframes() != wav.getframerate() * seconds:
                raise ValueError(f'{narration}: expected exactly {seconds} s')
        job = read_json(args.url, '/v1/lipsync?wait=false', {
            'video_path': str(ROOT / speaker['face']),
            'audio_path': str(narration.resolve()),
            'crop': 'full', 'format': 'mp4', 'fps': fps,
        })
        jobs[name] = job['id']
        manifest.write_text(json.dumps(jobs, indent=2))
        print(f'{name}: queued as {job["id"]}', flush=True)

    # collect
    previous = {}
    while True:
        pending = 0
        for name, job_id in jobs.items():
            output = args.out / f'{name}-{args.theme}.mp4'
            if output.exists():
                continue
            info = read_json(args.url, f'/jobs/{job_id}')
            state = info['status']
            if state == 'error':
                raise RuntimeError(f'{name}: {info.get("error", info["message"])}')
            if state != 'done':
                pending += 1
                mark = (state, int(info['progress'] * 10))
                if previous.get(name) != mark:
                    print(f'{name}: {state} {info["progress"]:.0%} ({info["message"]})', flush=True)
                    previous[name] = mark
                continue
            temp = output.with_suffix('.download.mp4')
            with call(args.url, info['result_url']) as response, temp.open('wb') as file:
                shutil.copyfileobj(response, file)
            meta = json.loads(subprocess.check_output([
                'ffprobe', '-v', 'error', '-show_entries',
                'format=duration:stream=codec_type,nb_frames', '-of', 'json', temp,
            ]))
            tracks = {stream['codec_type']: stream for stream in meta['streams']}
            if (set(tracks) != {'audio', 'video'} or abs(float(meta['format']['duration']) - seconds) > .05
                    or tracks['video'].get('nb_frames') != str(seconds * fps)):
                raise ValueError(f'{name}: unexpected MuseTalk output: {meta}')
            shutil.copyfile(args.narration / f'{name}-{args.theme}.wav', output.with_suffix('.wav'))
            os.replace(temp, output)
            print(f'{name}: {output}', flush=True)
        if not pending:
            break
        sleep(4)


if __name__ == '__main__':
    main()
