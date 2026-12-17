# Demo: page walkthroughs

Narrated walkthroughs of web pages, presented by a cloned speaker: the voice from
[OmniVoice](https://github.com/k2-fsa/OmniVoice) (inside [VoiceStudio](https://github.com/debpalash/VoiceStudio)),
the face lip-synced with [MuseTalk](https://github.com/TMElyralab/MuseTalk). While the presenter talks, the page
scrolls, a spotlight follows what is being said, phrases get a marker sweep, small screenshots are enlarged, and
captions light up word by word. Each walkthrough is also recorded as a video. The presenters are AI-generated and
labelled so.

| Folder | Page | Presenters |
|---|---|---|
| [`blog-1/`](blog-1/) | A blog post: *52 Ways I Specify and Verify Agents* | Anand, Trump |
| [`innovation-work/`](innovation-work/) | `themes.html`: six themes from the team's demos | Anand, Trump |

Open a page (serve the repo root with any static server) and pick a presenter at the bottom right, or watch
`walkthrough-<speaker>.mp4` in its folder. The project page shows the videos under the **Demo** script.

## Make one for another page

[`SKILL.md`](SKILL.md) is a skill an agent can follow end to end: copy the page, write the script, voice it, lip-sync
it, time the highlights and record the video. With Claude Code, install it once:

```bash
mkdir -p .claude/skills/page-walkthrough && cp demo/SKILL.md .claude/skills/page-walkthrough/SKILL.md
```

Then ask, for example:

> Make a one-minute walkthrough of https://example.com/blog/our-launch/ presented by Anand and Trump, in `demo/launch/`, and add it to the Demo script on the project page.

## How it is built

`tools/` holds the shared parts:

| File | Does |
|---|---|
| `narrate.py` | `script.md` → `tour/<speaker>/narration.wav` and `timeline.js`, in the speaker's cloned voice, every line checked with Whisper |
| `lipsync.py` | the voice-over → `tour/<speaker>/face.mp4`, using the hand-free part of their footage (`presenters.json`) |
| `player.js`, `player.css` | the tour on the page, run by the page's `scenes.js` |
| `record.mjs` | the tour → `walkthrough-<speaker>.mp4`, frame by frame |

```bash
PY=~/.config/VoiceStudio/runtime/project/.venv/bin/python
$PY demo/tools/narrate.py demo/innovation-work --speaker anand --speed 1.25
python3 demo/tools/lipsync.py demo/innovation-work --speaker anand
PLAYWRIGHT=<path to the playwright package> node demo/tools/record.mjs demo/innovation-work --page themes.html --speaker anand
```
