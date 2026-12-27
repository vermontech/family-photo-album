"""A copy of every video that Safari can play, in full quality: H.264 + AAC, starts at once. Originals are only read.
H.264 is copied bit for bit at any size. Older formats are encoded at their own size, close to lossless.

  python3 videos.py --root <photos> --app <app folder> --work <dir> --manifest ... --verify ...
Run after the photo pass: both read the same spinning drive. Safe to stop and run again.
Exit 3 = the drive went away. A copy made before "full" was logged was a shrunk one: it is made again under the same name.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import library as lib
from make_thumbs import check_places, known_hashes, need_video_tools, open_log, read_jsonl

ENCODE = ["-c:v", "libx264", "-crf", "14", "-preset", "veryfast", "-profile:v", "high"]  # the Mac's video chip is faster and looks worse


def video_path(app: Path, sha: str) -> Path:
    return app / "v" / sha[:2] / f"{sha[:16]}.mp4"


def probe(path: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
                         check=True, capture_output=True, timeout=90).stdout
    return json.loads(out)


def ffmpeg_args(info: dict) -> list[str]:
    """Copy the picture when it already is what Safari wants, else encode it at its own size."""
    v = next(s for s in info["streams"] if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic"))
    sound = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    interlaced = v.get("field_order", "progressive") not in ("progressive", "unknown")
    ready = v["codec_name"] == "h264" and v.get("pix_fmt") in ("yuv420p", "yuvj420p") and not interlaced
    args = ["-map", f"0:{v['index']}"]
    if ready:
        args += ["-c:v", "copy"]
    else:
        # pixels that are not square are stretched the way that adds, never the way that drops; even sides for the encoder
        shape = "scale=w='trunc(iw*max(1,sar)/2)*2':h='trunc(ih*max(1,1/sar)/2)*2':out_range=tv,setsar=1,format=yuv420p"
        if v.get("sample_aspect_ratio", "1:1") in ("1:1", "0:1", "N/A"):
            shape = "scale=w='trunc(iw/2)*2':h='trunc(ih/2)*2':out_range=tv,setsar=1,format=yuv420p"
        args += ["-vf", ("bwdif=deint=interlaced," if interlaced else "") + shape, "-color_range", "tv", *ENCODE]
    if sound:
        args += ["-map", f"0:{sound['index']}"]
        args += ["-c:a", "copy"] if sound["codec_name"] == "aac" else ["-c:a", "aac", "-b:a", "192k", "-ac", "2"]
    return [*args, "-movflags", "+faststart", "-map_metadata", "-1"]


def convert(src: Path, dest: Path, stage: Path) -> dict:
    """Made on this Mac's own disk, checked by reading it back, then moved into place."""
    made = stage / f"v-{dest.stem}.mp4"
    try:
        info = probe(src)
        want = float(info["format"].get("duration") or 0)
        args = ffmpeg_args(info)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-fflags", "+genpts", "-i", str(src), *args, str(made)],
                       check=True, capture_output=True, timeout=300 + want * 4)
        got = float(probe(made)["format"].get("duration") or 0)
        if got < 0.1:
            return {"error": "nothing playable in it"}
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_suffix(".part")
        part.write_bytes(made.read_bytes())
        os.replace(part, dest)
        return {"how": "copied" if "copy" in args[2:5] else "encoded", "seconds": round(got, 1),
                **({"short_by": round(want - got, 1)} if want - got > max(2, want * 0.03) else {})}
    except subprocess.CalledProcessError as e:
        return {"error": (e.stderr or b"").decode("utf-8", "replace").strip()[-200:] or "ffmpeg failed"}
    except (StopIteration, KeyError, ValueError, subprocess.TimeoutExpired) as e:
        return {"error": f"{type(e).__name__}: {str(e)[:160]}"}
    finally:
        made.unlink(missing_ok=True)


def finished(rows: list[dict]) -> set[str]:
    return {r["sha"] for r in rows if r.get("full")}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("root", "manifest", "verify", "app", "work"):
        ap.add_argument(f"--{name}", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    check_places(a.root, a.app, a.work)
    need_video_tools()
    stage = a.work / "stage"
    stage.mkdir(parents=True, exist_ok=True)
    opened = {r["sha"]: r.get("codec") for r in read_jsonl(a.work / "results.jsonl") if "seconds" in r}  # it opened, and it is a film
    log_path = a.work / "videos.jsonl"
    done = finished(read_jsonl(log_path)) if log_path.exists() else set()
    pictures, _, _ = lib.collapse(read_jsonl(a.manifest), known_hashes(a.verify, a.work))
    todo = [p for p in pictures if p.sha in opened and p.sha not in done]
    todo.sort(key=lambda p: (opened[p.sha] != "h264", lib.SHELF_ORDER.index(p.shelf), p.path))
    print(f"{len(todo)} videos, {sum(p.bytes for p in todo) / 1e9:.1f} GB to read", flush=True)
    bad = n = 0

    def one(p: lib.Picture) -> dict:
        try:
            return convert(a.root / p.path, video_path(a.app, p.sha), stage)
        except OSError as e:
            return {"error": str(e)}

    with open_log(log_path) as log, ThreadPoolExecutor(a.workers) as pool:
        jobs = {pool.submit(one, p): p for p in todo}
        for job in as_completed(jobs):
            r = job.result()
            if "error" in r and not a.root.exists():
                print("STOP: the drive went away", flush=True)
                pool.shutdown(cancel_futures=True)
                return 3
            n, bad = n + 1, bad + ("error" in r)
            log.write(json.dumps({"sha": jobs[job].sha, "full": True, **r}) + "\n")
            log.flush()
            if n % 25 == 0:
                print(f"{n}/{len(todo)} videos, {bad} not playable", flush=True)
    print(f"DONE {len(todo)} videos, {bad} not playable", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
