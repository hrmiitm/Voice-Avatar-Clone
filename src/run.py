#!/usr/bin/env python3
"""Make talking-avatar videos: script + speaker -> cloned voice -> lip sync -> results/.

    python3 src/run.py --script environment --speaker anand                  # one video per model
    python3 src/run.py --script motivation --speaker all --model musetalk     # every speaker, one model
    python3 src/run.py --script scripts-text/welcome.md --face clip/priya/priya.mp4 --name Priya
    python3 src/run.py --list                                                 # known scripts and speakers
    python3 src/run.py --manifest                                             # only refresh the page's list

Steps for each speaker: (1) OmniVoice narration, reused from results/ when it exists; (2) MuseTalk and/or
LatentSync lip sync; (3) the script's layout (plain, or the face in a circle over a background);
(4) results/<script>/<model>/<speaker>.mp4 + .wav; (5) results/manifest.js, which index.html reads.

A new --script file is copied into scripts-text/ and added to scripts-text/scripts.json. A new --face is
added to src/speakers.json: its voice comes from the same clip (or --voice); the words are transcribed
with Whisper unless you pass --voice-text. Existing results are skipped unless you pass --force.

Tools are found through these environment variables (defaults in brackets):
    OMNIVOICE_PYTHON   Python with omnivoice   [~/.config/VoiceStudio/runtime/project/.venv/bin/python]
    MUSETALK_DIR       MuseTalk service        [~/services/musetalk]; MUSETALK_URL [http://127.0.0.1:8766]
    LATENTSYNC_DIR     LatentSync checkout     [~/LatentSync]; LATENTSYNC_PYTHON [its .venv-cuda or .venv]
    LATENTSYNC_ARGS    render settings         [--frames 16 --steps 12 --cache-interval 3]
Only the standard library is needed here, plus Pillow for the circle layout.
"""
import argparse
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.request import ProxyHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'src'
RESULTS = ROOT / 'results'
SCRIPTS_DIR = ROOT / 'scripts-text'
SPEAKERS_FILE = SRC / 'speakers.json'
SCRIPTS_FILE = SCRIPTS_DIR / 'scripts.json'
MODELS = {'musetalk': 'MuseTalk 1.5', 'latentsync': 'LatentSync 1.5'}
HOME = Path.home()
http = build_opener(ProxyHandler({}))


def say(message):
    print(message, flush=True)


def run(args, **kwargs):
    subprocess.run([str(a) for a in args], check=True, **kwargs)


def probe(path):
    return json.loads(subprocess.check_output([
        'ffprobe', '-v', 'error', '-show_entries', 'format=duration:stream=codec_type,width,height',
        '-of', 'json', str(path)]))


def duration(path):
    return float(probe(path)['format']['duration'])


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def slug(text):
    return re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-') or 'speaker'


def rel(path):
    return str(Path(path).resolve().relative_to(ROOT))


# ---------- scripts and speakers ----------

def resolve_script(arg, args):
    config = load(SCRIPTS_FILE)
    for entry in config['scripts']:
        if arg in (entry['id'], entry.get('file'), f"scripts-text/{entry.get('file')}"):
            entry = dict(entry)
            if args.layout:
                entry['layout'] = args.layout
            if args.background:
                entry['background'] = rel(args.background)
            return entry
    path = Path(arg)
    if not path.is_file():
        sys.exit(f'Unknown script "{arg}". Use an id from --list or a path to a text/markdown file.')
    target = SCRIPTS_DIR / path.name
    if path.resolve() != target.resolve():
        shutil.copyfile(path, target)
    text = target.read_text(encoding='utf-8')
    bilingual = '## English\n\n' in text and '## हिन्दी\n\n' in text
    entry = {'id': slug(target.stem), 'name': target.stem.replace('-', ' ').replace('_', ' ').title(),
             'file': target.name, 'layout': args.layout or 'plain', 'hindi_at': 14.0 if bilingual else None}
    if entry['layout'] == 'circle':
        if not args.background:
            sys.exit('--layout circle needs --background <image>')
        entry['background'] = rel(args.background)
    config['scripts'].append(entry)
    save(SCRIPTS_FILE, config)
    say(f'Added script "{entry["id"]}" to scripts-text/scripts.json')
    return entry


def omnivoice_python():
    python = Path(os.environ.get('OMNIVOICE_PYTHON', HOME / '.config/VoiceStudio/runtime/project/.venv/bin/python'))
    if not python.exists():
        sys.exit('Set OMNIVOICE_PYTHON to a Python with the omnivoice package (see src/voicestudio/README.md).')
    return python


