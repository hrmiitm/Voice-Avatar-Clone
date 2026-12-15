"""Make the 30-second English + Hindi narration for each speaker with OmniVoice (the model inside VoiceStudio).

Run it with a Python that has the `omnivoice` package, for example VoiceStudio's own runtime:
    ~/.config/VoiceStudio/runtime/project/.venv/bin/python src/voicestudio/generate_narration.py \
        --theme environment --out /tmp/narration

For each speaker in src/speakers.json it:
  1. trims the reference recording to voice_start..voice_end and clones the voice from it and its transcript;
  2. reads the first English paragraph and the second Hindi paragraph of <theme>-script.md;
  3. fits English to english_seconds and Hindi to hindi_seconds (default 13.65 s and 15.95 s), so Hindi
     always starts at about 14 s, then pads to 30 s and levels the volume;
  4. writes <out>/<id>-<theme>.wav (24 kHz, 24-bit).

With the seeds in speakers.json and the same OmniVoice weights this reproduces our published WAVs.
"""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
import soundfile as sf
import torch
from huggingface_hub import snapshot_download
from omnivoice.models.omnivoice import OmniVoice
from omnivoice.utils.dtype import tts_dtype_name

ROOT = Path(__file__).resolve().parents[2]


def ffmpeg(*args):
    subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-y', *map(str, args)], check=True)


def paragraphs(script):
    english = script.split('## English\n\n', 1)[1].split('\n\n', 1)[0]
    hindi = script.split('## हिन्दी\n\n', 1)[1].strip().split('\n\n', 1)[1]
    return english.strip(), hindi.strip().split('\n\n', 1)[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--theme', required=True, help='environment or motivation (reads <theme>-script.md)')
    parser.add_argument('--out', type=Path, required=True, help='folder for <id>-<theme>.wav')
    parser.add_argument('--script', type=Path, help='script file (default: <root>/<theme>-script.md)')
    parser.add_argument('--speakers', type=Path, default=ROOT / 'src' / 'speakers.json')
    parser.add_argument('--device', default='cuda' if torch.cuda.is_available() else 'cpu')
    parser.add_argument('--steps', type=int, default=32, help='OmniVoice refinement steps (32 = best)')
    parser.add_argument('--seed', type=int, help='override every speaker seed (English uses it, Hindi seed + 1)')
    parser.add_argument('ids', nargs='*', help='only these speaker ids (default: all)')
    args = parser.parse_args()

    config = json.loads(args.speakers.read_text(encoding='utf-8'))
    english, hindi = paragraphs((args.script or ROOT / f'{args.theme}-script.md').read_text(encoding='utf-8'))
    total, targets = config['seconds'], [('en', english, config['english_seconds']), ('hi', hindi, config['hindi_seconds'])]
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
        seed = args.seed if args.seed is not None else speaker['seeds'][args.theme]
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

            parts = []
            for offset, (language, passage, target) in enumerate(targets):
                print(f'Generating {name} ({language})', flush=True)
                audio = model.generate(
                    text=passage, language=language, voice_clone_prompt=prompt,
                    duration=target, num_step=args.steps, seed=seed + offset,
                )[0]
                samples = np.asarray(audio.detach().cpu() if torch.is_tensor(audio) else audio, dtype=np.float32).reshape(-1)
                if not np.isfinite(samples).all() or len(samples) < rate * 8:
                    raise ValueError(f'No usable speech for {name} ({language})')
                # trim leading and trailing silence, keeping a short margin
                window = rate // 100
                levels = np.sqrt(np.mean(samples[:len(samples) // window * window].reshape(-1, window) ** 2, axis=1))
                active = np.flatnonzero(levels > max(.0035, .014 * levels.max()))
                if not len(active):
                    raise ValueError(f'No audible speech for {name} ({language})')
                samples = samples[max(0, (active[0] - 7) * window):min(len(samples), (active[-1] + 12) * window)]
                raw, timed = work / f'{language}-raw.wav', work / f'{language}-timed.wav'
                sf.write(raw, samples, rate, subtype='PCM_24')
                # stretch or squeeze to the exact slot length without changing pitch
                speed = len(samples) / rate / target
                if not .75 < speed < 1.30:
                    raise ValueError(f'Unexpected speaking speed adjustment {speed:.3f} for {name} ({language}); '
                                     'shorten the text or change the slot lengths in speakers.json')
                ffmpeg('-i', raw, '-af', f'atempo={speed:.8f},apad,atrim=duration={target}', '-c:a', 'pcm_s24le', timed)
                speech, audio_rate = sf.read(timed, dtype='float32')
                if audio_rate != rate:
                    raise ValueError(f'Unexpected sampling rate for {timed}')
                parts.append(speech)
                print(f'{name} {language}: {len(speech) / rate:.2f}s', flush=True)

        audio = np.concatenate([np.zeros(round(rate * .10)), parts[0], np.zeros(round(rate * .15)), parts[1]])
        audio = np.pad(audio, (0, total * rate - len(audio)))
        peak = float(np.max(np.abs(audio)))
        rms = float(np.sqrt(np.mean(np.square(audio))))
        if not .004 < rms < .8:
            raise ValueError(f'Unexpected output level {rms:.3f} for {name}')
        audio *= min(.92 / peak, .102 / rms)
        output = args.out / f'{name}-{args.theme}.wav'
        sf.write(output, audio, rate, subtype='PCM_24')
        print(f'{name}: {output}', flush=True)


if __name__ == '__main__':
    main()
