"""Voice-over for a page walkthrough: one OmniVoice take per "Say:" line of <demo>/script.md, in a speaker's cloned voice.

    PY=~/.config/VoiceStudio/runtime/project/.venv/bin/python     # VoiceStudio's runtime has OmniVoice and faster-whisper
    $PY demo/tools/narrate.py demo/blog-1 --speaker anand [--speed 1.2] [--redo intro-1]

The voice is cloned as src/voicestudio/generate_narration.py does (the speaker's voice, voice_start..voice_end and
transcript in src/speakers.json). Each line is made twice with the same seed: once at its natural pace, then at
--speed times that pace through OmniVoice's own duration setting (no sped-up sound). Every take is transcribed
with Whisper; if the words differ, the next seed is tried and the closest take kept.

OmniVoice's expression tags can be written in a line and are spoken, not read: [laughter], [sigh],
[surprise-oh], [surprise-ah], [question-en], [confirmation-en], [dissatisfaction-hnn] and a few more.
Captions and the Whisper check leave them out.

Writes <demo>/tour/<speaker>/narration.wav, timeline.js (when each line and word is said; the page reads it) and
takes.json (the seeds, so a rerun gives the same audio). Only lines whose text, speed or speaker changed are made
again. Intermediate takes go to <demo>/build/<speaker>/ (not committed).
"""
import argparse
import difflib
import json
from pathlib import Path
import re
import sys
import tempfile

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src' / 'voicestudio'))
from generate_narration import ffmpeg, level, to_array, trim_silence  # noqa: E402

FIRST_SEED, TRIES = 2359, 6
LEAD, GAP, PART_GAP, TAIL = 0.25, 0.15, 0.35, 0.8      # seconds of silence: start, between lines, between parts, end
TAG = re.compile(r'\[[a-z]+(?:-[a-z]+)?\]')


def read_cues(text):
    cues, title = [], None
    for line in text.splitlines():
        if m := re.match(r'^## \d+\.\s*(.+)', line):
            title = m[1].strip()
        elif m := re.match(r'^### (\S+)', line):
            cues.append({'id': m[1], 'part': m[1].split('-')[0], 'chapter': title})
        elif line.startswith('Say:'):
            cues[-1]['text'] = line[4:].strip()
    if missing := [c['id'] for c in cues if not c.get('text')]:
        sys.exit(f'No "Say:" line for {missing}')
    for c in cues:
        c['caption'] = re.sub(r'\s{2,}', ' ', TAG.sub('', c['text'])).strip()
    return cues


ONES = ('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen '
        'seventeen eighteen nineteen').split()
TENS = 'x x twenty thirty forty fifty sixty seventy eighty ninety'.split()


