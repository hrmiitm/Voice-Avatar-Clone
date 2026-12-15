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

## Run it locally

Open `index.html` in a browser, or serve the folder:

```sh
python3 -m http.server 8000
```

To add a speaker, put their videos in the script folders and add a line to the `PEOPLE` list in `index.html`. To add another lip-sync model, put its videos in folders ending in a new suffix such as `-3` and add a line to the `VERSIONS` list.

## License

[MIT](LICENSE)
