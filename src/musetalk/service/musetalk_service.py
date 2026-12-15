"""MuseTalk lip-sync service: a loopback HTTP API any local project can call.

    ~/services/musetalk/start.sh            # then http://127.0.0.1:8766/docs
    POST /avatars                    make an avatar from a video or a photo (upload, or a local path)
    POST /avatars/{id}/speak         lip-sync audio (upload, local path, or text via the Maya TTS service) onto it
    POST /v1/lipsync                 one call: video or photo + audio -> lip-synced video
    GET  /jobs/{id}                  progress of a job; GET /jobs/{id}/result for its video
    GET  /avatars, /health, /docs

Heavy work runs as jobs, one at a time on the GPU. Add ?wait=true to block until a job is done. See README.md.
"""

from __future__ import annotations

import hashlib
import json
import os
import queue
import re
import shutil
import threading
import time
import traceback
import uuid
from pathlib import Path
from typing import Any

import httpx
import torch
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse

from engine_runtime import ROOT, Options, Runtime

DATA = Path(os.environ.get("MUSETALK_DATA", ROOT / "data"))
AVATARS, OUTPUTS, UPLOADS = DATA / "avatars", DATA / "outputs", DATA / "uploads"
for d in (AVATARS, OUTPUTS, UPLOADS):
    d.mkdir(parents=True, exist_ok=True)
QUEUE_SIZE = int(os.environ.get("MUSETALK_QUEUE_SIZE", 8))
KEEP_OUTPUTS = int(os.environ.get("MUSETALK_KEEP_OUTPUTS", 200))  # newest rendered videos kept on disk
TTS_URL = os.environ.get("MUSETALK_TTS_URL", "http://127.0.0.1:8765/v1/audio/speech")
ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
VIDEO_TYPES = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".jpg", ".jpeg", ".png", ".webp", ".bmp"}
AUDIO_TYPES = {".wav", ".mp3", ".m4a", ".aac", ".ogg", ".opus", ".flac", ".webm", ".mp4"}

runtime = Runtime(
    AVATARS,
    OUTPUTS,
    batch_size=int(os.environ.get("MUSETALK_BATCH_SIZE", 8)),
    max_height=int(os.environ.get("MUSETALK_MAX_HEIGHT", 720)),
    max_seconds=float(os.environ.get("MUSETALK_MAX_SECONDS", 60)),
    fps=int(os.environ.get("MUSETALK_FPS", 25)),
)
state: dict[str, Any] = {"ready": False, "error": None, "started": time.time()}
jobs: dict[str, dict] = {}
work: queue.Queue = queue.Queue(maxsize=QUEUE_SIZE)
app = FastAPI(title="MuseTalk lip-sync service", version="1.0",
              description="Local MuseTalk 1.5: avatars from a video or photo, lip-synced to any speech.")  # fmt: skip


# ---------------------------------------------------------------------- worker
def _load() -> None:
    try:
        runtime.load()
        state["ready"] = True
    except Exception as e:  # reported by /health
        state["error"] = f"{type(e).__name__}: {e}"
        traceback.print_exc()


def _worker() -> None:
    while True:
        job, fn = work.get()
        job.update(status="running", started=time.time())

        def progress(p: float, message: str, job=job) -> None:
            job.update(progress=round(p, 3), message=message)

        try:
            job["result"] = fn(progress)
            job.update(status="done", progress=1.0)
        except Exception as e:
            job.update(status="error", error=f"{type(e).__name__}: {e}")
            traceback.print_exc()
        finally:
            job["finished"] = time.time()
            job.pop("_cleanup", lambda: None)()
            _prune_outputs()


threading.Thread(target=_load, daemon=True).start()
threading.Thread(target=_worker, daemon=True).start()


