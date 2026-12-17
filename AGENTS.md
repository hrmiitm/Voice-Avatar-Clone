# AGENTS.md

Context for coding agents (Claude Code, Codex and others) working in this repo.

## What this project does

Turns a short clip of a person plus a script into a talking-avatar video: their **cloned voice** reads the script and their **face is lip-synced** to it. Our two demo scripts are 30 s, English then Hindi from about 14 s. Every video is made with two lip-sync models so they can be compared on the page (`index.html`, published with GitHub Pages from `main`).

## Architecture

```
scripts-text/<script>.md + clip/<speaker>/  ──  python3 src/run.py  ──▶  results/<script>/<model>/<speaker>.mp4 + .wav
   1. voice     OmniVoice (the model inside VoiceStudio) clones the voice and reads the script   src/voicestudio/
   2. lip sync  MuseTalk 1.5 (local service) and/or LatentSync 1.5                              src/musetalk/, src/latentsync/
   3. layout    plain, or the face in a circle over a background image                          src/layout.py
   4. publish   results/ and results/manifest.js, which index.html reads (no page edits needed)
```

| Path | What it is |
|---|---|
| `README.md` | Short user guide |
| `index.html` | Demo page. Reads `results/manifest.js` |
| `clip/<speaker>/` | Inputs: face video or photo, and a voice recording |
| `scripts-text/` | Scripts (`.md`), `scripts.json` (name, layout, background, `hindi_at`), backgrounds |
| `results/` | Outputs only. Written by `src/run.py`. Don't hand-edit `manifest.js`: run `python3 src/run.py --manifest` |
| `src/run.py` | The one entry point. `--help` lists every option |
| `src/speakers.json` | Speakers: face, voice part (`voice_start`..`voice_end`), exact transcript, seeds per script, circle crop |
| `demo/` | Narrated page walkthroughs (Demo script on the page): `demo/tools/` and the skill `demo/SKILL.md` |
| `src/voicestudio/`, `src/musetalk/`, `src/latentsync/` | Our additions to each official tool, with setup steps and per-GPU settings in each README |

The official tools are installed **outside** the repo (defaults: VoiceStudio's runtime, `~/services/musetalk`, `~/LatentSync`). `run.py` finds them through `OMNIVOICE_PYTHON`, `MUSETALK_DIR`, `LATENTSYNC_DIR` and `LATENTSYNC_PYTHON` (see `src/README.md`).

## What we used, and why

| Step | Ours | Why |
|---|---|---|
| Voice | OmniVoice 0.6.1, 32 steps, fixed seeds | Clones from 5–15 s and handles English and Hindi. The seeds make results reproducible byte for byte |
| Lip sync 1 | MuseTalk 1.5 at commit `c7513c2`, code unchanged | Fast: about 1 min per 30 s video on 6 GB |
| Lip sync 2 | LatentSync **1.5** at commit `a229c39`, plus our low-memory patch | Diffusion-based. The patch makes it fit in 6 GB (about 3.4 GB peak) |

Everything here was **tuned for a 6 GB laptop GPU** (RTX 4050). On bigger hardware these are not necessarily the best choices.

## When setting this up on a new machine

1. **Check the hardware first, then ask.** Read the GPU model and memory (`nvidia-smi`), CUDA driver, RAM, free disk and OS. Tell the user what you found, then ask before installing:
   - Reproduce our setup exactly, or aim for the best quality this hardware allows?
   - Which lip-sync models, and is there a disk or download limit? (Ours: about 4.7 GB MuseTalk weights, 5.2 GB LatentSync, 3.1 GB OmniVoice, plus Python environments.)
2. **Pick settings from the hardware**, using the "Choosing settings" table in each tool's README (batch size, frames, steps, CPU fallback). Don't copy our low-memory settings onto a large GPU without saying so.
3. **If the hardware allows, explore better models** rather than stopping at ours:
   - **Voice:** VoiceStudio's Model Manager offers many other TTS and voice-cloning engines besides OmniVoice. Check which current ones fit the GPU, and compare a few on one speaker's reference clip, in English and Hindi, before switching.
   - **Lip sync:** with enough GPU memory, LatentSync 1.6 (higher resolution) or newer lip-sync models may beat MuseTalk 1.5 and LatentSync 1.5. Check what's current, and test on one clip first.
   - Report what you compared and why you chose it. Keep our setup working alongside, so results stay comparable.
4. **Install from the official sources** and add our files as each README describes. Use `uv` for Python environments. Pin versions.
5. **Test** with `python3 src/run.py --script environment --speaker anand --model both --force` (or a new speaker), then open `index.html`.

## Adding a new model

Add a render function in `src/run.py` (like `musetalk()` or `latentsync()`: write `<out>/<speaker>.mp4` with the narration as its audio) and an entry in `MODELS` (id and display name). Results go to `results/<script>/<new-id>/`, and the page shows a new option in its model switch automatically. For a new voice engine, keep the output contract of `generate_narration.py`: one WAV per speaker, and for bilingual scripts English then Hindi at the same slot lengths.

## Conventions

- Inputs in `clip/` and `scripts-text/`, outputs only in `results/`. Never put model weights, Python environments or caches in the repo (`.gitignore` covers the usual paths). GitHub rejects files over 100 MB.
- `run.py` adds new speakers and scripts to `src/speakers.json` and `scripts-text/scripts.json` by itself. Check the Whisper transcript it writes: cloning is best when it matches the audio exactly.
- Keep the seeds that produced published results. Use `--seed` with `--force` for a new take.
- One GPU job at a time: `run.py` stops a MuseTalk service it started before running LatentSync.
- Voices of real people: only clone voices you have permission to use, and label the results as AI-generated.
