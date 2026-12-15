# LatentSync 1.5: second lip-sync model

These are the extra files we added on top of the official LatentSync code to make the `*-videos-2/` folders. They do not include LatentSync itself.

- Official repo: https://github.com/bytedance/LatentSync
- Code we used: commit `a229c3948406bc2cf6eaf4873e662e70c6a04746`
- Weights we used: **LatentSync 1.5** from https://huggingface.co/ByteDance/LatentSync-1.5, revision `32a20d29aead0498e3e885e90dbbe8027da1b61b`
- Our GPU: RTX 4050 Laptop with 6 GB. The full batch of 14 videos took 42 minutes and peaked at 3.4 GB of GPU memory.

> The official repo's main branch now sets up **LatentSync 1.6**, which needs much more GPU memory. To match our videos, check out the commit above and download the **1.5** weights.

## What's here

| File | What it is | Where it goes |
|---|---|---|
| `patches/latentsync-1.5-low-memory.patch` | Our only change to official code, 3 files. It adds an optional low-memory mode (face detection on the CPU, finished frames moved off the GPU, faces restored in place), cuts output to exactly the audio length, and makes the final ffmpeg step copy the video stream and add `+faststart`. | Apply in the LatentSync checkout: `git apply patches/latentsync-1.5-low-memory.patch` |
| `local/run_15.py` | Batch renderer: loads the models once and renders every job in a JSON list. Options: `--frames` (frames per window), `--steps` (diffusion steps), `--cache-interval` (DeepCache), `--unsliced-vae`. | Copy `local/` into the checkout, so it runs as `python -m local.run_15` from the checkout root |
| `local/voice_avatar.py` | `prepare` scales each speaker's face clip to 25 fps and a fixed size and writes `batch.json`. `publish` / `publish-ready` check the renders, apply the motivation layout and copy the results to `<theme>-videos-2/`. | Same `local/` folder |
| `local/render_voice_avatar.sh` | Runs `run_15.py` and publishes each video as soon as it's done. | Same |
| `local/motivation_layout.py` | Puts the face in a raised circle over `clip/motivation-image.png`. Identical to `src/common/motivation_layout.py`. | Same |
| `local/NOTES.md` | Our original run notes, with measurements. | Reference only |

The scripts read the narration WAVs from `environment-videos/` and `motivation-videos/`. Make those first with OmniVoice (`src/voicestudio`), or reuse the ones in the repo.

## Setup steps for an agent

1. Clone the official repo and check out the commit: `git clone https://github.com/bytedance/LatentSync && cd LatentSync && git checkout a229c3948406bc2cf6eaf4873e662e70c6a04746`
2. Create a Python 3.10 environment with the official `requirements.txt` (PyTorch 2.5.1, diffusers 0.32.2, DeepCache 0.1.1, insightface, onnxruntime-gpu). `uv venv --python 3.10 && uv pip install -r requirements.txt` works. Also install ffmpeg.
   - We reused PyTorch 2.10 + CUDA 12.8 from VoiceStudio's environment instead. The official versions are the safer choice. Use a newer PyTorch only if the GPU needs it (RTX 50-series needs CUDA 12.8 or newer).
3. Download the weights into `checkpoints/`:
   - From `ByteDance/LatentSync-1.5`: `latentsync_unet.pt`, `whisper/tiny.pt`, and `auxiliary/models/buffalo_l/` (`det_10g.onnx`, `2d106det.onnx`, the face detector).
   - The VAE: https://huggingface.co/stabilityai/sd-vae-ft-mse (`config.json`, `diffusion_pytorch_model.bin`) into `checkpoints/sd-vae/`.
4. Apply the patch and copy `local/`, as in the table above.
5. Prepare and render:
   ```bash
   .venv/bin/python local/voice_avatar.py prepare /path/to/voice-avatar "$PWD/local/runs/voice-avatar"
   ./local/render_voice_avatar.sh /path/to/voice-avatar "$PWD/local/runs/voice-avatar" --frames 16 --steps 12 --cache-interval 3
   ```
   If the environment isn't `.venv-cuda`, edit `interpreter=` in `render_voice_avatar.sh`. Try a short test first: `prepare` also writes `smoke.json`, a 1.92-second job, which you can pass to `python -m local.run_15`.

## Choosing settings for your GPU

| GPU memory | What to do |
|---|---|
| 6 GB (ours) | Use the patch, which `run_15.py` always calls with `low_memory=True`. Use `--frames 16 --steps 12 --cache-interval 3`. If it runs out of memory, try `--frames 8`. |
| 8 GB or more | ByteDance's documented minimum for 1.5. The patch still works. More `--steps` (for example 20) can improve quality but is slower. |
| Much more, with 1.6 wanted | Use the official 1.6 setup instead. The patch and settings here are written for 1.5. |
| No NVIDIA GPU | Not practical. LatentSync needs CUDA. |

New speakers: add them to `SPEAKERS` in `local/voice_avatar.py` (clip path and output size) and to the `crops` table in `local/motivation_layout.py` (face square for the motivation circle).
