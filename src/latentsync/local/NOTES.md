# LatentSync 1.5 on the RTX 4050

This checkout uses the official ByteDance 1.5 U-Net checkpoint and Whisper Tiny from Hugging Face revision `32a20d29aead0498e3e885e90dbbe8027da1b61b`. Both downloaded files passed SHA-256 verification. The repository is pinned to `a229c3948406bc2cf6eaf4873e662e70c6a04746`.

Use `.venv-cuda/bin/python` in this checkout. The local environment reuses the installed VoiceStudio Python 3.11 and PyTorch 2.10 CUDA 12.8 runtime. LatentSync-specific dependencies are installed in `.venv-cuda`. Checkpoints, face detection and audio processing are local. The batch runner uses FP16 with CPU face detection and Whisper, sliced VAE processing, guidance 1.0, and DeepCache.

The 48-frame Anand test at 256-pixel face resolution, 16 frames per window and 12 diffusion steps ran at 3,107 MiB allocated and 3,318 MiB reserved by PyTorch. The detailed measurements are in `local/runs/voice-avatar/smoke-16.log`.

## Run the prepared batch

Run this from this checkout with the existing batch manifest.

```bash
./local/render_voice_avatar.sh \
    /path/to/voice-avatar \
    "$PWD/local/runs/voice-avatar" \
    --frames 16 --steps 12 --cache-interval 3
```

The manifest uses the cropped source clips and Carlton's portrait, and the narration WAVs in the corresponding first-generation folders. The runner skips complete raw renders on restart. It publishes verified MP4s and companion WAVs in the two `-videos-2` folders. Motivation videos get the established raised-circle layout. Progress from the current background batch is recorded in `local/runs/voice-avatar/batch.log`.

The full batch completed all 14 30-second clips. Combined render time was 42.0 minutes, and the highest logged PyTorch memory reservation was 3,414 MiB.