def words_for(n):
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + ('' if n % 10 == 0 else ' ' + ONES[n % 10])
    if n < 1000:
        return ONES[n // 100] + ' hundred' + ('' if n % 100 == 0 else ' and ' + words_for(n % 100))
    return words_for(n // 1000) + ' thousand' + ('' if n % 1000 == 0 else ' ' + words_for(n % 1000))


def norm(s):
    s = TAG.sub(' ', s.lower()).replace('a.i.', 'ai').replace('-', ' ').replace('%', ' percent')
    s = re.sub(r'\d[\d,]*', lambda m: ' ' + words_for(int(m[0].replace(',', ''))) + ' ', s)
    return [w for w in re.sub(r'[^a-z ]', '', s).split() if w != 'and']


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('demo', type=Path, help='the walkthrough folder, with script.md')
    parser.add_argument('--speaker', required=True, help='speaker id from src/speakers.json')
    parser.add_argument('--speed', type=float, default=1.2, help='pace relative to the cloned voice (default 1.2)')
    parser.add_argument('--device', default='cuda')
    parser.add_argument('--steps', type=int, default=32)
    parser.add_argument('--redo', nargs='*', default=[], help='cue ids to make again with a new seed')
    args = parser.parse_args()

    demo = args.demo.resolve()
    cues = read_cues((demo / 'script.md').read_text(encoding='utf-8'))
    out, work = demo / 'tour' / args.speaker, demo / 'build' / args.speaker
    out.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    takes_file = out / 'takes.json'
    takes = json.loads(takes_file.read_text()) if takes_file.exists() else {}
    key = lambda c: f"{args.speed}:{c['text']}"  # noqa: E731
    todo = [c for c in cues if c['id'] in args.redo or takes.get(c['id'], {}).get('key') != key(c)
            or not (work / f"{c['id']}.wav").exists()]
    rate = 24000

    if todo:
        import torch
        from huggingface_hub import snapshot_download
        from omnivoice.models.omnivoice import OmniVoice
        from omnivoice.utils.dtype import tts_dtype_name
        from faster_whisper import WhisperModel

        print(f'Loading OmniVoice on {args.device} for {len(todo)} line(s) in {args.speaker}\'s voice', flush=True)
        model = OmniVoice.from_pretrained(snapshot_download('k2-fsa/OmniVoice'), device_map=args.device,
                                          dtype=getattr(torch, tts_dtype_name(args.device)), allow_tokenizer_fallback=True)
        rate = model.sampling_rate
        asr = WhisperModel('small', device='cpu', compute_type='int8')
        speaker = next((s for s in json.loads((ROOT / 'src/speakers.json').read_text())['speakers']
                        if s['id'] == args.speaker), None)
        if not speaker:
            sys.exit(f'No speaker "{args.speaker}" in src/speakers.json (add one with src/run.py --face ...)')
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            ffmpeg('-i', ROOT / speaker['voice'], '-vn', '-c:a', 'pcm_s16le', tmp / 'reference.wav')
            ffmpeg('-ss', speaker['voice_start'], '-i', tmp / 'reference.wav', '-t',
                   speaker['voice_end'] - speaker['voice_start'], '-ac', 1, '-ar', rate, tmp / 'prompt.wav')
            prompt = model.create_voice_clone_prompt(str(tmp / 'prompt.wav'), ref_text=speaker['transcript'])

            def say(text, seed, duration=None):
                audio = to_array(model.generate(text=text, language='en', voice_clone_prompt=prompt, num_step=args.steps,
                                                seed=seed, **({'duration': duration} if duration else {}))[0])
                return trim_silence(audio, rate)

            for cue in todo:
                old = takes.get(cue['id'], {})
                first = FIRST_SEED + 100 * cues.index(cue)
                if old.get('key') == key(cue):
                    first = old['seed'] + (1 if cue['id'] in args.redo else 0)
                best = None
                for seed in range(first, first + TRIES):
                    audio = say(cue['text'], seed)
                    if args.speed != 1:
                        audio = say(cue['text'], seed, round(len(audio) / rate / args.speed, 2))
                    sf.write(tmp / 'take.wav', audio, rate, subtype='PCM_24')
                    heard = ' '.join(s.text.strip() for s in asr.transcribe(str(tmp / 'take.wav'), language='en')[0])
                    score = difflib.SequenceMatcher(None, norm(cue['text']), norm(heard)).ratio()
                    print(f"  {cue['id']} seed {seed}: {score:.2f} {len(audio) / rate:.2f}s  heard: {heard}", flush=True)
                    if not best or score > best[0]:
                        best = (score, seed, audio, heard)
                    if score >= 0.97:
                        break
                score, seed, audio, heard = best
                sf.write(work / f"{cue['id']}.wav", audio, rate, subtype='PCM_24')
                takes[cue['id']] = {'key': key(cue), 'seed': seed, 'score': round(score, 3), 'heard': heard}
                takes_file.write_text(json.dumps(takes, indent=1, ensure_ascii=False) + '\n')
                print(f"{cue['id']}: seed {seed}, match {score:.2f}" + ('' if score >= 0.97 else '  <- CHECK BY EAR'), flush=True)

    # when each word is said (Whisper word timestamps), for captions and highlights
    stale = [c for c in cues if takes[c['id']].get('words_for') != takes[c['id']]['seed'] or c in todo]
    if stale:
        from faster_whisper import WhisperModel
        asr = WhisperModel('small', device='cpu', compute_type='int8')
        for cue in stale:
            segments = asr.transcribe(str(work / f"{cue['id']}.wav"), language='en', word_timestamps=True)[0]
            takes[cue['id']]['words'] = [{'w': w.word.strip(), 's': round(w.start, 2), 'e': round(w.end, 2)}
                                         for s in segments for w in s.words]
            takes[cue['id']]['words_for'] = takes[cue['id']]['seed']
        takes_file.write_text(json.dumps(takes, indent=1, ensure_ascii=False) + '\n')

    # join: short breaths inside a part, longer ones between parts
    parts, timeline, t = [np.zeros(round(rate * LEAD), dtype=np.float32)], [], LEAD
    for k, cue in enumerate(cues):
        audio, r = sf.read(work / f"{cue['id']}.wav", dtype='float32')
        if r != rate:
            sys.exit(f"{cue['id']}.wav is {r} Hz, expected {rate}")
        timeline.append({'id': cue['id'], 'part': cue['part'], 'chapter': cue['chapter'], 'text': cue['caption'],
                         'start': round(t, 3), 'end': round(t + len(audio) / rate, 3), 'words': takes[cue['id']]['words']})
        t += len(audio) / rate
        gap = TAIL if k == len(cues) - 1 else GAP if cues[k + 1]['part'] == cue['part'] else PART_GAP
        parts += [audio, np.zeros(round(rate * gap), dtype=np.float32)]
        t += gap
    narration = level(np.concatenate(parts))
    sf.write(out / 'narration.wav', narration, rate, subtype='PCM_16')
    speakers = json.loads((ROOT / 'src/speakers.json').read_text())['speakers']
    name = next((s['name'] for s in speakers if s['id'] == args.speaker), args.speaker)
    data = {'speaker': args.speaker, 'name': name, 'duration': round(len(narration) / rate, 3), 'cues': timeline}
    (out / 'timeline.js').write_text(
        '// Written by demo/tools/narrate.py from script.md: when each line and word is said in narration.wav.\n'
        f'(window.TOUR_TIMELINES ||= {{}})[{json.dumps(args.speaker)}] = {json.dumps(data, indent=1, ensure_ascii=False)};\n',
        encoding='utf-8')
    print(f"{out.relative_to(ROOT)}/narration.wav: {data['duration']:.1f}s, {len(cues)} lines", flush=True)


if __name__ == '__main__':
    main()
