# Voice Avatar Clone

Talking avatar videos made from a short voice sample and a face video or photo. Each speaker reads two 30-second scripts, an environment message and a motivation message. Each video starts in English and switches to Hindi at about 14 seconds.

**Live demo:** https://hrmiitm.github.io/Voice-Avatar-Clone/

## How the videos were made

1. **Voice:** [VoiceStudio](https://github.com/debpalash/VoiceStudio), running its default [OmniVoice](https://github.com/k2-fsa/OmniVoice) engine, clones each speaker's voice from a 7 to 15 second reference clip and reads the script in English and Hindi.
2. **Lip sync:** each video was made twice, with two lip-sync models, from the same speech. The page has a switch to compare them:
   - [MuseTalk 1.5](https://github.com/TMElyralab/MuseTalk)
   - [LatentSync 1.5](https://github.com/bytedance/LatentSync)

All voices and videos on the demo page are AI-generated.

## Files

| Path | What it holds |
|---|---|
| `index.html` | The demo page |
| `environment-videos/`, `motivation-videos/` | MuseTalk 1.5 videos (`<speaker>-<script>.mp4`) and their audio |
| `environment-videos-2/`, `motivation-videos-2/` | LatentSync 1.5 videos, same layout |
| `clip/` | The original reference clips used for cloning |
| `environment-script.md`, `motivation-script.md` | The scripts in English and Hindi |
| `src/` | Setup kit: our extra scripts and settings for VoiceStudio/OmniVoice, MuseTalk and LatentSync |

## Run it locally

Open `index.html` in a browser, or serve the folder:

```sh
python3 -m http.server 8000
```

To add a speaker, put their videos in the script folders and add a line to the `PEOPLE` list in `index.html`. To add another lip-sync model, put its videos in folders ending in a new suffix such as `-3` and add a line to the `VERSIONS` list.

## Reproduce it on your machine

**1. Set up the tools.** Point your coding agent (Claude Code, Codex or similar) at the setup kit. It installs OmniVoice, MuseTalk and LatentSync from their official sources, picks settings for your GPU, and adds our scripts:

```text
Read src/README.md and follow its "Hand this to your agent" section to set up this machine.
```

**2. Make videos.** Once the tools work, give your agent the clips and a script:

```text
Using the setup in src/, make the <environment|motivation> videos for <all speakers | anand, jk>
with both MuseTalk (src/make_videos.sh) and LatentSync (src/latentsync/README.md, step 5).
Check every video is 30 s with Hindi starting at about 14 s, then open index.html so I can review them.
```

New speaker or new script: see "Adding a speaker or a script" in [src/README.md](src/README.md). In short, add their clips to `clip/`, an entry to `src/speakers.json` and a line to `index.html`.

## License

[MIT](LICENSE)
