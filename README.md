# Voice Avatar Clone

Give it a short clip of a person and a script. It clones their voice, reads the script, and lip-syncs their face to it.

**Live demo:** https://hrmiitm.github.io/Voice-Avatar-Clone/. Each speaker reads two scripts that start in English and switch to Hindi at about 14 s, made with two lip-sync models you can compare. All voices and videos are AI-generated.

## Use it with an agent

**1. Set up** (once per machine). Give this to Claude Code, Codex or a similar agent in this repo:

```text
Read src/README.md and set up everything it describes on this machine, choosing settings for my GPU.
```

**2. Make videos.** Put clips in `clip/<name>/` and scripts in `scripts-text/`, then ask:

```text
Using src/run.py, make videos of the script scripts-text/<script>.md for every clip in clip/
with both lip-sync models. Check each result, then open index.html so I can review them.
```

## Or run it yourself

```bash
python3 src/run.py --list                                         # scripts and speakers it knows
python3 src/run.py --script environment --speaker anand           # one speaker, both models
python3 src/run.py --script motivation --speaker all --model musetalk
python3 src/run.py --script scripts-text/my-script.md --face clip/priya/priya.mp4 --name Priya
```

Results land in `results/<script>/<model>/<speaker>.mp4`, and `index.html` shows them automatically. Open it, or run `python3 -m http.server`.

| Folder | What's in it |
|---|---|
| `clip/` | Speaker clips: a face video or photo, and a voice recording |
| `scripts-text/` | Scripts, plus `scripts.json` (names, layout, background) |
| `results/` | Finished videos and their audio, and `manifest.js` for the page |
| `src/` | `run.py`, the setup kit and the settings, see [src/README.md](src/README.md) |

Built with [VoiceStudio](https://github.com/debpalash/VoiceStudio) / [OmniVoice](https://github.com/k2-fsa/OmniVoice) (voice), and [MuseTalk 1.5](https://github.com/TMElyralab/MuseTalk) and [LatentSync 1.5](https://github.com/bytedance/LatentSync) (lip sync).

[MIT License](LICENSE)