def _prune_outputs() -> None:
    files = sorted((p for p in OUTPUTS.iterdir() if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in files[KEEP_OUTPUTS:]:
        old.unlink(missing_ok=True)


def _submit(kind: str, fn, cleanup=None) -> dict:
    if not state["ready"]:
        raise HTTPException(503, state["error"] or "the model is still loading; see /health")
    job = {"id": uuid.uuid4().hex[:12], "kind": kind, "status": "queued", "progress": 0.0, "message": "queued",
           "created": time.time()}  # fmt: skip
    if cleanup:
        job["_cleanup"] = cleanup
    try:
        work.put_nowait((job, fn))
    except queue.Full:
        raise HTTPException(429, "the queue is full; try again shortly", headers={"Retry-After": "10"})
    jobs[job["id"]] = job
    for old in sorted(jobs.values(), key=lambda j: j["created"])[:-500]:  # remember the last 500 jobs
        jobs.pop(old["id"], None)
    return job


def _public(job: dict) -> dict:
    out = {k: v for k, v in job.items() if not k.startswith("_")}
    if job.get("status") == "done" and isinstance(job.get("result"), dict) and job["result"].get("file"):
        out["result_url"] = f"/jobs/{job['id']}/result"
    return out


async def _wait(job: dict, timeout: float = 3600) -> None:
    import asyncio

    end = time.time() + timeout
    while job["status"] in ("queued", "running") and time.time() < end:
        await asyncio.sleep(0.25)


# ---------------------------------------------------------------------- inputs
async def _inputs(request: Request) -> tuple[dict, dict[str, Path], list[Path]]:
    """Fields and files from a multipart upload or a JSON body. JSON may name local files with *_path fields."""
    fields: dict[str, Any] = {}
    files: dict[str, Path] = {}
    temp: list[Path] = []
    if request.headers.get("content-type", "").startswith("multipart/form-data"):
        form = await request.form()
        for key, value in form.multi_items():
            if hasattr(value, "filename") and value.filename:
                suffix = Path(value.filename).suffix.lower()
                dest = UPLOADS / f"{uuid.uuid4().hex}{suffix}"
                with dest.open("wb") as f:
                    shutil.copyfileobj(value.file, f)
                files[key] = dest
                temp.append(dest)
            else:
                fields[key] = value
    else:
        try:
            fields = await request.json() if await request.body() else {}
        except ValueError:
            raise HTTPException(400, "send JSON or multipart/form-data")
    for key in list(fields):
        if key.endswith("_path") and fields[key]:
            p = Path(str(fields[key])).expanduser()
            if not p.is_file():
                raise HTTPException(400, f"{key}: no such file {p}")
            files[key[: -len("_path")]] = p
    return fields, files, temp


def _flag(fields: dict, name: str, request: Request, default: bool = False) -> bool:
    v = request.query_params.get(name, fields.get(name, default))
    return str(v).lower() in ("1", "true", "yes", "on")


def _options(fields: dict) -> Options:
    crop = fields.get("crop", "full")
    if isinstance(crop, str) and crop.startswith("["):
        crop = json.loads(crop)
    if isinstance(crop, str) and crop not in ("full", "bust", "face"):
        raise HTTPException(400, "crop is full, bust, face or [x, y, w, h]")
    fmt = str(fields.get("format", "mp4"))
    if fmt not in ("mp4", "webm"):
        raise HTTPException(400, "format is mp4 or webm")
    height = fields.get("height")
    return Options(crop=crop, height=int(height) if height not in (None, "") else None, format=fmt,
                   start_frame=int(fields.get("start_frame", 0) or 0), fps=int(fields.get("fps", runtime.fps)))  # fmt: skip


def _speech(fields: dict, files: dict[str, Path], temp: list[Path]) -> Path:
    """The audio to speak: an uploaded or local file, or text spoken by the TTS service."""
    if "audio" in files:
        if files["audio"].suffix.lower() not in AUDIO_TYPES:
            raise HTTPException(400, f"audio must be one of {sorted(AUDIO_TYPES)}")
        return files["audio"]
    text = str(fields.get("text", "")).strip()
    if not text:
        raise HTTPException(400, "give audio (file upload or audio_path) or text")
    body = {"input": text, "response_format": "wav"}
    for k in ("voice", "language", "seed", "speed"):
        if fields.get(k) not in (None, ""):
            body[k] = fields[k]
    try:
        r = httpx.post(TTS_URL, json=body, timeout=300, trust_env=False)
        r.raise_for_status()
    except httpx.HTTPError as e:
        raise HTTPException(502, f"text needs the TTS service at {TTS_URL}: {e}")
    dest = UPLOADS / f"{uuid.uuid4().hex}.wav"
    dest.write_bytes(r.content)
    temp.append(dest)
    return dest


def _cleanup(paths: list[Path]):
    return lambda: [p.unlink(missing_ok=True) for p in paths if p.parent == UPLOADS]


# ---------------------------------------------------------------------- routes
@app.get("/health")
def health() -> dict:
    gpu = None
    if torch.cuda.is_available():
        free, total = torch.cuda.mem_get_info()
        gpu = {"name": torch.cuda.get_device_name(0), "memory_used_mib": (total - free) // 2**20,
               "memory_total_mib": total // 2**20, "allocated_by_service_mib": torch.cuda.memory_allocated() // 2**20}  # fmt: skip
    return {"ready": state["ready"], "error": state["error"], "model": "MuseTalk 1.5", "device": str(runtime.device),
            "queue": work.qsize(), "running": sum(j["status"] == "running" for j in jobs.values()),
            "avatars": len(runtime.list_avatars()), "gpu": gpu, "tts_url": TTS_URL}  # fmt: skip


@app.get("/avatars")
def list_avatars() -> list[dict]:
    return runtime.list_avatars()


@app.get("/avatars/{avatar_id}")
def get_avatar(avatar_id: str) -> dict:
    try:
        return runtime.get_avatar(avatar_id)
    except KeyError as e:
        raise HTTPException(404, str(e))


@app.get("/avatars/{avatar_id}/preview.jpg")
def avatar_preview(avatar_id: str):
    get_avatar(avatar_id)
    return FileResponse(runtime.avatar_dir(avatar_id) / "preview.jpg", media_type="image/jpeg")


@app.delete("/avatars/{avatar_id}")
def delete_avatar(avatar_id: str) -> dict:
    try:
        runtime.delete_avatar(avatar_id)
    except KeyError as e:
        raise HTTPException(404, str(e))
    return {"deleted": avatar_id}


@app.post("/avatars")
async def create_avatar(request: Request):
    """Fields: avatar_id; video (upload) or video_path; optional max_seconds, bbox_shift. A photo works too."""
    fields, files, temp = await _inputs(request)
    avatar_id = str(fields.get("avatar_id", "")).strip().lower()
    if not ID.match(avatar_id):
        raise HTTPException(400, "avatar_id: lowercase letters, digits, - and _, up to 64")
    source = files.get("video") or files.get("image")
    if not source or source.suffix.lower() not in VIDEO_TYPES:
        raise HTTPException(400, f"give video (upload) or video_path, one of {sorted(VIDEO_TYPES)}")
    max_seconds = float(fields["max_seconds"]) if fields.get("max_seconds") else None
    shift = int(fields.get("bbox_shift", 0) or 0)
    job = _submit("prepare", lambda p: runtime.prepare(avatar_id, source, p, max_seconds, shift), _cleanup(temp))
    if _flag(fields, "wait", request):
        await _wait(job)
    return JSONResponse(_public(job), status_code=200 if job["status"] == "done" else 202)


@app.post("/avatars/{avatar_id}/speak")
async def speak(avatar_id: str, request: Request):
    """Fields: audio (upload) or audio_path, or text (+ voice, language) for the TTS service; crop, height, format,
    start_frame, fps. Returns a job; with wait=true the finished job, or the video itself with download=true."""
    get_avatar(avatar_id)
    fields, files, temp = await _inputs(request)
    opts = _options(fields)
    audio = _speech(fields, files, temp)
    out = OUTPUTS / f"{avatar_id}-{uuid.uuid4().hex[:10]}.{opts.format}"
    job = _submit("speak", lambda p: runtime.speak(avatar_id, audio, out, opts, p), _cleanup(temp))
    if _flag(fields, "wait", request) or _flag(fields, "download", request):
        await _wait(job)
        if _flag(fields, "download", request) and job["status"] == "done":
            return FileResponse(out, media_type=f"video/{opts.format}", filename=out.name)
    return JSONResponse(_public(job), status_code=200 if job["status"] == "done" else 202)


@app.post("/v1/lipsync")
async def lipsync(request: Request):
    """One call: video (or photo) + audio -> lip-synced video, returned as the file. The prepared avatar is cached by
    the source's content, so calling again with the same video skips preparation."""
    fields, files, temp = await _inputs(request)
    source = files.get("video") or files.get("image")
    if not source or source.suffix.lower() not in VIDEO_TYPES:
        raise HTTPException(400, "give video (upload) or video_path")
    opts = _options(fields)
    audio = _speech(fields, files, temp)
    h = hashlib.sha256()
    with source.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    avatar_id = f"auto-{h.hexdigest()[:16]}"
    out = OUTPUTS / f"{avatar_id}-{uuid.uuid4().hex[:10]}.{opts.format}"

    def run(progress):
        try:
            runtime.get_avatar(avatar_id)
        except KeyError:
            runtime.prepare(avatar_id, source, lambda p, m: progress(p * 0.5, m))
        return runtime.speak(avatar_id, audio, out, opts, lambda p, m: progress(0.5 + p * 0.5, m))

    job = _submit("lipsync", run, _cleanup(temp))
    if not _flag(fields, "wait", request, default=True):
        return JSONResponse(_public(job), status_code=202)
    await _wait(job)
    if job["status"] != "done":
        return JSONResponse(_public(job), status_code=500)
    return FileResponse(out, media_type=f"video/{opts.format}", filename=out.name)


@app.get("/jobs")
def list_jobs() -> list[dict]:
    return [_public(j) for j in sorted(jobs.values(), key=lambda j: j["created"], reverse=True)[:50]]


@app.get("/jobs/{job_id}")
def get_job(job_id: str) -> dict:
    if job_id not in jobs:
        raise HTTPException(404, "no such job")
    return _public(jobs[job_id])


@app.get("/jobs/{job_id}/result")
def job_result(job_id: str):
    job = get_job(job_id)
    if job["status"] != "done" or not job.get("result", {}).get("file"):
        raise HTTPException(409, f"job is {job['status']}")
    path = OUTPUTS / job["result"]["file"]
    if not path.is_file():
        raise HTTPException(410, "the video was removed; render it again")
    return FileResponse(path, media_type=f"video/{job['result']['format']}", filename=path.name)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("MUSETALK_PORT", 8766)), log_level="info")
