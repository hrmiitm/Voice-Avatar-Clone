# VoiceStudio / OmniVoice: the cloned voices

Each speaker's narration (`results/<script>/<model>/<speaker>.wav`) is their own voice reading the script. Our two scripts are 30 s: English for about 14 s, then Hindi for about 16 s.

- VoiceStudio (desktop app, official): https://github.com/debpalash/VoiceStudio. Its default engine is OmniVoice.
- OmniVoice (the model, official): https://github.com/k2-fsa/OmniVoice. Weights: https://huggingface.co/k2-fsa/OmniVoice (about 3.1 GB). We used `omnivoice` 0.6.1.
- Our GPU: RTX 4050 Laptop with 6 GB. Each 30-second narration takes about a minute or less.

We did **not** click through the VoiceStudio app for the published audio. We called OmniVoice directly from Python, using the Python environment VoiceStudio installs, so every run is repeatable. The app is still handy for trying voices by hand.

## What's here

| File | What it is |
|---|---|
| `generate_narration.py` | Makes the narration for speakers in `src/speakers.json` from a script in `scripts-text/`. Bilingual scripts give 30 s, English then Hindi. Any other text is read in one take. With our seeds it reproduces our published WAVs byte for byte. `src/run.py` calls it. |
| `transcribe.py` | Writes down what is said in a new speaker's recording (faster-whisper), for their voice transcript. `src/run.py` calls it. |
| `../speakers.json` | Per speaker: the reference recording, which part of it to clone from (`voice_start`, `voice_end`), the exact transcript of that part, the face clip, and the seeds. Also the slot lengths: English 13.65 s, Hindi 15.95 s. |

How it works, per speaker:
1. Trim the reference recording to the given part, convert it to mono 24 kHz, and make a voice-clone prompt from it plus its transcript.
2. Read the first paragraph under `## English` and the second paragraph under `## हिन्दी` in the script. Each script has the same two paragraphs in both languages, and the video speaks English paragraph 1, then Hindi paragraph 2.
3. Generate each language with 32 refinement steps and the speaker's seed (Hindi uses seed + 1). Trim the silence, then stretch or squeeze to the slot length without changing pitch.
4. Join them with short gaps, pad to 30 s and level the volume. Hindi starts at about 14.0 s, which is where the page puts its marker.

OmniVoice also understands sound tags in the text, such as `[laughter]`, `[sigh]` and `[surprise-oh]`. The motivation script uses two of them.

## Setup steps for an agent

Pick one:

- **A. Install VoiceStudio** (simplest if you also want the app): install it from its README, let its first-run setup download the runtime and OmniVoice, then run the script with its Python. On Linux: `~/.config/VoiceStudio/runtime/project/.venv/bin/python`.
- **B. OmniVoice only:** a Python 3.10+ environment with a CUDA build of PyTorch for your GPU, then `pip install omnivoice` (pin `omnivoice==0.6.1` to match us) and `soundfile`. The weights download from Hugging Face on first run. Also needs ffmpeg.

Then point `src/run.py` at that Python with `OMNIVOICE_PYTHON=<path>` (the VoiceStudio path is the default). To make narration on its own:
```bash
<that python> src/voicestudio/generate_narration.py --script scripts-text/environment.md --theme environment --out /tmp/narration anand
```
`transcribe.py` needs `faster-whisper` in the same Python. VoiceStudio's Python has it, otherwise `pip install faster-whisper`.

## Choosing settings for your hardware

| Hardware | What to do |
|---|---|
| NVIDIA with 6 GB or more | Defaults (`--steps 32`, FP16 on CUDA). VoiceStudio lists 6 GB as OmniVoice's recommended minimum. |
| Smaller GPU, or out of memory | `--device cpu` works but is slow (minutes per narration). In the app, the OmniVoice GGUF engine (Q8_0) uses less memory. Note that `generate_narration.py` uses the PyTorch model. |
| Apple Silicon | Try `--device mps`. We haven't tested it. |

To get a new take, pass `--seed <number>` to `src/run.py` together with `--force`.
