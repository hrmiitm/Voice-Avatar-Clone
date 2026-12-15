"""MuseTalk 1.5 runtime: loads the models once, prepares avatars, and lip-syncs speech onto them.

An avatar is a short video (or one photo) of a person, prepared once: frames, face boxes, blend masks and the VAE
latents of the face crops are stored under avatars/<id>/. Speaking then needs only Whisper features, the UNet and
the VAE decoder, so it is fast. The avatar's own footage plays forward and back (ping-pong) under the new mouth, so
head and hand movement come from the person's real video.

Compared with upstream scripts/realtime_inference.py this keeps the same models, settings (v1.5, jaw blending,
extra_margin 10, cheek width 90) and steps, but stores frames as JPEG, scales large videos down, caps the length, reads
frames from disk as needed instead of holding every frame in memory, drops frames without a face instead of
misaligning them, and streams the output straight to ffmpeg.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import torch

ROOT = Path(__file__).resolve().parent
ENGINE = ROOT / "engine" / "MuseTalk"
Progress = Callable[[float, str], None]


def _quiet(*_: object) -> None:
    pass


@dataclass
class _Unet:  # the shape MuseTalk's code expects: the network is .model
    model: torch.nn.Module


@dataclass
class Options:
    """How a spoken clip is rendered."""

    crop: str | list[int] = "full"  # full | bust (head and shoulders, 3:4) | face (tight square) | [x, y, w, h]
    height: int | None = None  # scale the output to this height (even); None keeps the avatar's size
    format: str = "mp4"  # mp4 (H.264 + AAC) | webm (VP9 + Opus)
    start_frame: int = 0  # where in the avatar's footage the clip starts
    fps: int = 25
    crf: int = 20


class Runtime:
    def __init__(self, avatars: Path, outputs: Path, batch_size: int = 8, max_height: int = 720,
                 max_seconds: float = 60.0, fps: int = 25) -> None:  # fmt: skip
        self.avatars, self.outputs = avatars, outputs
        self.batch_size, self.max_height, self.max_seconds, self.fps = batch_size, max_height, max_seconds, fps
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.lock = threading.Lock()  # one GPU job at a time
        self.loaded = False
        self._prep = None

    # ------------------------------------------------------------------ models
    def load(self) -> None:
        """Load the UNet, VAE, positional encoding, Whisper and face parsing. MuseTalk reads ./models/... and its own
        configs relative to its folder, so the runtime works from there."""
        os.chdir(ENGINE)
        for p in (str(ENGINE), str(ENGINE / "musetalk" / "utils")):
            if p not in sys.path:
                sys.path.insert(0, p)
        from musetalk.models.unet import PositionalEncoding
        from musetalk.models.vae import VAE
        from musetalk.utils.audio_processor import AudioProcessor
        from musetalk.utils.face_parsing import FaceParsing
        from transformers import WhisperModel

        half = torch.float16 if self.device.type == "cuda" else torch.float32
        vae = VAE(model_path="models/sd-vae")
        vae.vae = vae.vae.to(self.device, half)
        self.vae, self.unet, self.dtype = vae, _Unet(self._load_unet(half)), half
        self.pe = PositionalEncoding(d_model=384).to(self.device, half)
        self.timesteps = torch.tensor([0], device=self.device)
        self.audio = AudioProcessor(feature_extractor_path="models/whisper")
        self.whisper = WhisperModel.from_pretrained("models/whisper").to(self.device, half).eval()
        self.whisper.requires_grad_(False)
        self.fp = FaceParsing(left_cheek_width=90, right_cheek_width=90)
        self.loaded = True

    def _load_unet(self, dtype: torch.dtype):
        """MuseTalk's own loader keeps the 3.2 GB float32 checkpoint on the GPU next to a float32 model, which does not fit
        in 6 GB. Here the model is built without memory and each tensor goes to the GPU already in half precision:
        about 1.6 GB of VRAM and one checkpoint's worth of RAM at the peak."""
        from accelerate import init_empty_weights
        from accelerate.utils import set_module_tensor_to_device
        from diffusers import UNet2DConditionModel

        config = json.loads(Path("models/musetalkV15/musetalk.json").read_text())
        with init_empty_weights():
            model = UNet2DConditionModel(**config)
        weights = torch.load("models/musetalkV15/unet.pth", map_location="cpu")
        expected = {name for name, _ in model.named_parameters()} | {name for name, _ in model.named_buffers()}
        if missing := expected - weights.keys():
            raise RuntimeError(f"unet.pth lacks {len(missing)} tensors, e.g. {sorted(missing)[:3]}")
        for name in list(weights):
            set_module_tensor_to_device(model, name, self.device, value=weights.pop(name), dtype=dtype)
        return model.eval().requires_grad_(False)

    def _preprocessing(self):
        """Face landmarks (DWPose) and face detection (S3FD), loaded on first use: only preparing an avatar needs them."""
        if self._prep is None:
            from musetalk.utils import preprocessing

            self._prep = preprocessing
        return self._prep

    # ------------------------------------------------------------------ avatars
    def avatar_dir(self, avatar_id: str) -> Path:
        return self.avatars / avatar_id

    def list_avatars(self) -> list[dict]:
        out = []
        for meta in sorted(self.avatars.glob("*/meta.json")):
            try:
                out.append(json.loads(meta.read_text()))
            except (OSError, ValueError):
                continue
        return out

    def get_avatar(self, avatar_id: str) -> dict:
        meta = self.avatar_dir(avatar_id) / "meta.json"
        if not meta.is_file():
            raise KeyError(f"no avatar named {avatar_id}")
        return json.loads(meta.read_text())

    def delete_avatar(self, avatar_id: str) -> None:
        self.get_avatar(avatar_id)
        shutil.rmtree(self.avatar_dir(avatar_id))

    @torch.no_grad()
    def prepare(self, avatar_id: str, source: Path, progress: Progress = _quiet, max_seconds: float | None = None,
                bbox_shift: int = 0, extra_margin: int = 10) -> dict:  # fmt: skip
        """Turn a video or a photo into an avatar. Replaces an avatar of the same id."""
        with self.lock:
            final, work = self.avatar_dir(avatar_id), self.avatars / f".{avatar_id}.tmp"
            shutil.rmtree(work, ignore_errors=True)
            (work / "frames").mkdir(parents=True)
            (work / "masks").mkdir()
            try:
                meta = self._prepare(avatar_id, source, work, progress, max_seconds or self.max_seconds, bbox_shift,
                                     extra_margin)  # fmt: skip
            except BaseException:
                shutil.rmtree(work, ignore_errors=True)
                raise
            shutil.rmtree(final, ignore_errors=True)
            work.rename(final)
            return meta

    def _prepare(self, avatar_id, source, work, progress, max_seconds, bbox_shift, extra_margin) -> dict:
        progress(0.02, "reading frames")
        image = source.suffix.lower() in {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
        scale = f"scale=-2:'min({self.max_height},ih)':flags=lanczos"
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(source)]
        cmd += ["-frames:v", "1", "-vf", scale] if image else ["-t", str(max_seconds), "-vf", f"fps={self.fps},{scale}"]
        subprocess.run([*cmd, "-q:v", "2", str(work / "frames" / "%08d.jpg")], check=True, capture_output=True)
        paths = sorted((work / "frames").glob("*.jpg"))
        if not paths:
            raise ValueError("no frames could be read from the source")

        prep = self._preprocessing()
        progress(0.05, f"finding the face in {len(paths)} frames")
        kept, coords, latents, boxes = [], [], [], []
        chunk = 32
        for start in range(0, len(paths), chunk):
            part = [str(p) for p in paths[start : start + chunk]]
            try:
                found, frames = prep.get_landmark_and_bbox(part, bbox_shift)
            except ZeroDivisionError:  # upstream averages over the faces it found: none in this batch
                continue
            for path, bbox, frame in zip(part, found, frames):
                if bbox == prep.coord_placeholder:
                    continue
                x1, y1, x2, y2 = (int(v) for v in bbox)
                y2 = min(y2 + extra_margin, frame.shape[0])
                x1, y1 = max(0, x1), max(0, y1)
                if x2 - x1 < 16 or y2 - y1 < 16:
                    continue
                crop = cv2.resize(frame[y1:y2, x1:x2], (256, 256), interpolation=cv2.INTER_LANCZOS4)
                latents.append(self.vae.get_latents_for_unet(crop).to("cpu", torch.float16))
                from musetalk.utils.blending import get_image_prepare_material

                mask, box = get_image_prepare_material(frame, [x1, y1, x2, y2], fp=self.fp, mode="jaw")
                n = len(kept)
                cv2.imwrite(str(work / "masks" / f"{n:08d}.png"), mask)
                os.replace(path, work / "frames" / f"k{n:08d}.jpg")
                kept.append(n)
                coords.append([x1, y1, x2, y2])
                boxes.append([int(v) for v in box])
            progress(0.05 + 0.9 * min(1.0, (start + chunk) / len(paths)), f"prepared {min(start + chunk, len(paths))} of {len(paths)} frames")
        for p in (work / "frames").glob("0*.jpg"):  # frames without a face
            p.unlink()
        if not kept:
            raise ValueError("no face was found in the source")
        for n in kept:  # final names
            os.replace(work / "frames" / f"k{n:08d}.jpg", work / "frames" / f"{n:08d}.jpg")

        torch.save(torch.cat(latents, dim=0), work / "latents.pt")
        h, w = cv2.imread(str(work / "frames" / "00000000.jpg")).shape[:2]
        shutil.copyfile(work / "frames" / "00000000.jpg", work / "preview.jpg")
        meta = {
            "id": avatar_id,
            "source": source.name,
            "kind": "image" if image else "video",
            "frames": len(kept),
            "skipped_frames": len(paths) - len(kept),
            "fps": self.fps,
            "seconds": round(len(kept) / self.fps, 2),
            "width": w,
            "height": h,
            "created": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "model": "MuseTalk 1.5",
            "settings": {"bbox_shift": bbox_shift, "extra_margin": extra_margin, "parsing_mode": "jaw", "cheek_width": 90},
        }
        (work / "geometry.json").write_text(json.dumps({"coords": coords, "mask_boxes": boxes}))
        (work / "meta.json").write_text(json.dumps(meta, indent=1))
        progress(1.0, "avatar ready")
        return meta

    # ------------------------------------------------------------------ speaking
    @torch.no_grad()
    def speak(self, avatar_id: str, audio_path: Path, out: Path, opts: Options, progress: Progress = _quiet) -> dict:
        """Lip-sync audio onto an avatar and write a video with that audio."""
        with self.lock:
            return self._speak(avatar_id, audio_path, out, opts, progress)

    def _speak(self, avatar_id, audio_path, out, opts, progress) -> dict:
        from musetalk.utils.blending import get_image_blending

        meta = self.get_avatar(avatar_id)
        folder = self.avatar_dir(avatar_id)
        geo = json.loads((folder / "geometry.json").read_text())
        coords, boxes = geo["coords"], geo["mask_boxes"]
        latents = torch.load(folder / "latents.pt")
        n_src = len(coords)

        progress(0.02, "reading the audio")
        wav = out.with_suffix(".input.wav")  # MuseTalk's audio reader expects a plain wav at 16 kHz is fine
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(audio_path), "-ac", "1", "-ar", "16000", str(wav)],
                       check=True, capture_output=True)  # fmt: skip
        features, length = self.audio.get_audio_feature(str(wav), weight_dtype=self.dtype)
        chunks = self.audio.get_whisper_chunk(features, self.device, self.dtype, self.whisper, length, fps=opts.fps,
                                              audio_padding_length_left=2, audio_padding_length_right=2)  # fmt: skip
        total = len(chunks)
        cycle = max(1, 2 * n_src - 2) if n_src > 1 else 1

        def source_index(i: int) -> int:  # ping-pong through the footage
            j = (i + opts.start_frame) % cycle
            return j if j < n_src else cycle - j

        crop = self._crop_box(meta, coords, opts.crop)
        cw, ch = crop[2], crop[3]
        if opts.height:
            oh = int(opts.height) // 2 * 2
            ow = max(2, round(cw * oh / ch) // 2 * 2)
        else:
            ow, oh = cw // 2 * 2, ch // 2 * 2
        if opts.format == "webm":
            codec = ["-c:v", "libvpx-vp9", "-crf", str(opts.crf + 12), "-b:v", "0", "-row-mt", "1", "-c:a", "libopus", "-b:a", "96k"]
        else:
            codec = ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(opts.crf), "-pix_fmt", "yuv420p",
                     "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart"]  # fmt: skip
        ffmpeg = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{ow}x{oh}", "-r", str(opts.fps),
             "-i", "-", "-i", str(audio_path), "-map", "0:v", "-map", "1:a", *codec, "-shortest", str(out)],
            stdin=subprocess.PIPE, stderr=subprocess.PIPE,
        )  # fmt: skip
        started = time.time()
        try:
            for b in range(0, total, self.batch_size):
                idx = [source_index(i) for i in range(b, min(total, b + self.batch_size))]
                audio_batch = self.pe(chunks[b : b + len(idx)].to(self.device))
                latent_batch = latents[idx].to(self.device, self.unet.model.dtype)
                pred = self.unet.model(latent_batch, self.timesteps, encoder_hidden_states=audio_batch).sample
                faces = self.vae.decode_latents(pred.to(self.device, self.vae.vae.dtype))
                for k, face in zip(idx, faces):
                    frame = cv2.imread(str(folder / "frames" / f"{k:08d}.jpg"))
                    x1, y1, x2, y2 = coords[k]
                    face = cv2.resize(face.astype(np.uint8), (x2 - x1, y2 - y1))
                    mask = cv2.imread(str(folder / "masks" / f"{k:08d}.png"), cv2.IMREAD_GRAYSCALE)
                    frame = get_image_blending(frame, face, coords[k], mask, boxes[k])
                    x, y = crop[0], crop[1]
                    view = frame[y : y + ch, x : x + cw]
                    if view.shape[1] != ow or view.shape[0] != oh:
                        view = cv2.resize(view, (ow, oh), interpolation=cv2.INTER_AREA)
                    ffmpeg.stdin.write(np.ascontiguousarray(view).tobytes())
                progress(0.05 + 0.93 * min(1.0, (b + len(idx)) / total), f"rendered {b + len(idx)} of {total} frames")
        finally:
            ffmpeg.stdin.close()
            err = ffmpeg.stderr.read().decode(errors="replace")
            code = ffmpeg.wait()
            wav.unlink(missing_ok=True)
        if code != 0:
            raise RuntimeError(f"ffmpeg failed: {err.strip()[-400:]}")
        took = time.time() - started
        progress(1.0, "done")
        return {"avatar": avatar_id, "frames": total, "seconds": round(total / opts.fps, 2), "render_seconds": round(took, 2),
                "width": ow, "height": oh, "format": opts.format, "file": out.name}  # fmt: skip

    @staticmethod
    def _crop_box(meta: dict, coords: list[list[int]], crop) -> list[int]:
        """One fixed crop for the whole clip, so the frame does not jump. bust and face centre on the median face."""
        W, H = meta["width"], meta["height"]
        if isinstance(crop, (list, tuple)) and len(crop) == 4:
            x, y, w, h = (int(v) for v in crop)
        elif crop in ("bust", "face"):
            c = np.median(np.array(coords, dtype=float), axis=0)
            fw, fh = c[2] - c[0], c[3] - c[1]
            cx, cy = (c[0] + c[2]) / 2, (c[1] + c[3]) / 2
            if crop == "face":
                w = h = 2.2 * max(fw, fh)
                y = cy - 0.55 * h
            else:  # head and shoulders, portrait 3:4
                w = 3.0 * fw
                h = w * 4 / 3
                y = c[1] - 0.9 * fh
            x = cx - w / 2
            w, h = min(w, W), min(h, H)
        else:
            x, y, w, h = 0, 0, W, H
        x = int(max(0, min(x, W - w)))
        y = int(max(0, min(y, H - h)))
        return [x, y, int(w) // 2 * 2, int(h) // 2 * 2]
