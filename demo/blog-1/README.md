# Blog walkthrough: "52 Ways I Specify and Verify Agents"

A local copy of [the post](https://www.s-anand.net/blog/52-ways-i-specify-and-verify-agents/) (CC0) with a
narrated walkthrough of 35–46 seconds, presented by Anand or Trump: a voice cloned with OmniVoice and a face
lip-synced with MuseTalk. Both are AI-generated, and the page and the videos say so.

- **In the browser:** serve the repo (`python3 -m http.server` at the root) and open `demo/blog-1/`. Pick a
  presenter at the bottom right. Space pauses, the arrow keys move between parts, Esc leaves.
- **Videos:** `walkthrough-anand.mp4` and `walkthrough-trump.mp4` (1920 × 1080).

| File | What it is |
|---|---|
| `site-link.txt` | The page this is a copy of |
| `index.html`, `assets/` | The page as published (local styles and images, analytics removed), plus the player at the end |
| `script.md` | What the presenter says (**Say**) and what the page shows meanwhile (**Show**) |
| `scenes.js` | The **Show** lines as code: scrolls, spotlights, marker sweeps, callouts, enlarged charts |
| `tour/<speaker>/` | `narration.wav`, `timeline.js` (when each line and word is said), `takes.json` (seeds), `face.mp4`/`face.jpg` (lip-synced face) |

The player, styles and build steps are shared: see `demo/tools/`.

## Rebuilding (after changing `script.md`)

```bash
PY=~/.config/VoiceStudio/runtime/project/.venv/bin/python        # VoiceStudio's runtime: OmniVoice + faster-whisper
for s in anand:1.25 trump:0.95; do                                 # Trump's cloned voice is naturally much faster
  sp=${s#*:}; s=${s%:*}
  $PY demo/tools/narrate.py demo/blog-1 --speaker $s --speed $sp    # voice, each line checked with Whisper
  python3 demo/tools/lipsync.py demo/blog-1 --speaker $s           # face, MuseTalk
  node demo/tools/record.mjs demo/blog-1 --page index.html --speaker $s   # video (needs PLAYWRIGHT=<playwright package>)
done
```

Run the GPU steps one at a time: the GPU has 6 GB. Only changed lines are voiced again.
