"""Prepare and publish the local voice-avatar LatentSync batches."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

SPEAKERS = {
    "anand": ("anand/anand.mp4", 864, 486),
    "ankor": ("ankor/ankor.mp4", 960, 720),
    "ankor2": ("ankor1/ankor2.mp4", 960, 720),
    "carlton": ("carlton/carlton.png", 540, 720),
    "jk": ("jk/jk.mp4", 864, 648),
    "rajkumar": ("rajkumar/rajkumar.mp4", 540, 720),
    "trump": ("trump/trump.mp4", 1056, 594),
}
THEMES = ("environment", "motivation")
ROOT = Path(__file__).resolve().parents[1]


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", *args], check=True)


def prepare(workspace, state):
    for folder in ("inputs", "rendered", "layout/native", "layout/exports"):
        (state / folder).mkdir(parents=True, exist_ok=True)
    jobs, sources = [], {}
    for name, (relative, width, height) in SPEAKERS.items():
        source = workspace / "clip" / relative
        prepared = state / "inputs" / f"{name}.mp4"
        still = source.suffix == ".png"
        if not prepared.exists():
            ffmpeg(
                "-y", *(["-framerate", "25"] if still else []), "-i", source,
                "-vf", f"fps=25,scale={width}:{height}:flags=lanczos,setsar=1",
                *(["-frames:v", "1"] if still else []), "-an", "-c:v", "libx264",
                "-preset", "fast", "-crf", "16", "-pix_fmt", "yuv420p", prepared,
            )
        sources[str(source)] = checksum(source)
        for theme in THEMES:
            original = workspace / f"{theme}-videos" / f"{name}-{theme}.mp4"
            narration = original.with_suffix(".wav")
            sources[str(narration)] = checksum(narration)
            sources[str(original)] = checksum(original)
            jobs.append({
                "name": name, "theme": theme, "video": str(prepared),
                "audio": str(narration), "reference_mp4": str(original),
                "output": str(state / "rendered" / original.name), "seconds": 30,
            })
    background = workspace / "clip" / "motivation-image.png"
    sources[str(background)] = checksum(background)
    script = workspace / "motivation-videos" / "motivation-script.md"
    sources[str(script)] = checksum(script)
    (state / "sources.json").write_text(json.dumps(sources, indent=2))
    (state / "batch.json").write_text(json.dumps(jobs, indent=2))
    sample = jobs[0].copy()
    sample_audio = state / "inputs" / "smoke.wav"
    ffmpeg("-y", "-i", sample["audio"], "-t", "1.92", "-c:a", "pcm_s16le", sample_audio)
    sample.update(audio=str(sample_audio), output=str(state / "smoke.mp4"), seconds=1.92)
    (state / "smoke.json").write_text(json.dumps([sample], indent=2))
    print(f"Prepared seven source visuals and {len(jobs)} job entries at {state}", flush=True)


def read_media(path):
    return json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration:stream=codec_type,width,height,nb_frames,avg_frame_rate",
        "-of", "json", path,
    ]))


def audio_packets(path):
    return subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "a:0", "-show_packets",
        "-show_entries", "packet=pts,duration,flags,size,data_hash",
        "-show_data_hash", "sha256", "-of", "compact", path,
    ])


def check_render(path, theme, original):
    info = read_media(path)
    tracks = {stream["codec_type"]: stream for stream in info["streams"]}
    video = tracks["video"]
    if (
        set(tracks) != {"video", "audio"}
        or video.get("nb_frames") != "750" or video["avg_frame_rate"] != "25/1"
        or abs(float(info["format"]["duration"]) - 30) > .04
        or audio_packets(path) != audio_packets(original)
        or (theme == "motivation" and (video["width"], video["height"]) != (990, 1238))
    ):
        raise ValueError(f"Invalid final media {path}: {info}")
    ffmpeg("-xerror", "-i", path, "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-")


def publish(workspace, state):
    sources = json.loads((state / "sources.json").read_text())
    jobs = json.loads((state / "batch.json").read_text())
    for raw, digest in sources.items():
        if checksum(Path(raw)) != digest:
            raise ValueError(f"Source changed during rendering: {raw}")
    for theme in THEMES:
        (workspace / f"{theme}-videos-2").mkdir(exist_ok=True)

    for job in jobs:
        theme, name = job["theme"], job["name"]
        original = Path(job["reference_mp4"])
        raw = Path(job["output"])
        output = workspace / f"{theme}-videos-2" / original.name
        wav_out = output.with_suffix(".wav")
        if output.exists() and wav_out.exists():
            check_render(output, theme, original)
            if checksum(wav_out) != checksum(Path(job["audio"])):
                raise ValueError(f"Existing exported WAV differs: {wav_out}")
            continue
        if not raw.is_file():
            continue
        with tempfile.TemporaryDirectory(prefix=".latentsync-export-", dir=output.parent) as directory:
            staging = Path(directory)
            muxed = staging / output.name
            ffmpeg(
                "-y", "-i", raw, "-i", original, "-map", "0:v:0", "-map", "1:a:0", "-c", "copy",
                "-movflags", "+faststart", muxed,
            )
            if theme == "motivation":
                layout = state / "layout"
                shutil.copyfile(muxed, layout / "native" / muxed.name)
                subprocess.run([
                    sys.executable, ROOT / "local/motivation_layout.py", layout, "render", name,
                ], cwd=workspace, check=True)
                shutil.copyfile(layout / "exports" / muxed.name, muxed)
            check_render(muxed, theme, original)
            audio_copy = staging / wav_out.name
            shutil.copyfile(job["audio"], audio_copy)
            if wav_out.exists():
                if checksum(audio_copy) != checksum(wav_out):
                    raise ValueError(f"Refusing to replace different WAV: {wav_out}")
            else:
                os.link(audio_copy, wav_out)
            if output.exists():
                check_render(output, theme, original)
            else:
                os.link(muxed, output)
        print(f"Published {output}", flush=True)

    script = workspace / "motivation-videos" / "motivation-script.md"
    copy = workspace / "motivation-videos-2" / script.name
    if not copy.exists():
        shutil.copyfile(script, copy)
    total = sum((workspace / f"{theme}-videos-2" / f"{name}-{theme}.mp4").is_file()
                for theme in THEMES for name in SPEAKERS)
    print(f"Published {total} of {len(jobs)} requested videos", flush=True)
    return total == len(jobs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["prepare", "publish", "publish-ready"])
    parser.add_argument("workspace", type=Path)
    parser.add_argument("state", type=Path)
    args = parser.parse_args()
    if args.mode == "prepare":
        prepare(args.workspace.resolve(), args.state.resolve())
    else:
        complete = publish(args.workspace.resolve(), args.state.resolve())
        sys.exit(0 if complete or args.mode == "publish-ready" else 1)