def add_speaker(args, config):
    face = Path(args.face)
    if not face.is_file():
        sys.exit(f'No such face clip: {face}')
    voice = Path(args.voice) if args.voice else face
    if not any(s['codec_type'] == 'audio' for s in probe(voice)['streams']):
        sys.exit(f'{voice} has no audio: pass --voice <recording of this person>')
    name = args.name or face.parent.name.replace('-', ' ').title()
    ident = args.id or slug(name)
    existing = {s['id']: s for s in config['speakers']}
    if ident in existing:
        if existing[ident]['face'] != rel(face):
            sys.exit(f'Speaker id "{ident}" already exists with another face; pass --id')
        return ident
    start = args.voice_start or 0
    end = args.voice_end or round(min(duration(voice), start + 15), 2)
    transcript = args.voice_text
    if not transcript:
        say(f'Transcribing {voice} ({start}-{end} s) with Whisper...')
        transcript = subprocess.check_output([
            str(omnivoice_python()), str(SRC / 'voicestudio/transcribe.py'), str(voice),
            '--start', str(start), '--end', str(end)], text=True).strip().splitlines()[-1]
        say(f'Transcript: {transcript}')
    config['speakers'].append({
        'id': ident, 'name': name, 'face': rel(face), 'voice': rel(voice),
        'voice_start': start, 'voice_end': end, 'transcript': transcript, 'seeds': {},
    })
    save(SPEAKERS_FILE, config)
    say(f'Added speaker "{ident}" to src/speakers.json (check the transcript there)')
    return ident


# ---------- step 1: narration ----------

def narration(script, speakers, work, args):
    out = work / 'narration'
    out.mkdir(parents=True, exist_ok=True)
    missing = []
    for speaker in speakers:
        found = sorted((RESULTS / script['id']).glob(f"*/{speaker['id']}.wav"))
        if found and not args.force:
            shutil.copyfile(found[0], out / f"{speaker['id']}.wav")
            say(f"{speaker['id']}: reusing narration {rel(found[0])}")
        else:
            missing.append(speaker['id'])
    if missing:
        say(f'Narration with OmniVoice: {", ".join(missing)}')
        extra = (['--seed', str(args.seed)] if args.seed is not None else []) + \
                (['--language', args.language] if args.language else [])
        run([omnivoice_python(), '-u', SRC / 'voicestudio/generate_narration.py',
             '--script', SCRIPTS_DIR / script['file'], '--theme', script['id'], '--out', out, *extra, *missing])
        config = load(SPEAKERS_FILE)   # remember the seed so the take can be reproduced
        for speaker in config['speakers']:
            if speaker['id'] in missing:
                seeds = speaker.setdefault('seeds', {})
                if args.seed is not None or script['id'] not in seeds:
                    seeds[script['id']] = args.seed if args.seed is not None else seeds.get(script['id'], 1234)
        save(SPEAKERS_FILE, config)
    return out


# ---------- step 2: lip sync ----------

