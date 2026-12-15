"""Make a speaker's narration with OmniVoice (the model inside VoiceStudio). src/run.py calls this for you.

    <python with omnivoice> src/voicestudio/generate_narration.py --script scripts-text/environment.md \
        --theme environment --out /tmp/narration [speaker ids]

Two kinds of script:
  * Bilingual (has "## English" and "## हिन्दी" sections, like ours): English paragraph 1 then Hindi
    paragraph 2, fitted to english_seconds + hindi_seconds from speakers.json and padded to `seconds` (30 s),
    so Hindi starts at about 14 s. With our seeds this reproduces our published WAVs byte for byte.
  * Anything else: the whole text (markdown headings and > notes dropped) in one take at natural speed.
    Pass --language (for example en, hi) or let OmniVoice detect it.

Each speaker's voice is cloned from their reference recording (voice, voice_start..voice_end, transcript in
src/speakers.json). Output: <out>/<id>.wav, 24 kHz, 24-bit, volume levelled.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess
import tempfile

import numpy as np
import soundfile as sf
import torch
from huggingface_hub import snapshot_download
from omnivoice.models.omnivoice import OmniVoice
from omnivoice.utils.dtype import tts_dtype_name

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SEED = 1234


def ffmpeg(*args):
    subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-y', *map(str, args)], check=True)


def read_script(text):
    """Return ('bilingual', english, hindi) or ('plain', text, None)."""
    if '## English\n\n' in text and '## हिन्दी\n\n' in text:
        english = text.split('## English\n\n', 1)[1].split('\n\n', 1)[0]
        hindi = text.split('## हिन्दी\n\n', 1)[1].strip().split('\n\n', 1)[1].split('\n\n', 1)[0]
        return 'bilingual', english.strip(), hindi.strip()
    lines = [line for line in text.splitlines() if not line.lstrip().startswith(('#', '>'))]
    return 'plain', re.sub(r'\n{2,}', '\n\n', '\n'.join(lines)).strip(), None


def trim_silence(samples, rate):
    window = rate // 100
    levels = np.sqrt(np.mean(samples[:len(samples) // window * window].reshape(-1, window) ** 2, axis=1))
    active = np.flatnonzero(levels > max(.0035, .014 * levels.max()))
    if not len(active):
        raise ValueError('No audible speech was generated')
    return samples[max(0, (active[0] - 7) * window):min(len(samples), (active[-1] + 12) * window)]


def level(audio):
    peak = float(np.max(np.abs(audio)))
    rms = float(np.sqrt(np.mean(np.square(audio))))
    if not .004 < rms < .8:
        raise ValueError(f'Unexpected output level {rms:.3f}')
    return audio * min(.92 / peak, .102 / rms)


def to_array(audio):
    return np.asarray(audio.detach().cpu() if torch.is_tensor(audio) else audio, dtype=np.float32).reshape(-1)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--script', type=Path, required=True)
    parser.add_argument('--theme', required=True, help='script id, used to look up each speaker\'s seed')
    parser.add_argument('--out', type=Path, required=True, help='folder for <id>.wav')
    parser.add_argument('--speakers', type=Path, default=ROOT / 'src' / 'speakers.json')
    parser.add_argument('--device', default='cuda' if torch.cuda.is_available() else 'cpu')
    parser.add_argument('--steps', type=int, default=32, help='OmniVoice refinement steps (32 = best)')
    parser.add_argument('--seed', type=int, help='override the seed (bilingual: Hindi uses seed + 1)')
    parser.add_argument('--language', help='plain scripts only, e.g. en or hi (default: detect)')
    parser.add_argument('ids', nargs='*', help='only these speaker ids (default: all)')
    args = parser.parse_args()

    config = json.loads(args.speakers.read_text(encoding='utf-8'))
    kind, first, second = read_script(args.script.read_text(encoding='utf-8'))
    args.out.mkdir(parents=True, exist_ok=True)
    model = OmniVoice.from_pretrained(
        snapshot_download('k2-fsa/OmniVoice'),
        device_map=args.device, dtype=getattr(torch, tts_dtype_name(args.device)),
        allow_tokenizer_fallback=True,
    )
    rate = model.sampling_rate

    for speaker in config['speakers']:
        name = speaker['id']
        if args.ids and name not in args.ids:
            continue
        seed = args.seed if args.seed is not None else speaker.get('seeds', {}).get(args.theme, DEFAULT_SEED)
        with tempfile.TemporaryDirectory() as work:
            work = Path(work)
            source = ROOT / speaker['voice']
            if source.suffix.lower() != '.wav':   # decode first, as our runs did, so the prompt is identical
                ffmpeg('-i', source, '-vn', '-c:a', 'pcm_s16le', work / 'reference.wav')
                source = work / 'reference.wav'
            prompt_wav = work / 'voice-prompt.wav'
            start, end = speaker['voice_start'], speaker['voice_end']
            ffmpeg('-ss', start, '-i', source, '-t', end - start, '-ac', 1, '-ar', rate, prompt_wav)
            prompt = model.create_voice_clone_prompt(str(prompt_wav), ref_text=speaker['transcript'])

            if kind == 'plain':
                print(f'Generating {name}', flush=True)
                audio = to_array(model.generate(text=first, language=args.language, voice_clone_prompt=prompt,
                                                num_step=args.steps, seed=seed)[0])
                audio = np.pad(trim_silence(audio, rate), (round(rate * .10), round(rate * .30)))
            else:
                parts = []
                slots = [('en', first, config['english_seconds']), ('hi', second, config['hindi_seconds'])]
                for offset, (language, passage, target) in enumerate(slots):
                    print(f'Generating {name} ({language})', flush=True)
                    samples = to_array(model.generate(
                        text=passage, language=language, voice_clone_prompt=prompt,
                        duration=target, num_step=args.steps, seed=seed + offset,
                    )[0])
                    if not np.isfinite(samples).all() or len(samples) < rate * 8:
                        raise ValueError(f'No usable speech for {name} ({language})')
                    samples = trim_silence(samples, rate)
                    raw, timed = work / f'{language}-raw.wav', work / f'{language}-timed.wav'
                    sf.write(raw, samples, rate, subtype='PCM_24')
                    # stretch or squeeze to the exact slot length without changing pitch
                    speed = len(samples) / rate / target
                    if not .75 < speed < 1.30:
                        raise ValueError(f'Speed change {speed:.3f} for {name} ({language}) is too large: '
                                         'shorten the text or change the slot lengths in speakers.json')
                    ffmpeg('-i', raw, '-af', f'atempo={speed:.8f},apad,atrim=duration={target}', '-c:a', 'pcm_s24le', timed)
                    speech, audio_rate = sf.read(timed, dtype='float32')
                    if audio_rate != rate:
                        raise ValueError(f'Unexpected sampling rate for {timed}')
                    parts.append(speech)
                audio = np.concatenate([np.zeros(round(rate * .10)), parts[0], np.zeros(round(rate * .15)), parts[1]])
                audio = np.pad(audio, (0, config['seconds'] * rate - len(audio)))

        output = args.out / f'{name}.wav'
        sf.write(output, level(audio), rate, subtype='PCM_24')
        print(f'{name}: {output} ({len(audio) / rate:.2f}s)', flush=True)


if __name__ == '__main__':
    main()
