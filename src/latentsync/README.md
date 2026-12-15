# LatentSync 1.5: second lip-sync model

This is how we made the `results/<script>/latentsync/` videos. Only our additions are here: LatentSync itself comes from the official repo.

- Official repo: https://github.com/bytedance/LatentSync
- Code we used: commit `a229c3948406bc2cf6eaf4873e662e70c6a04746`
- Weights we used: **LatentSync 1.5** from https://huggingface.co/ByteDance/LatentSync-1.5, revision `32a20d29aead0498e3e885e90dbbe8027da1b61b`
- Our GPU: RTX 4050 Laptop with 6 GB. Our 14 videos of 30 s took 42 minutes in total and peaked at 3.4 GB of GPU memory.

> The official repo's main branch now sets up **LatentSync 1.6**, which needs much more GPU memory. To match our videos, check out the commit above and download the **1.5** weights.

## What's here

| File | What it is |
|---|---|
| `patches/latentsync-1.5-low-memory.patch` | Our only change to official code, 3 files. It adds an optional low-memory mode (face detection on the CPU, finished frames moved off the GPU, faces restored in place), cuts output to exactly the audio length, and makes the final ffmpeg step copy the video stream and add `+faststart`. Apply it in the checkout with `git apply`. |
| `run_15.py` | Batch renderer: loads the models once, renders every job in a JSON list (`video`, `audio`, `output`, `seconds`) with a fixed seed, and checks each result. `src/run.py` runs it from inside the checkout with `PYTHONPATH` set to it, so you don't need to copy it there. |
| `NOTES.md` | Our original run notes, with memory measurements. |

`src/run.py` prepares each face the way our runs did: 25 fps, at most 720 px high, even sizes; a photo becomes a one-frame video. It then calls `run_15.py` and applies the script's layout.

## Setup steps for an agent

1. Clone the official repo and check out the commit: `git clone https://github.com/bytedance/LatentSync ~/LatentSync && cd ~/LatentSync && git checkout a229c3948406bc2cf6eaf4873e662e70c6a04746`
2. Create a Python 3.10 environment from the official `requirements.txt` (PyTorch 2.5.1, diffusers 0.32.2, DeepCache 0.1.1, insightface, onnxruntime-gpu), for example `uv venv --python 3.10 .venv && uv pip install --python .venv/bin/python -r requirements.txt`. Also install ffmpeg.
   - We reused PyTorch 2.10 + CUDA 12.8 from VoiceStudio's environment instead. The official versions are the safer choice. Use a newer PyTorch only if the GPU needs it (RTX 50-series needs CUDA 12.8 or newer).
3. Download the weights into `checkpoints/`:
   - From `ByteDance/LatentSync-1.5`: `latentsync_unet.pt`, `whisper/tiny.pt`, and `auxiliary/models/buffalo_l/` (`det_10g.onnx`, `2d106det.onnx`, the face detector).
   - The VAE: https://huggingface.co/stabilityai/sd-vae-ft-mse (`config.json`, `diffusion_pytorch_model.bin`) into `checkpoints/sd-vae/`.
4. Apply the patch: `git apply /path/to/this/repo/src/latentsync/patches/latentsync-1.5-low-memory.patch`
5. Test from the repo root: `python3 src/run.py --script environment --speaker anand --model latentsync --force`. Set `LATENTSYNC_DIR` / `LATENTSYNC_PYTHON` if you used other paths.

## Choosing settings for your GPU

Pass these through `LATENTSYNC_ARGS`, for example `LATENTSYNC_ARGS="--frames 8 --steps 12 --cache-interval 3"`.

| GPU memory | What to do |
|---|---|
| 6 GB (ours) | The defaults: `--frames 16 --steps 12 --cache-interval 3`. The patch is needed (`run_15.py` always runs in low-memory mode). If it runs out of memory, try `--frames 8`. |
| 8 GB or more | ByteDance's documented minimum for 1.5. More `--steps` (for example 20) can improve quality but is slower. |
| Much more, with 1.6 wanted | Use the official 1.6 setup instead. The patch and `run_15.py` are written for 1.5. |
| No NVIDIA GPU | Not practical. LatentSync needs CUDA. |