def musetalk_call(base, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {'Content-Type': 'application/json'} if data else {}
    return http.open(Request(base + path, data=data, headers=headers), timeout=30)


def musetalk_ready(base):
    try:
        with musetalk_call(base, '/health') as response:
            return json.load(response).get('ready', False)
    except OSError:
        return False


def musetalk(speakers, audio_dir, out):
    base = os.environ.get('MUSETALK_URL', 'http://127.0.0.1:8766')
    service = Path(os.environ.get('MUSETALK_DIR', HOME / 'services/musetalk'))
    started = False
    if not musetalk_ready(base):
        if not (service / 'start.sh').exists():
            sys.exit(f'MuseTalk is not running at {base} and {service}/start.sh was not found (set MUSETALK_DIR).')
        say('Starting the MuseTalk service...')
        run([service / 'start.sh'])
        started = True
    out.mkdir(parents=True, exist_ok=True)
    try:
        jobs = {}
        for speaker in speakers:
            with musetalk_call(base, '/v1/lipsync?wait=false', {
                'video_path': str(ROOT / speaker['face']), 'audio_path': str(audio_dir / f"{speaker['id']}.wav"),
                'crop': 'full', 'format': 'mp4', 'fps': 25,
            }) as response:
                jobs[speaker['id']] = json.load(response)['id']
            say(f"{speaker['id']}: MuseTalk job {jobs[speaker['id']]} queued")
        shown = {}
        while jobs:
            for ident, job in list(jobs.items()):
                with musetalk_call(base, f'/jobs/{job}') as response:
                    info = json.load(response)
                if info['status'] == 'error':
                    raise RuntimeError(f'{ident}: MuseTalk failed: {info.get("error", info["message"])}')
                if info['status'] != 'done':
                    mark = int(info['progress'] * 10)
                    if shown.get(ident) != mark:
                        say(f"{ident}: MuseTalk {info['status']} {info['progress']:.0%}")
                        shown[ident] = mark
                    continue
                with musetalk_call(base, info['result_url']) as response, (out / f'{ident}.mp4').open('wb') as file:
                    shutil.copyfileobj(response, file)
                del jobs[ident]
            time.sleep(3)
    finally:
        if started:
            run([service / 'stop.sh'])
    return started


def latentsync(speakers, audio_dir, out):
    checkout = Path(os.environ.get('LATENTSYNC_DIR', HOME / 'LatentSync'))
    python = os.environ.get('LATENTSYNC_PYTHON')
    if not python:
        python = next((p for p in (checkout / '.venv-cuda/bin/python', checkout / '.venv/bin/python') if p.exists()), None)
    if not python or not (checkout / 'checkpoints/latentsync_unet.pt').exists():
        sys.exit(f'LatentSync not found at {checkout} (set LATENTSYNC_DIR / LATENTSYNC_PYTHON, see src/latentsync).')
    faces = out / 'faces'
    faces.mkdir(parents=True, exist_ok=True)
    jobs = []
    for speaker in speakers:
        source, face = ROOT / speaker['face'], faces / f"{speaker['id']}.mp4"
        still = source.suffix.lower() in ('.png', '.jpg', '.jpeg', '.webp')
        # 25 fps, at most 720 px high, even sizes: the same preparation as our published runs
        run(['ffmpeg', '-v', 'error', '-nostdin', '-y', *(['-framerate', '25'] if still else []), '-i', source,
             '-vf', "fps=25,scale='if(gt(ih,720),-2,trunc(iw/2)*2)':'if(gt(ih,720),720,trunc(ih/2)*2)':flags=lanczos,setsar=1",
             *(['-frames:v', '1'] if still else []), '-an', '-c:v', 'libx264', '-preset', 'fast', '-crf', '16',
             '-pix_fmt', 'yuv420p', face])
        audio = audio_dir / f"{speaker['id']}.wav"
        jobs.append({'video': str(face), 'audio': str(audio), 'output': str(out / f"{speaker['id']}.mp4"),
                     'seconds': round(duration(audio), 3)})
    manifest = out / 'jobs.json'
    save(manifest, jobs)
    settings = shlex.split(os.environ.get('LATENTSYNC_ARGS', '--frames 16 --steps 12 --cache-interval 3'))
    env = dict(os.environ, PYTHONPATH=str(checkout), HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1',
               NO_ALBUMENTATIONS_UPDATE='1', OMP_NUM_THREADS='4', OPENBLAS_NUM_THREADS='2', TQDM_MININTERVAL='4')
    say(f'LatentSync: {len(jobs)} video(s) with {" ".join(settings)}')
    run([python, '-u', SRC / 'latentsync/run_15.py', manifest, *settings], cwd=checkout, env=env)


# ---------- steps 3-5: layout, publish, manifest ----------

def finish(script, speaker, model, raw, audio, work):
    target = RESULTS / script['id'] / model
    target.mkdir(parents=True, exist_ok=True)
    info = probe(raw)
    if {s['codec_type'] for s in info['streams']} != {'audio', 'video'} or \
            abs(float(info['format']['duration']) - duration(audio)) > .1:
        raise ValueError(f'{raw}: unexpected lip-sync output {info}')
    final = target / f"{speaker['id']}.mp4"
    if script.get('layout') == 'circle':
        sys.path.insert(0, str(SRC))
        import layout
        circle = speaker.get('circle') or layout.default_circle(raw)
        staged = work / f"{model}-{speaker['id']}-layout.mp4"
        layout.compose(raw, staged, ROOT / script['background'], circle)
        shutil.move(staged, final)
    else:
        run(['ffmpeg', '-v', 'error', '-nostdin', '-y', '-i', raw, '-c', 'copy', '-movflags', '+faststart', final])
    shutil.copyfile(audio, final.with_suffix('.wav'))
    say(f'Saved {rel(final)}')


def write_manifest():
    scripts = load(SCRIPTS_FILE)['scripts']
    speakers = load(SPEAKERS_FILE)['speakers']
    videos = [f'{p.parent.parent.name}/{p.parent.name}/{p.stem}' for p in RESULTS.glob('*/*/*.mp4')]
    # walkthrough scripts (made with demo/tools): <folder>/walkthrough-<speaker>.mp4 -> "<script>/<walkthrough>/<speaker>"
    for s in scripts:
        for w in s.get('walkthroughs', []):
            videos += [f"{s['id']}/{w['id']}/{p.stem.removeprefix('walkthrough-')}"
                       for p in (ROOT / w['folder']).glob('walkthrough-*.mp4')]
    videos.sort()
    data = {
        'models': [{'id': k, 'name': v} for k, v in MODELS.items()],
        'scripts': [{'id': s['id'], 'name': s['name'], 'hindi_at': s.get('hindi_at'),
                     **({'walkthroughs': s['walkthroughs']} if s.get('walkthroughs') else {})} for s in scripts],
        'speakers': [{'id': s['id'], 'name': s['name'], 'original': s['voice']} for s in speakers],
        'videos': videos,
    }
    (RESULTS / 'manifest.js').write_text(
        '// Written by src/run.py: the videos index.html can show.\nwindow.VOICE_AVATAR_RESULTS = '
        + json.dumps(data, ensure_ascii=False, indent=1) + ';\n', encoding='utf-8')
    say(f'Updated results/manifest.js ({len(videos)} videos)')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--script', help='script id (see --list) or a path to a new script file')
    parser.add_argument('--speaker', nargs='+', default=[], help='speaker ids, or "all"')
    parser.add_argument('--model', choices=['musetalk', 'latentsync', 'both'], default='both')
    parser.add_argument('--face', help='new speaker: face video or photo')
    parser.add_argument('--voice', help='new speaker: recording to clone (default: the face video)')
    parser.add_argument('--voice-start', type=float, help='new speaker: start of the part to clone, seconds')
    parser.add_argument('--voice-end', type=float, help='new speaker: end of it (default: start + 15 s)')
    parser.add_argument('--voice-text', help='new speaker: exact words in that part (default: transcribe)')
    parser.add_argument('--name', help='new speaker: display name')
    parser.add_argument('--id', help='new speaker: id (default: from the name)')
    parser.add_argument('--layout', choices=['plain', 'circle'], help='override the script\'s layout')
    parser.add_argument('--background', help='image behind the circle layout')
    parser.add_argument('--seed', type=int, help='narration seed (new take)')
    parser.add_argument('--language', help='plain scripts: language code for OmniVoice, e.g. en or hi')
    parser.add_argument('--force', action='store_true', help='redo narration and videos that already exist')
    parser.add_argument('--keep-work', action='store_true', help='keep the temporary working folder')
    parser.add_argument('--list', action='store_true', help='show scripts and speakers, then stop')
    parser.add_argument('--manifest', action='store_true', help='only rebuild results/manifest.js')
    args = parser.parse_args()

    if args.list:
        say('Scripts:  ' + ', '.join(s['id'] for s in load(SCRIPTS_FILE)['scripts']))
        say('Speakers: ' + ', '.join(s['id'] for s in load(SPEAKERS_FILE)['speakers']))
        return
    if args.manifest:
        return write_manifest()
    if not args.script or not (args.speaker or args.face):
        parser.error('give --script and --speaker (or --face for a new speaker)')

    script = resolve_script(args.script, args)
    if script.get('walkthroughs'):
        sys.exit(f'"{script["id"]}" is a page walkthrough: make it with demo/tools (see demo/README.md).')
    config = load(SPEAKERS_FILE)
    ids = [s['id'] for s in config['speakers']] if 'all' in args.speaker else list(args.speaker)
    if args.face:
        ids.append(add_speaker(args, config))
    known = {s['id']: s for s in load(SPEAKERS_FILE)['speakers']}
    unknown = [i for i in ids if i not in known]
    if unknown:
        sys.exit(f'Unknown speaker(s): {", ".join(unknown)}. See --list, or add one with --face.')
    speakers = [known[i] for i in dict.fromkeys(ids)]
    models = list(MODELS) if args.model == 'both' else [args.model]

    work = Path(tempfile.mkdtemp(prefix=f"voice-avatar-{script['id']}-"))
    say(f'Working folder: {work}')
    try:
        audio_dir = narration(script, speakers, work, args)
        musetalk_running_before = musetalk_ready(os.environ.get('MUSETALK_URL', 'http://127.0.0.1:8766'))
        for model in models:
            todo = [s for s in speakers if args.force or not (RESULTS / script['id'] / model / f"{s['id']}.mp4").exists()]
            for s in speakers:
                if s not in todo:
                    say(f"{s['id']}: {model} result exists, skipping (use --force to redo)")
            if not todo:
                continue
            out = work / model
            if model == 'musetalk':
                musetalk(todo, audio_dir, out)
            else:
                if musetalk_running_before:
                    say('Note: the MuseTalk service is running and holds GPU memory; stop it if LatentSync runs out of memory.')
                latentsync(todo, audio_dir, out)
            for speaker in todo:
                finish(script, speaker, model, out / f"{speaker['id']}.mp4", audio_dir / f"{speaker['id']}.wav", work)
        write_manifest()
    finally:
        if args.keep_work:
            say(f'Kept {work}')
        else:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == '__main__':
    main()
