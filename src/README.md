# Setup kit: reproduce the voice-avatar pipeline

This folder holds everything **we added** on top of three official projects, so someone else (or their coding agent) can rebuild the same setup on their own machine. It does not contain the projects or their model weights. Those come from the official sources, sized to your hardware.

```
script (environment-script.md / motivation-script.md) + clip/<speaker>/ reference audio and face
        │
        ▼  voicestudio/   OmniVoice clones each voice and reads English (≈14 s) then Hindi (≈16 s)
<id>-<theme>.wav  (30 s)
        │
        ├─▶ musetalk/     MuseTalk 1.5 lip-syncs it onto the face     ─▶ <theme>-videos/
        └─▶ latentsync/   LatentSync 1.5 does the same, second model ─▶ <theme>-videos-2/
                          (motivation videos: face in a raised circle over clip/motivation-image.png)
```

| Folder | Official project | Our extra files |
|---|---|---|
| [`voicestudio/`](voicestudio/README.md) | [VoiceStudio](https://github.com/debpalash/VoiceStudio) → [OmniVoice](https://github.com/k2-fsa/OmniVoice) | `generate_narration.py` |
| [`musetalk/`](musetalk/README.md) | [MuseTalk](https://github.com/TMElyralab/MuseTalk) at `c7513c2`, unchanged | `service/` (self-installing local service), `musetalk_jobs.py` |
| [`latentsync/`](latentsync/README.md) | [LatentSync](https://github.com/bytedance/LatentSync) at `a229c39`, **1.5** weights | `patches/` (low-memory patch), `local/` (batch runner, prepare and publish) |
| `common/` | – | `motivation_layout.py` (circle layout), `publish.py` (copy into the page's folders) |
| `speakers.json` | – | Per speaker: face clip, reference audio part, its transcript, seeds |
| `make_videos.sh` | – | Script to OmniVoice to MuseTalk to the published folder, in one command |

What we ran on: Fedora Linux, RTX 4050 Laptop GPU (6 GB), 16 GB RAM, `uv`, `ffmpeg`. With our seeds, the narration step reproduced our WAVs byte for byte. MuseTalk re-renders matched the published videos visually (48–75 dB PSNR). The tiny differences come from GPU rounding.

## Hand this to your agent

Copy this prompt into Claude Code, Codex or a similar agent, opened in this repository:

```text
Read src/README.md and the README in each of src/voicestudio, src/musetalk and src/latentsync.
Set up all three on this machine:
1. Check the hardware first (GPU model and memory, CUDA driver, RAM, free disk, OS) and tell me
   which settings from each README's "Choosing settings" table you will use, and why.
2. OmniVoice: install it (option A: VoiceStudio app, or option B: the omnivoice package) and run
   src/voicestudio/generate_narration.py for one speaker as a test.
3. MuseTalk: copy src/musetalk/service to ~/services/musetalk, run setup.sh, start.sh and test.sh.
4. LatentSync: clone the official repo at the pinned commit, download the 1.5 weights, apply
   src/latentsync/patches/*.patch, copy src/latentsync/local into it, and render the 1.92 s smoke job.
Use uv for Python environments, keep everything local, and stop the MuseTalk service when done.
If something fails, adapt to this hardware (see the tables) rather than skipping steps, and
report what you changed.
```

Once that's done, go back to the [main README](../README.md) to make videos.

## Making videos by hand

```bash
~/services/musetalk/start.sh                   # the copy of src/musetalk/service you set up
src/make_videos.sh environment                 # all speakers -> environment-videos/
src/make_videos.sh motivation anand carlton    # some speakers -> motivation-videos/
```
`make_videos.sh` uses VoiceStudio's Python by default. Set `OMNIVOICE_PYTHON` to use another. For LatentSync videos, follow [`latentsync/README.md`](latentsync/README.md) step 5, which reads the narration WAVs that step 1 published.

## Adding a speaker or a script

- **Speaker:** put their face clip (video or photo) and a clean 5–15 s voice recording in `clip/<id>/`. Add an entry to `speakers.json` with the exact words of the voice part, a crop entry to the `crops` table in `common/motivation_layout.py` (and in `latentsync/local/`), a size entry to `SPEAKERS` in `latentsync/local/voice_avatar.py`, and a line to `PEOPLE` in `index.html`.
- **Script:** write `<theme>-script.md` like the existing two: two paragraphs under `## English` and the same two in Hindi under `## हिन्दी`. The video speaks English paragraph 1, then Hindi paragraph 2. Each must fit its slot (about 13.65 s and 15.95 s). Add the theme to `SCRIPTS` in `index.html` and a seed for it to each speaker in `speakers.json`.
