# src: setup and the run script

`run.py` turns a script and a speaker clip into finished videos. It drives three tools that you install from their official sources. This folder holds everything **we added** to them, so another machine (or a coding agent on it) can rebuild the same setup, sized to its own hardware.

```
scripts-text/<script>.md  +  clip/<speaker>/ (face video or photo, voice recording)
        │  src/run.py
        ├─ 1. voice      OmniVoice clones the voice and reads the script           (src/voicestudio)
        ├─ 2. lip sync   MuseTalk 1.5 and/or LatentSync 1.5 animate the face       (src/musetalk, src/latentsync)
        ├─ 3. layout     plain, or the face in a circle over a background          (src/layout.py)
        └─ 4. results/<script>/<model>/<speaker>.mp4 + .wav, and results/manifest.js for index.html
```

| Path | What it is |
|---|---|
| `run.py` | The one command. `python3 src/run.py --help` lists every option. |
| `speakers.json` | Per speaker: face clip, which part of the voice recording to clone, its exact transcript, narration seeds, and the circle crop. `run.py` adds new speakers here by itself. |
| `layout.py` | The circle layout used by the motivation script. |
| [`voicestudio/`](voicestudio/README.md) | Narration with [OmniVoice](https://github.com/k2-fsa/OmniVoice), the model inside [VoiceStudio](https://github.com/debpalash/VoiceStudio): `generate_narration.py`, `transcribe.py` |
| [`musetalk/`](musetalk/README.md) | [MuseTalk](https://github.com/TMElyralab/MuseTalk) at commit `c7513c2`, code unchanged, run through our self-installing local service in `service/` |
| [`latentsync/`](latentsync/README.md) | [LatentSync](https://github.com/bytedance/LatentSync) at commit `a229c39` with the **1.5** weights: our low-memory patch and the batch renderer `run_15.py` |

What we ran on: Fedora Linux, RTX 4050 Laptop GPU (6 GB), 16 GB RAM, `uv`, `ffmpeg`. With our seeds the narration reproduces our published WAVs byte for byte. MuseTalk re-renders match the published videos visually (48–75 dB PSNR, invisible differences from GPU rounding). The circle layout is identical frame for frame. One new 6-second video with both models took under 2 minutes end to end.

## Setup prompt for an agent

```text
Read src/README.md and the README in src/voicestudio, src/musetalk and src/latentsync. Set up all three:
1. Check the hardware first (GPU and memory, CUDA driver, RAM, free disk, OS). Tell me which settings
   from each README's "Choosing settings" table you'll use and why.
2. OmniVoice: install VoiceStudio (option A) or the omnivoice package (option B). Note the Python path.
3. MuseTalk: copy src/musetalk/service to ~/services/musetalk, then run setup.sh and test.sh.
4. LatentSync: clone the official repo at the pinned commit into ~/LatentSync, make its environment,
   download the 1.5 weights and apply src/latentsync/patches/*.patch.
5. Test: python3 src/run.py --script environment --speaker anand --model both
   (set OMNIVOICE_PYTHON, MUSETALK_DIR, LATENTSYNC_DIR or LATENTSYNC_PYTHON if you used other paths).
Use uv for Python environments and keep everything local. If a step fails, adapt it to this
hardware rather than skipping it, and tell me what you changed.
```

## Where run.py finds the tools

| Variable | Default | Used for |
|---|---|---|
| `OMNIVOICE_PYTHON` | `~/.config/VoiceStudio/runtime/project/.venv/bin/python` | Narration and transcription |
| `MUSETALK_DIR` / `MUSETALK_URL` | `~/services/musetalk` / `http://127.0.0.1:8766` | Starts the service if needed, and stops it again afterwards |
| `LATENTSYNC_DIR` / `LATENTSYNC_PYTHON` | `~/LatentSync` / its `.venv-cuda` or `.venv` | LatentSync renders |
| `LATENTSYNC_ARGS` | `--frames 16 --steps 12 --cache-interval 3` | LatentSync settings, see its README |

`run.py` itself needs only Python 3 and Pillow (for the circle layout).

## How run.py behaves

- **Scripts:** a script with `## English` and `## हिन्दी` sections, two paragraphs each, becomes a 30 s video: English paragraph 1 (13.65 s), then Hindi paragraph 2 (15.95 s). Any other text is read in one take at natural speed. Use `--language en`, or another code, to set its language. A new script file is copied into `scripts-text/` and added to `scripts.json`. `--layout circle --background <image>` puts the face in a circle over the image.
- **Speakers:** `--face clip/<name>/<file>` adds a new speaker. The voice comes from the same clip, or from `--voice`. The first 15 s are used unless you pass `--voice-start` and `--voice-end`, and the words are transcribed with Whisper unless you pass `--voice-text`. Check the transcript in `speakers.json`: cloning is best when it matches exactly. A clean 5–15 s recording of only that person works best.
- **Reuse:** the narration for a script and speaker is made once and shared by both models. Existing videos are skipped. `--force` redoes them, and `--seed N` gives a new take of the voice.
- **Circle crop:** for a new speaker it's a centred square of the frame. To change it, set `"circle": {"crop": [size, x, y]}` in `speakers.json`, measured on the face video scaled to at most 720 px high.
- **GPU:** steps run one after another. If `run.py` started MuseTalk, it stops it before LatentSync so the two don't share a small GPU.
