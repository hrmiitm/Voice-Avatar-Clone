---
name: page-walkthrough
description: Make a narrated, lip-synced walkthrough video of a blog post or any HTML page with this repo, presented by a cloned speaker (OmniVoice voice, MuseTalk face), with a spotlight, marker highlights, callouts and captions over the live page. Use when asked to explain, present, demo or walk through a web page, article or HTML file as a video or an in-page tour.
---

# Page walkthrough

Turns a page (a URL or an HTML file) and a short request into:

- `demo/<name>/<page>.html` with a **Watch** button: a narrated tour that scrolls, spotlights and marks the page
  while a presenter (AI voice and lip sync, labelled so) explains it;
- `demo/<name>/walkthrough-<speaker>.mp4`, the same tour recorded at 1920 × 1080.

Everything is driven by `demo/tools/`: `narrate.py` (voice), `lipsync.py` (face), `player.js`/`player.css` (the
tour), `record.mjs` (video). Read the header comment of each before using it. Working examples:
`demo/blog-1/` (a blog post) and `demo/innovation-work/` (a page of screenshots).

## Before you start

- Tools, set up as in `src/README.md` and the READMEs in `src/voicestudio`, `src/musetalk`:
  [VoiceStudio](https://github.com/debpalash/VoiceStudio)'s runtime with [OmniVoice](https://github.com/k2-fsa/OmniVoice)
  and faster-whisper (`~/.config/VoiceStudio/runtime/project/.venv/bin/python`), the
  [MuseTalk](https://github.com/TMElyralab/MuseTalk) service (`~/services/musetalk`), ffmpeg, Google Chrome and the
  Playwright npm package (`PLAYWRIGHT=<its folder>`, or `npm i -g playwright`).
- GPU: about 3 GB for the voice and 4 GB for the face. Run GPU steps **one at a time**; check `nvidia-smi` first and
  ask the user before stopping anything that holds GPU memory.
- Presenters are speakers in `src/speakers.json`. A new one: `python3 src/run.py --face clip/<id>/<video> --name <Name>`
  adds them (check the Whisper transcript it writes). **Only clone people who agreed to it.**
- Each presenter needs a hand-free stretch of their face video in `demo/tools/presenters.json`. Make a contact sheet
  (`ffmpeg -i <video> -vf "fps=2,scale=216:-1,tile=10x2" -frames:v 1 sheet.jpg`), look at it, and pick 4–6 s where the
  face is clear and the hands stay out of frame.

## Steps

1. **Folder and page.** Create `demo/<name>/`. For a URL: download the HTML, save its styles, scripts and images under
   `assets/` and point the page at them, make other relative links absolute to the live site, and remove analytics
   scripts. Save the URL in `site-link.txt`. For an HTML file: copy it in. Check that it renders offline in Chrome.
2. **Understand the page.** Read it all, and look at every image you may talk about. Decide the 5–8 points a viewer
   must take away, and what on the page proves each one.
3. **Write `script.md`** in this format (see the examples):
   ```
   ## 1. Part title          <- shown as a chapter card
   ### intro-1               <- cue id: <part>-<n>
   Say: What the presenter says.
   Show: What the page shows meanwhile, tied to words in the line.
   ```
   About 45–75 seconds: at `--speed 1.25` a cloned voice says roughly 2.5 words a second. Plain, concrete words; each
   line names something visible on screen and why it matters. The presenter does not introduce himself or say his
   name. Write numbers as words. OmniVoice expression tags are spoken, not read, and are optional: `[laughter]`,
   `[sigh]`, `[surprise-oh]`, `[surprise-ah]`, `[question-en]`, `[confirmation-en]`, `[dissatisfaction-hnn]`.
4. **Voice**, per presenter (only changed lines are made again; each take is checked with Whisper):
   ```bash
   ~/.config/VoiceStudio/runtime/project/.venv/bin/python demo/tools/narrate.py demo/<name> --speaker <id> --speed 1.25
   ```
   Every line should end `match 1.00`. If not, listen, then reword or `--redo <cue>` for a new seed.
5. **Scenes.** Write `demo/<name>/scenes.js` with `window.TOUR_CONFIG` and `window.TOUR_SCENES` (API at the top of
   `demo/tools/player.js`). Time every highlight to the spoken word with `c.w('word')`. Use `c.mark` on the exact
   phrase in the page, `c.callout` for one number or takeaway, `c.zoom` + `c.inZoom([x0, y0, x1, y1])` when a
   screenshot is too small to read (boxes are fractions of the image: look at the image to place them).
   Add to the page: `<link rel="stylesheet" href="../tools/player.css">` in `<head>`, and before `</body>` one
   `<script src="tour/<speaker>/timeline.js">` per presenter, then `scenes.js`, then `../tools/player.js`.
6. **Check the frames** before recording: open `<page>?record&speaker=<id>` with Playwright, call
   `await tourRecorder.ready`, then `tourRecorder.render(t)` at a few times and screenshot. Fix any console warning
   (`phrase not found`, `not heard`). Look at every part.
7. **Face**, per presenter: `python3 demo/tools/lipsync.py demo/<name> --speaker <id>`.
8. **Video**, per presenter: `node demo/tools/record.mjs demo/<name> --page <page>.html --speaker <id>`. Look at a
   few frames of the mp4 (face in the circle, captions, highlights) and check its length.
9. **On the project page** (optional): add `{ "id", "name", "folder": "demo/<name>", "page" }` to the `walkthroughs`
   of the `demo` script in `scripts-text/scripts.json`, then `python3 src/run.py --manifest`.

Report the length of each video, any line that did not match, and the paths. Don't commit unless asked.
