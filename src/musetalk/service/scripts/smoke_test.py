"""End-to-end check of a running MuseTalk service, using MuseTalk's own sample video and audio.

    ~/services/musetalk/test.sh            # health, prepare the sample avatar, speak, one-shot lipsync, cleanup

Writes the videos and a timing report to run/test/. Exits non-zero on any failure.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "engine" / "MuseTalk" / "data"
OUT = ROOT / "run" / "test"
URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8766"


def probe(path: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration",
                          "-of", "json", str(path)], capture_output=True, text=True, check=True)  # fmt: skip
    return json.loads(out.stdout)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    report: dict = {}
    with httpx.Client(base_url=URL, timeout=1800, trust_env=False) as c:
        h = c.get("/health").json()
        assert h["ready"], h
        report["health"] = h

        t = time.time()
        r = c.post("/avatars?wait=true", json={"avatar_id": "sample-yongen", "video_path": str(SAMPLES / "video" / "yongen.mp4"),
                                                "max_seconds": 10})  # fmt: skip
        job = r.json()
        assert job["status"] == "done", job
        report["prepare"] = {"seconds": round(time.time() - t, 1), "avatar": job["result"]}

        for crop in ("full", "bust"):
            t = time.time()
            r = c.post("/avatars/sample-yongen/speak?wait=true",
                       json={"audio_path": str(SAMPLES / "audio" / "eng.wav"), "crop": crop, "height": 480})  # fmt: skip
            job = r.json()
            assert job["status"] == "done", job
            video = OUT / f"speak-{crop}.mp4"
            video.write_bytes(c.get(job["result_url"]).content)
            info = probe(video)
            assert {s["codec_type"] for s in info["streams"]} == {"video", "audio"}, info
            report[f"speak_{crop}"] = {"wall_seconds": round(time.time() - t, 1), **job["result"]}

        t = time.time()
        with (SAMPLES / "video" / "sun.mp4").open("rb") as v, (SAMPLES / "audio" / "yongen.wav").open("rb") as a:
            r = c.post("/v1/lipsync", files={"video": ("sun.mp4", v, "video/mp4"), "audio": ("yongen.wav", a, "audio/wav")},
                       data={"crop": "face", "height": "360", "format": "webm"})  # fmt: skip
        assert r.status_code == 200 and r.headers["content-type"].startswith("video/webm"), r.text[:300]
        (OUT / "lipsync-face.webm").write_bytes(r.content)
        report["lipsync_oneshot"] = {"wall_seconds": round(time.time() - t, 1), "bytes": len(r.content)}

        assert any(a["id"] == "sample-yongen" for a in c.get("/avatars").json())
        report["health_after"] = c.get("/health").json()
    (OUT / "report.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))
    print(f"OK: videos and report in {OUT}")


if __name__ == "__main__":
    main()
