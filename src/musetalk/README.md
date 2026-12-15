# MuseTalk 1.5: first lip-sync model

This is how we made the `results/<script>/musetalk/` videos. MuseTalk's own code is **not changed**. We run it unmodified inside a small local web service of our own.

- Official repo: https://github.com/TMElyralab/MuseTalk
- Code we used: commit `c7513c27150a86d8c11222a5058940269fd06196`, pinned in `service/engine/REVISION`
- Weights: MuseTalk 1.5 (`musetalkV15/unet.pth`), the SD VAE (`sd-vae-ft-mse`), Whisper tiny, DWPose, BiSeNet face parsing and the S3FD face detector
- Our GPU: RTX 4050 Laptop with 6 GB. One 30-second video takes about 1 minute once the speaker's face has been prepared.

## What's here

| File | What it is |
|---|---|
| `service/` | Our MuseTalk service: a FastAPI server on `127.0.0.1:8766`. Copy this folder anywhere, for example `~/services/musetalk`. `service/SERVICE.md` documents it fully: API, settings, how it works. |
| `service/setup.sh` | Installs everything into the folder: downloads the pinned MuseTalk code and all weights (resumable), and builds a Python 3.10 environment with PyTorch 2.0.1 + CUDA 11.8 and OpenMMLab (mmcv 2.0.1, mmdet 3.1.0, mmpose 1.1.0). Needs `uv`, `curl`, `git`, `ffmpeg`. |
| `service/start.sh`, `stop.sh`, `test.sh` | Start it (as a systemd user unit), stop it, run an end-to-end test. `start.sh --foreground` runs it in the terminal instead. |
| `service/config.env` | Settings: port, `MUSETALK_BATCH_SIZE` (frames per GPU step), longest footage kept, frame rate. |
| `service/musetalk_service.py`, `engine_runtime.py`, `scripts/` | The service code. `scripts/enhance_video.py` is an optional face-restoration pass (GFPGAN). We did not use it for the published videos. |

## Setup steps for an agent

1. Copy `service/` to where the service should live and run `setup.sh`. Run it again if a download breaks: finished files are kept. Expect about 4.7 GB of weights plus about 5–6 GB for the Python environment.
2. `start.sh` (it waits until the models are loaded), then `test.sh` (renders MuseTalk's sample).
3. Make videos with `python3 src/run.py ... --model musetalk`. It starts the service if it isn't running, sends each face and narration with our settings (full frame, 25 fps, MP4), and stops the service again if it started it. Set `MUSETALK_DIR` if you put the service somewhere other than `~/services/musetalk`.

## Choosing settings for your hardware

| Hardware | What to do |
|---|---|
| NVIDIA with 6 GB (ours) | Defaults: `MUSETALK_BATCH_SIZE=8`. |
| Less than 6 GB, or out-of-memory errors | Lower `MUSETALK_BATCH_SIZE` in `config.env` (4, then 2) and restart. Slower, same quality. |
| 8 GB or more | Raise `MUSETALK_BATCH_SIZE` (16 or more) for speed. Quality does not change. |
| RTX 50-series (Blackwell) | PyTorch 2.0.1 + CUDA 11.8 does not support it. Edit `setup.sh` to use a newer PyTorch (CUDA 12.8 build) with a matching mmcv, or build mmcv from source. Expect some trial and error with OpenMMLab versions. |
| No NVIDIA GPU | Not practical: the service and its OpenMMLab parts are built for CUDA. |

If faces sit oddly or the mouth area looks wrong, MuseTalk's `bbox_shift` (per speaker, set when the face is prepared) moves the mouth region. We used the default, 0.
