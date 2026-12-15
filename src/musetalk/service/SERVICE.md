# MuseTalk lip-sync service

A local lip-sync service for Linux. Give it a short video (or a photo) of a person once; after that it makes that
person say any audio you send, with the mouth redrawn to match the speech and everything else (head, hands, body,
background) taken from the real footage. FastAPI listens on `127.0.0.1:8766`; nothing leaves the machine.

It wraps [MuseTalk 1.5](https://github.com/TMElyralab/MuseTalk) (MIT code; see its licence for the weights). The model
redraws a 256 × 256 face crop per frame from Whisper audio features and blends it back into the original frame.

## Start, stop and test

```bash
~/services/musetalk/start.sh          # background systemd user unit; waits until the models are loaded
curl --noproxy '*' http://127.0.0.1:8766/health
~/services/musetalk/test.sh           # end-to-end test with MuseTalk's sample video and audio -> run/test/
~/services/musetalk/stop.sh
```

`start.sh --foreground` runs it in the terminal instead (Ctrl+C stops it). Logs:
`journalctl --user -u musetalk.service -n 100 --no-pager`. The service does not start at boot.

Interactive API docs: <http://127.0.0.1:8766/docs> (the schema is at `/openapi.json`).

## How it works

1. **Prepare an avatar once** (`POST /avatars`). The video is read at 25 fps, scaled to at most 720 px high and cut
   to at most 60 s. For each frame the face is found (S3FD detector + DWPose landmarks), the face crop is encoded with
   the Stable Diffusion VAE, and a blending mask is made with face parsing (BiSeNet). Frames with no face are dropped.
   This is the slow step: roughly the length of the footage or a little more on this laptop.
2. **Speak** (`POST /avatars/{id}/speak`). The audio goes through Whisper-tiny; for each 1/25 s the UNet redraws the
   mouth region of the matching footage frame, which is blended back and streamed to ffmpeg with the audio. The
   footage plays forward, then backward, then forward again for as long as the audio lasts (`start_frame` picks
   where it starts), so a 30–60 s clip with natural movement covers speech of any length.
3. Jobs run one at a time on the GPU. Every heavy request returns a job; add `?wait=true` to block until it is done.

Good footage: the face clearly visible and lit, mouth never covered, no big head turns, a steady camera. Talk or
move naturally in it; what was said does not matter, the mouth is replaced. Gestures in the footage stay as they
are, so record the movements you want (pointing, waving) as separate avatars and pick one per line.

## API

All endpoints accept JSON or `multipart/form-data`. In JSON, a local file is named with a `*_path` field
(`video_path`, `audio_path`); in multipart, upload it as `video` / `audio`. Paths are read by the service, which runs
as you, on this machine only.

| Endpoint | What it does |
| --- | --- |
| `GET /health` | `ready`, model, device, GPU memory, queue length, avatar count, TTS URL |
| `POST /avatars` | Prepare an avatar. Fields: `avatar_id` (`a-z 0-9 - _`), `video` or `video_path` (a photo also works), optional `max_seconds`, `bbox_shift` |
| `GET /avatars` · `GET /avatars/{id}` | Prepared avatars: frames, seconds, size, settings |
| `GET /avatars/{id}/preview.jpg` | The avatar's first frame |
| `DELETE /avatars/{id}` | Remove an avatar |
| `POST /avatars/{id}/speak` | Lip-sync speech onto an avatar (options below). `download=true` returns the video itself |
| `POST /v1/lipsync` | One call: `video` + `audio` → the finished video file. Avatars made this way are cached by the video's content (`auto-…`) |
| `GET /jobs` · `GET /jobs/{id}` | Job status: `queued`, `running`, `done` or `error`, with `progress` (0–1) and `message` |
| `GET /jobs/{id}/result` | The rendered video of a finished job |

Speech options (for `speak` and `lipsync`):

| Field | Values |
| --- | --- |
| `audio` / `audio_path` | wav, mp3, m4a, aac, ogg, opus, flac, webm or mp4 |
| `text` (+ `voice`, `language`, `seed`, `speed`) | Instead of audio: the text is spoken by the TTS service at `MUSETALK_TTS_URL` (the local Maya TTS service by default; start it with `~/services/maya-tts/start.sh`) |
| `crop` | `full` (default, the whole frame), `bust` (head and shoulders, 3:4, a "passport" view), `face` (tight square) or `[x, y, w, h]` in avatar pixels. One crop for the whole clip, so the frame never jumps |
| `height` | Scale the output to this many pixels high |
| `format` | `mp4` (H.264 + AAC, default) or `webm` (VP9 + Opus) |
| `start_frame` | Frame of the avatar's footage to start from (vary it to avoid every clip starting the same way) |
| `fps` | Output frame rate, default 25 |

Errors: `400` bad input, `404` unknown avatar or job, `409` result not ready, `429` queue full (see `Retry-After`),
`502` the TTS service failed, `503` the models are still loading.

## Examples

cURL:

```bash
# once: make an avatar from a video of yourself
curl --noproxy '*' -s "http://127.0.0.1:8766/avatars?wait=true" -H 'Content-Type: application/json' \
  -d '{"avatar_id": "me", "video_path": "/path/to/me-talking.mp4"}'

# any time: make it say something, head-and-shoulders, 480 px high, straight to a file
curl --noproxy '*' -s "http://127.0.0.1:8766/avatars/me/speak?download=true" -H 'Content-Type: application/json' \
  -d '{"audio_path": "/path/to/line.wav", "crop": "bust", "height": 480}' -o line.mp4

# one call with uploads, no avatar management
curl --noproxy '*' -s http://127.0.0.1:8766/v1/lipsync -F video=@me.mp4 -F audio=@line.wav -F crop=bust -o out.mp4

# text instead of audio (needs the Maya TTS service running)
curl --noproxy '*' -s "http://127.0.0.1:8766/avatars/me/speak?download=true" -H 'Content-Type: application/json' \
  -d '{"text": "Hello from Shelf Watch.", "voice": "Ahana", "language": "en"}' -o hello.mp4
```

Python:

```python
import httpx

c = httpx.Client(base_url="http://127.0.0.1:8766", timeout=1800, trust_env=False)
c.post("/avatars", params={"wait": True}, json={"avatar_id": "me", "video_path": "/path/to/me.mp4"})
job = c.post("/avatars/me/speak", params={"wait": True},
             json={"audio_path": "/tmp/line.wav", "crop": "bust", "height": 480}).json()
open("line.mp4", "wb").write(c.get(job["result_url"]).content)
```

Node.js:

```js
const base = 'http://127.0.0.1:8766';
const job = await (await fetch(`${base}/avatars/me/speak?wait=true`, {
  method: 'POST', headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ audio_path: '/tmp/line.wav', crop: 'bust', height: 480 }),
})).json();
const video = Buffer.from(await (await fetch(base + job.result_url)).arrayBuffer());
```

Long jobs without `wait`: `POST` returns `202` with a job `id`; poll `GET /jobs/{id}` until `status` is `done`, then
fetch `result_url`.

## Sharper avatars from small or soft footage

MuseTalk redraws the mouth at 256 × 256, so the face in the avatar video should be at least that big and sharp.
`scripts/enhance_video.py` cuts a time range, crops a region (one tile of a video-call recording, say), upscales it
and restores the face with GFPGAN 1.4, locally, about 4 frames a second on this laptop:

```bash
.venv/bin/python scripts/enhance_video.py call.mp4 data/uploads/me.mp4 \
    --start 95 --duration 14.5 --crop 210:270:1575:405 --scale 3 --weight 0.5
```

- `--crop W:H:X:Y` is in source pixels; `--weight` (0–1) mixes the restored face with the upscaled original, and
  about 0.5 keeps the person's own look. GFPGAN invents fine detail: check the result (it can redraw glasses or skin).
- Choose a stretch where hands stay below the chin and the face is not covered, then trim to it before
  `POST /avatars`. Ten clean seconds are enough: the footage plays forwards and backwards under any length of audio.
- Use only footage of people who have agreed to be turned into a talking avatar.

## Setup and configuration

`setup.sh` (re)installs everything and is safe to run again: downloads resume and finished ones are kept.
`setup.sh --weights-only` fetches only the model weights. Requirements: `uv`, `curl`, `ffmpeg`, an NVIDIA GPU and
driver (CUDA 11.8 runtime is bundled with PyTorch).

| Part | Location under `~/services/musetalk` | Size |
| --- | --- | --- |
| MuseTalk source, pinned to `engine/REVISION` | `engine/MuseTalk` (`models` links to `../../models`) | 15 MB |
| MuseTalk 1.5 UNet | `models/musetalkV15/unet.pth` | 3.2 GB |
| SD VAE (`stabilityai/sd-vae-ft-mse`) | `models/sd-vae/` | 320 MB |
| Whisper-tiny (`openai/whisper-tiny`) | `models/whisper/` | 145 MB |
| DWPose landmarks | `models/dwpose/dw-ll_ucoco_384.pth` | 390 MB |
| Face parsing (BiSeNet) + ResNet-18 | `models/face-parse-bisent/` | 100 MB |
| S3FD face detector | `models/torch/hub/checkpoints/` | 90 MB |
| Python 3.10 + PyTorch 2.0.1 (CUDA 11.8) + OpenMMLab | `.venv/` | about 6 GB |
| Avatars, uploads, rendered videos | `data/` | grows with use |

The MuseTalk 1.0 UNet and the SyncNet weights from upstream's `download_weights.sh` are not downloaded: 1.5
replaces 1.0, and SyncNet is only for training. Upstream's TensorFlow, TensorBoard and Gradio requirements are left
out too; inference does not use them.

`config.env` (restart after changes):

| Setting | Default | Effect |
| --- | --- | --- |
| `MUSETALK_PORT` | `8766` | Loopback port |
| `MUSETALK_BATCH_SIZE` | `8` | Frames per GPU step. Lower it if the GPU runs out of memory |
| `MUSETALK_MAX_HEIGHT` | `720` | Avatar footage is scaled to at most this height |
| `MUSETALK_MAX_SECONDS` | `60` | Longest footage kept per avatar |
| `MUSETALK_FPS` | `25` | Frame rate for avatars and output |
| `MUSETALK_QUEUE_SIZE` | `8` | Jobs that can wait behind the running one |
| `MUSETALK_KEEP_OUTPUTS` | `200` | Newest rendered videos kept in `data/outputs` |
| `MUSETALK_TTS_URL` | Maya TTS | OpenAI-style speech endpoint used for `text` requests |

The service runs with `HF_HUB_OFFLINE=1`: after setup it reads only local files. The systemd unit is capped at 7 GB of
RAM (`MemoryMax`).

## Performance on this laptop

Measured by `test.sh` on an RTX 4050 Laptop (6 GB) — see `run/test/report.json` for the latest run.

| Step | Measured (2026-12-10, batch size 8) |
|---|---|
| Load the models (`start.sh` until ready) | about 15 s; 1.9 GB of VRAM |
| Prepare an avatar from a 10 s video (250 frames, 416×720) | 40 s, once per avatar |
| Speak 60 s of audio, bust or full crop at 480 px high | 113 s (about 13 frames/s, half real time) |
| One-shot `/v1/lipsync` with a new 8 s video (prepares, then speaks) | 106 s |
| VRAM while rendering | about 2.2 GB for the service |
| Disk | `.venv` 5.5 GB, `models/` 4.2 GB, each prepared avatar about 2–6 MB per second of footage |

Rendering is not real time on this GPU, so render clips ahead of time (as files) rather than live.

## Troubleshooting

- Setup stops on a slow or broken network: run `setup.sh` again; finished files are kept and partial ones resume.
  The 2.3 GB PyTorch wheel can be fetched by itself with `curl -C -` into `run/wheels/`, and setup uses it from there.
- `503` from every request: the models are still loading, or failed; `GET /health` shows `error`.
- Out of GPU memory: lower `MUSETALK_BATCH_SIZE`, and stop other GPU programs (the Maya TTS service can share the GPU;
  both fit together).
- Mouth looks shifted or the chin is cut: prepare the avatar again with `bbox_shift` between about -9 and 9
  (positive moves the mouth region down).
- Blurry teeth up close: MuseTalk works at 256 × 256 per face; keep the face small in the output (`crop: bust` with
  `height` 480–720 looks right).
- If a proxy intercepts loopback traffic, use `--noproxy '*'` with cURL and `NO_PROXY=127.0.0.1,localhost`.
