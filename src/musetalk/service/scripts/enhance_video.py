"""Turn a small or soft clip of a face into avatar footage: cut a time range, crop a region (for example one tile of a
video-call recording), upscale it, and sharpen the face with GFPGAN 1.4, all locally.

    .venv/bin/python scripts/enhance_video.py IN.mp4 OUT.mp4 --start 95 --duration 14.5 --crop 210:270:1575:405 --scale 3

--weight blends the restored face with the upscaled original (1 = fully restored, 0 = off); about 0.5 keeps the
person's own look. The result has no audio and runs at 25 frames per second, ready for POST /avatars.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import torch

HERE = Path(__file__).resolve().parent.parent


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("src", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--start", type=float, default=0.0, help="seconds")
    p.add_argument("--duration", type=float, default=None, help="seconds")
    p.add_argument("--crop", default=None, help="W:H:X:Y in source pixels")
    p.add_argument("--scale", type=float, default=2.0, help="upscale factor before restoring the face")
    p.add_argument("--weight", type=float, default=0.5, help="how much of the restored face to use, 0..1")
    p.add_argument("--fps", type=int, default=25)
    a = p.parse_args()
    a.src, a.out = a.src.resolve(), a.out.resolve()  # before changing folder below

    vf = [f"fps={a.fps}"]
    if a.crop:
        vf.append(f"crop={a.crop}")
    probe = ["ffmpeg", "-v", "error", "-ss", str(a.start), *(["-t", str(a.duration)] if a.duration else []),
             "-i", str(a.src), "-vf", ",".join(vf), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]  # fmt: skip
    raw = subprocess.run(probe, capture_output=True, check=True).stdout
    if a.crop:
        w, h = (int(v) for v in a.crop.split(":")[:2])
    else:
        info = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                               "stream=width,height", "-of", "csv=p=0", str(a.src)], capture_output=True, text=True)  # fmt: skip
        w, h = (int(v) for v in info.stdout.strip().split(","))
    frames = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)
    ow, oh = int(w * a.scale) // 2 * 2, int(h * a.scale) // 2 * 2

    os.chdir(HERE / "models")  # GFPGAN and facexlib look for gfpgan/weights/*.pth from here
    from gfpgan import GFPGANer

    restorer = GFPGANer(model_path="gfpgan/weights/GFPGANv1.4.pth", upscale=1, arch="clean", channel_multiplier=2,
                        bg_upsampler=None, device=torch.device("cuda" if torch.cuda.is_available() else "cpu"))  # fmt: skip
    a.out.parent.mkdir(parents=True, exist_ok=True)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{ow}x{oh}",
                            "-r", str(a.fps), "-i", "-", "-c:v", "libx264", "-crf", "14", "-preset", "slow",
                            "-pix_fmt", "yuv420p", str(a.out)], stdin=subprocess.PIPE)  # fmt: skip
    started, missed = time.time(), 0
    for i, f in enumerate(frames):
        big = cv2.resize(f, (ow, oh), interpolation=cv2.INTER_LANCZOS4)
        _, faces, restored = restorer.enhance(big, has_aligned=False, only_center_face=True, paste_back=True,
                                              weight=a.weight)  # fmt: skip
        if restored is None or not faces:
            missed += 1
            restored = big
        enc.stdin.write(np.ascontiguousarray(restored).tobytes())
        if i % 50 == 0:
            print(f"{i}/{len(frames)} frames", file=sys.stderr)
    enc.stdin.close()
    enc.wait()
    print(f"{len(frames)} frames {ow}x{oh} in {time.time() - started:.0f}s, face not found in {missed} -> {a.out}")


if __name__ == "__main__":
    main()
