"""Local FP16 inference runner for the official LatentSync 1.5 weights."""
import argparse
import gc
import json
import os
from pathlib import Path
import subprocess
import time

import cv2
import numpy as np
import torch
from accelerate import init_empty_weights
from diffusers import AutoencoderKL, DDIMScheduler
from omegaconf import OmegaConf
from tqdm import tqdm

from latentsync.models.unet import UNet3DConditionModel
from latentsync.pipelines.lipsync_pipeline import LipsyncPipeline
from latentsync.whisper.audio2feature import Audio2Feature


class CachedPipeline(LipsyncPipeline):
    def affine_transform_video(self, video_frames):
        key = (self.source_key, len(video_frames))
        if getattr(self, "frame_cache_key", None) == key:
            print(f"Using cached face geometry for {self.source_key}", flush=True)
            return self.frame_cache

        aligned = []
        missing = []
        for index, frame in enumerate(tqdm(video_frames, desc="Aligning faces", mininterval=3)):
            try:
                aligned.append(self.image_processor.affine_transform(frame))
            except RuntimeError as error:
                if str(error) != "Face not detected":
                    raise
                aligned.append(None)
                missing.append(index)
        valid = np.array([index for index, frame in enumerate(aligned) if frame is not None])
        if not len(valid) or len(missing) > max(1, len(video_frames) * .1):
            raise RuntimeError(f"Face detection missed {len(missing)} of {len(video_frames)} frames")
        for index in missing:
            nearest = int(valid[np.argmin(np.abs(valid - index))])
            _, box, matrix = aligned[nearest]
            height, width = box[3] - box[1], box[2] - box[0]
            warped = cv2.warpAffine(
                video_frames[index], matrix.squeeze(0).float().cpu().numpy(),
                (width, height), flags=cv2.INTER_LINEAR, borderValue=(127, 127, 127),
            )
            resolution = self.image_processor.resolution
            pixels = cv2.resize(warped, (resolution, resolution), interpolation=cv2.INTER_LANCZOS4)
            aligned[index] = (torch.from_numpy(pixels).permute(2, 0, 1), box, matrix)
        if missing:
            print(f"Aligned {len(missing)} missed frames using nearby face geometry and current pixels", flush=True)
        faces, boxes, matrices = zip(*aligned)
        self.frame_cache_key = key
        self.frame_cache = torch.stack(faces), list(boxes), list(matrices)
        return self.frame_cache


def load_pipeline(window, cache_interval, slice_vae):
    cfg = OmegaConf.load("configs/unet/stage2.yaml")
    dtype = torch.float16
    scheduler = DDIMScheduler.from_pretrained("configs")
    audio = Audio2Feature(
        model_path="checkpoints/whisper/tiny.pt",
        device="cpu",
        num_frames=window,
        audio_feat_length=cfg.data.audio_feat_length,
    )
    vae = AutoencoderKL.from_pretrained(
        "checkpoints/sd-vae", torch_dtype=dtype, use_safetensors=False, local_files_only=True,
    )
    vae.register_to_config(scaling_factor=0.18215, shift_factor=0)

    print("Loading the official 1.5 checkpoint with memory-mapped CPU storage", flush=True)
    with init_empty_weights():
        model = UNet3DConditionModel.from_config(OmegaConf.to_container(cfg.model))
    checkpoint = torch.load("checkpoints/latentsync_unet.pt", map_location="cpu", weights_only=True, mmap=True)
    state = checkpoint["state_dict"]
    state = {
        key: tensor.to(device="cuda", dtype=dtype if tensor.is_floating_point() else tensor.dtype)
        for key, tensor in state.items()
    }
    torch.nn.Module.load_state_dict(model, state, strict=True, assign=True)
    del checkpoint, state
    pipeline = CachedPipeline(vae=vae, audio_encoder=audio, unet=model, scheduler=scheduler).to("cuda")
    if slice_vae:
        pipeline.enable_vae_slicing()
    if cache_interval > 1:
        from DeepCache import DeepCacheSDHelper

        helper = DeepCacheSDHelper(pipe=pipeline)
        helper.set_params(cache_interval=cache_interval, cache_branch_id=0)
        helper.enable()
        pipeline.deep_cache_helper = helper
    return cfg, pipeline


def video_info(path):
    text = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height,nb_frames",
        "-of", "json", path,
    ])
    return json.loads(text)


def run_job(pipeline, cfg, job, args):
    video, audio, output = (Path(job[key]).resolve() for key in ("video", "audio", "output"))
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.is_file():
        print(f"Already rendered {output}", flush=True)
        return
    pipeline.source_key = video
    staging = output.with_suffix(".partial.mp4")
    allocated_start = time.monotonic()
    torch.cuda.reset_peak_memory_stats()
    generator = torch.Generator(device="cuda").manual_seed(1247)
    pipeline(
        video_path=str(video), audio_path=str(audio), video_out_path=str(staging),
        num_frames=args.frames, num_inference_steps=args.steps, guidance_scale=1.0,
        weight_dtype=torch.float16, width=cfg.data.resolution, height=cfg.data.resolution,
        mask_image_path=cfg.data.mask_image_path,
        temp_dir=str(output.parent / ".inference-work"), generator=generator,
        low_memory=True, prepared_video=True, exact_audio_length=True,
    )
    result = video_info(staging)
    tracks = {stream["codec_type"]: stream for stream in result["streams"]}
    if set(tracks) != {"audio", "video"} or abs(float(result["format"]["duration"]) - job["seconds"]) > .06:
        raise ValueError(f"Unexpected rendered media: {result}")
    os.replace(staging, output)
    elapsed = time.monotonic() - allocated_start
    allocated = torch.cuda.max_memory_allocated() / (1 << 20)
    reserved = torch.cuda.max_memory_reserved() / (1 << 20)
    print(
        f"COMPLETE {output.name} | {elapsed:.1f}s elapsed | PyTorch peak {allocated:.0f} MiB allocated, "
        f"{reserved:.0f} MiB reserved",
        flush=True,
    )
    gc.collect()
    torch.cuda.empty_cache()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="JSON list of video, audio, output and seconds entries")
    parser.add_argument("--frames", type=int, default=8)
    parser.add_argument("--steps", type=int, default=16)
    parser.add_argument("--cache-interval", type=int, default=3)
    parser.add_argument("--unsliced-vae", action="store_true")
    args = parser.parse_args()
    jobs = json.loads(args.manifest.read_text())
    if not jobs or not torch.cuda.is_available():
        raise RuntimeError("A non-empty manifest and CUDA are required")
    torch.set_num_threads(4)
    cv2.setNumThreads(2)
    print(f"Using {torch.cuda.get_device_name(0)} | {args.frames} frames per window | {args.steps} steps", flush=True)
    cfg, pipeline = load_pipeline(args.frames, args.cache_interval, not args.unsliced_vae)
    errors = []
    for job in jobs:
        try:
            run_job(pipeline, cfg, job, args)
        except Exception as error:
            errors.append((job["output"], type(error).__name__, str(error)))
            print(f"ERROR {job['output']}: {type(error).__name__}: {error}", flush=True)
            gc.collect()
            torch.cuda.empty_cache()
            if len(jobs) == 1:
                raise
    if errors:
        raise RuntimeError(errors)


if __name__ == "__main__":
    main()
