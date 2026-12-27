"""The one pass over the photos: each picture is read once -> checksum check, camera date, thumbnail, screen-size copy.

  python3 make_thumbs.py --root <photos> --manifest <manifest.jsonl> --verify <verify.jsonl> --app <app folder> --work <dir>

Files the drive copy already checksummed are grouped before reading, so each picture is read once. The
others are hashed from that same single read (work/hashes.jsonl) and exact copies are skipped after it.

Originals are only ever opened for reading. Safe to stop and run again: finished files are skipped.
Exit 3 = the drive went away or stopped answering; nothing is retried against a dead mount.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageFile, ImageOps

import library as lib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings  # noqa: E402

THUMB, PREVIEW = 720, 2560  # sharp on a 27 inch 5K screen
READ_DEADLINE = 90  # seconds without an answer from the drive
HOME_TZ = settings.TIMEZONE
NEVER_WRITE = settings.NEVER_WRITE
Image.MAX_IMAGE_PIXELS = 400_000_000


def read_jsonl(path: Path) -> list[dict]:
    """A run that was killed can leave half a line; that file is simply done again."""
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out


def out_path(app: Path, size: str, sha: str) -> Path:
    return app / size / sha[:2] / f"{sha[:16]}.jpg"


def save_jpeg(im: Image.Image, side: int, quality: int, dest: Path) -> None:
    copy = im.copy()
    copy.thumbnail((side, side), Image.LANCZOS)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(".part")
    copy.save(part, "JPEG", quality=quality, optimize=True, progressive=side > 1000)
    os.replace(part, dest)


def look_hash(im: Image.Image) -> str:
    """64-bit difference hash, kept so near-copies can be found later without reading the drive again."""
    px = list(im.convert("L").resize((9, 8), Image.BOX).tobytes())
    bits = "".join("1" if px[r * 9 + c] > px[r * 9 + c + 1] else "0" for r in range(8) for c in range(8))
    return f"{int(bits, 2):016x}"


def tone(im: Image.Image) -> str:
    """Average colour: the tile shows it until the picture arrives, so a fast scroll is never a wall of blanks."""
    return "%02x%02x%02x" % im.resize((1, 1), Image.BOX).getpixel((0, 0))


def camera_name(exif: Image.Exif) -> str:
    make, model = (str(exif.get(t) or "").replace("\x00", " ").strip() for t in (0x010F, 0x0110))
    brand = make.split(" ")[0].title() if make else ""
    return model if model.lower().startswith(brand.lower()) else f"{brand} {model}".strip()


def gps_point(exif: Image.Exif) -> list[float] | None:
    try:
        g = exif.get_ifd(0x8825)
        lat, lon = (sum(float(v) / 60 ** k for k, v in enumerate(g[t])) for t in (2, 4))
        lat, lon = -lat if g.get(1) == "S" else lat, -lon if g.get(3) == "W" else lon
    except Exception:  # half-written GPS blocks are common; no place is a normal answer
        return None
    ok = (lat or lon) and abs(lat) <= 90 and abs(lon) <= 180
    return [round(lat, 4), round(lon, 4)] if ok else None


def is_film(head: bytes) -> bool:
    """A phone app saved some clips as IMG_9000.JPG. The first bytes say what a file is, its name does not."""
    return head[4:8] == b"ftyp" and head[8:12] in (b"qt  ", b"isom", b"iso2", b"mp41", b"mp42", b"avc1", b"M4V ", b"3gp4", b"3gp5")


def is_jpeg(path: Path) -> bool:
    """A phone also saved photos as IMG_0020.MOV."""
    with path.open("rb") as f:
        return f.read(3) == b"\xff\xd8\xff"


def open_any(data: bytes, ext: str) -> Image.Image:
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
        return im
    except Exception as e:
        if data[:2] == b"\xff\xd8" and "truncated" in str(e):  # the end of a jpeg is missing: show the part that is there
            ImageFile.LOAD_TRUNCATED_IMAGES = True
            try:
                im = Image.open(io.BytesIO(data))
                im.load()
                return im
            finally:
                ImageFile.LOAD_TRUNCATED_IMAGES = False
        if ext not in ("heic", "heif", "tif", "tiff"):
            raise
    with tempfile.TemporaryDirectory() as td:  # the Mac's own decoder, on a temp copy
        src, dst = Path(td) / f"a.{ext}", Path(td) / "a.jpg"
        src.write_bytes(data)
        subprocess.run(["/usr/bin/sips", "-s", "format", "jpeg", str(src), "--out", str(dst)],
                       check=True, capture_output=True, timeout=60)
        im = Image.open(dst)
        im.load()
        return im


def photo_job(data: bytes, ext: str, sha: str, app: str) -> dict:
    """Runs in a worker process. Never raises: a picture that will not open is a result, not a crash."""
    try:
        if hashlib.sha256(data).hexdigest() != sha:
            return {"sha": sha, "error": "bytes do not match the checksum"}
        im = open_any(data, ext)
        exif = im.getexif()
        stamps = exif.get_ifd(0x8769)
        taken = stamps.get(0x9003) or stamps.get(0x9004)  # taken, else digitized (scans carry only that)
        camera, gps = camera_name(exif), gps_point(exif)
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            flat = Image.new("RGB", im.size, (255, 255, 255))
            flat.paste(im, mask=im.getchannel("A"))
            im = flat
        elif im.mode != "RGB":
            im = im.convert("RGB")
        save_jpeg(im, PREVIEW, 84, out_path(Path(app), "p", sha))
        save_jpeg(im, THUMB, 78, out_path(Path(app), "t", sha))
        return {"sha": sha, "w": im.width, "h": im.height, "look": look_hash(im), "tone": tone(im), "camera": camera, "gps": gps,
                "exif": taken.decode("ascii", "ignore") if isinstance(taken, bytes) else taken}
    except OSError as e:
        gone = e.errno is not None or not Path(app).parent.exists()  # an errno is the disk talking; a bad picture has none
        return {"sha": sha, "retry": True} if gone else {"sha": sha, "error": f"{type(e).__name__}: {str(e)[:160]}"}
    except Exception as e:
        return {"sha": sha, "error": f"{type(e).__name__}: {str(e)[:160]}"}


MOST_A_PHOTO_WEIGHS = 500_000_000


def need_video_tools() -> None:
    """A broken ffmpeg looks exactly like a folder of damaged videos ; ask it first."""
    for tool in ("ffprobe", "ffmpeg"):
        try:
            subprocess.run([tool, "-version"], check=True, capture_output=True, timeout=30)
        except (OSError, subprocess.SubprocessError) as e:
            sys.exit(f"REFUSING: {tool} does not run on this Mac, so no video can be judged: {e}")


def video_date(raw: str | None) -> str | None:
    """The camera's own date. One that cannot be read costs the date, never the video (an old camera wrote '2009-02-16/ 05:05  ')."""
    try:
        when = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return (when.astimezone(HOME_TZ) if raw.endswith("Z") else when).strftime("%Y:%m:%d %H:%M:%S")
    except (AttributeError, ValueError):
        pass
    found = re.match(r"\s*(\d{4})[-:/](\d\d)[-:/](\d\d)[/T ]+(\d\d):(\d\d)(?::(\d\d))?\s*$", raw or "")
    try:
        return datetime(*(int(n or 0) for n in found.groups())).strftime("%Y:%m:%d %H:%M:%S") if found else None
    except ValueError:
        return None


def video_job(src: str, sha: str, app: str) -> dict:
    """One still frame plus length and date. The video itself stays where it is."""
    try:
        probe = json.loads(subprocess.run(
            ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", src],
            check=True, capture_output=True, timeout=READ_DEADLINE).stdout)
        tags = {k.lower(): v for k, v in probe["format"].get("tags", {}).items()}
        raw = tags.get("com.apple.quicktime.creationdate") or tags.get("creation_time")
        taken = video_date(raw)
        length = float(probe["format"].get("duration", 0) or 0)
        frame = subprocess.run(
            ["ffmpeg", "-v", "error", "-ss", f"{min(1.0, length / 3):.2f}", "-i", src, "-frames:v", "1",
             "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", "3", "-"],
            check=True, capture_output=True, timeout=READ_DEADLINE).stdout
        im = Image.open(io.BytesIO(frame)).convert("RGB")
        save_jpeg(im, PREVIEW, 84, out_path(Path(app), "p", sha))
        save_jpeg(im, THUMB, 78, out_path(Path(app), "t", sha))
        codec = next((s.get("codec_name") for s in probe["streams"] if s.get("codec_type") == "video"), None)
        return {"sha": sha, "w": im.width, "h": im.height, "exif": taken, "seconds": round(length), "codec": codec,
                "tone": tone(im)}
    except Exception as e:
        return {"sha": sha, "error": f"{type(e).__name__}: {str(e)[:160]}"}


def read_with_deadline(path: Path) -> bytes:
    """A read against a dead mount can hang forever; give it a deadline and leave."""
    box: dict = {}

    def go() -> None:
        try:
            box["data"] = path.read_bytes()
        except OSError as e:
            box["err"] = e

    t = threading.Thread(target=go, daemon=True)
    t.start()
    t.join(READ_DEADLINE)
    if t.is_alive():
        print(f"STOP: no answer from the drive in {READ_DEADLINE}s: {path}", flush=True)
        os._exit(3)
    if "err" in box:
        raise box["err"]
    return box["data"]


def hash_file(path: Path) -> str:
    """A video is too big to hold in memory; same deadline, counted per piece."""
    h, beat = hashlib.sha256(), [time.monotonic()]
    finished = threading.Event()

    def watch() -> None:
        while not finished.wait(5):
            if time.monotonic() - beat[0] > READ_DEADLINE:
                print(f"STOP: no answer from the drive in {READ_DEADLINE}s: {path}", flush=True)
                os._exit(3)

    threading.Thread(target=watch, daemon=True).start()
    try:
        with open(path, "rb") as f:
            while piece := f.read(4 << 20):
                h.update(piece)
                beat[0] = time.monotonic()
    finally:
        finished.set()
    return h.hexdigest()


def known_hashes(verify: Path, work: Path) -> dict[str, str]:
    """verify: optional, the checksums a drive-copy tool already made: {"path", "ok", "dst": {"sha"}}."""
    known = {r["path"]: r["dst"]["sha"] for r in read_jsonl(verify) if r.get("ok")} if verify.exists() else {}
    if (work / "hashes.jsonl").exists():
        known.update({r["path"]: r["sha"] for r in read_jsonl(work / "hashes.jsonl")})
    return known


def flush(ready: list[dict], stage: Path, app: Path, log: io.TextIOWrapper) -> None:
    """Move finished pictures from the Mac's own disk to the app folder in one go, then record them.

    The photos and the app folder share one spinning drive. Writing each small file as it was made kept the head
    jumping (3 pictures a second); reading in a row and writing in batches does not. Thumbnails also stay in the
    stage, for the subject pass. A picture is recorded only once its files are in place.
    """
    for size in "tp":
        for r in sorted((r for r in ready if "error" not in r), key=lambda r: r["sha"]):
            src, dest = out_path(stage, size, r["sha"]), out_path(app, size, r["sha"])
            dest.parent.mkdir(parents=True, exist_ok=True)
            part = dest.with_suffix(".part")
            shutil.copyfile(src, part)
            os.replace(part, dest)
            if size == "p":
                src.unlink()
    for r in ready:
        log.write(json.dumps(r) + "\n")
    ready.clear()


def reading_order(pictures: list[lib.Picture], left_out: list[dict], row_at: dict[str, dict], done: set[str]) -> list[tuple]:
    """(path, kind, ext, sha or None), what people see first: library photos, library videos, then the other shelves."""
    todo = [(p.path, p.kind, p.ext, p.sha) for p in pictures if p.sha not in done]
    todo += [(x["path"], row_at[x["path"]]["kind"], row_at[x["path"]]["ext"].lower(), None)
             for x in left_out if x["why"] == "no checksum yet"]
    return sorted(todo, key=lambda t: (lib.SHELF_ORDER.index(lib.shelf_for(t[0])[0]), t[1] == "video", t[0]))


def open_log(path: Path) -> io.TextIOWrapper:
    """Append, a line at a time. A killed run can leave half a line; close it so the next record is not glued to it."""
    torn = path.exists() and path.stat().st_size and path.read_bytes()[-1:] != b"\n"
    f = open(path, "a", encoding="utf-8", buffering=1)
    if torn:
        f.write("\n")
    return f


def check_places(root: Path, app: Path, work: Path) -> None:
    for p in (app, work):
        if NEVER_WRITE and str(p.resolve()).startswith(NEVER_WRITE):
            sys.exit(f"REFUSING: never write to {p}")
        if p.resolve() == root.resolve() or root.resolve() in p.resolve().parents:
            sys.exit(f"REFUSING: {p} is inside the photos. The app sits next to them.")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("root", "manifest", "verify", "app", "work"):
        ap.add_argument(f"--{name}", type=Path, required=True)
    ap.add_argument("--mbps", type=float, default=0, help="read no faster than this many MB a second (0 = no limit)")
    ap.add_argument("--workers", type=int, default=max(2, (os.cpu_count() or 4) - 2))
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--batch", type=int, default=400, help="pictures held on this Mac's disk between writes")
    a = ap.parse_args()
    check_places(a.root, a.app, a.work)
    need_video_tools()
    stage = a.work / "stage"
    a.work.mkdir(parents=True, exist_ok=True)
    rows = read_jsonl(a.manifest)
    sha_of = known_hashes(a.verify, a.work)
    pictures, _, left_out = lib.collapse(rows, sha_of)
    row_at = {r["path"]: r for r in rows}
    results = a.work / "results.jsonl"
    done = {r["sha"] for r in read_jsonl(results)} if results.exists() else set()
    todo = reading_order(pictures, left_out, row_at, done)
    todo = todo[:a.limit] if a.limit else todo
    print(f"{len(done)} pictures done before, {len(todo)} files to read", flush=True)
    started, read_bytes, n, bad, streak = time.monotonic(), 0, 0, 0, 0
    with open_log(results) as log, open_log(a.work / "hashes.jsonl") as hashes, \
            ProcessPoolExecutor(a.workers) as pool:
        running: set = set()
        ready: list[dict] = []

        def drain(block_at: int) -> None:
            nonlocal bad
            while len(running) > block_at:
                finished, _ = wait(running, return_when=FIRST_COMPLETED)
                for f in finished:
                    running.discard(f)
                    r = f.result()
                    if r.get("retry") or not a.root.exists():
                        continue  # the drive left mid-picture: not a verdict about the picture
                    ready.append(r)
                    bad += "error" in r
            if len(ready) >= (a.batch if block_at else 1) and a.root.exists():
                try:
                    flush(ready, stage, a.app, log)
                except OSError as e:  # nothing of this batch is recorded, so the next run makes it again
                    print(f"STOP: could not write to the app folder: {e}", flush=True)
                    sys.exit(3)

        def stop(why: str) -> int:
            print(f"STOP: {why}", flush=True)
            drain(0)
            return 3

        for path, kind, ext, sha in todo:
            src = a.root / path
            if kind == "photo" and row_at[path]["bytes"] > MOST_A_PHOTO_WEIGHS:  # a damaged file can claim gigabytes and fill this Mac's memory
                n, bad = n + 1, bad + 1
                if sha:
                    ready.append({"sha": sha, "error": f"{row_at[path]['bytes'] / 1e9:.1f} GB is not a photo"})
                continue
            try:
                if kind == "video" and row_at[path]["bytes"] < MOST_A_PHOTO_WEIGHS and is_jpeg(src):
                    kind = "photo"
                data = read_with_deadline(src) if kind == "photo" else None
                if sha is None:
                    sha = hashlib.sha256(data).hexdigest() if data is not None else hash_file(src)
                    hashes.write(json.dumps({"path": path, "sha": sha}) + "\n")
                streak = 0
            except OSError as e:
                streak += 1
                print(f"cannot read {path}: {e}", flush=True)
                if not a.root.exists() or streak >= 5:
                    return stop("the drive is not answering. Nothing was written for these files.")
                continue
            n += 1
            read_bytes += row_at[path]["bytes"]
            if sha not in done:
                done.add(sha)
                running.add(pool.submit(video_job, str(src), sha, str(stage)) if kind == "video" or is_film(data[:12])
                            else pool.submit(photo_job, data, ext, sha, str(stage)))
            if a.mbps:
                ahead = read_bytes / (a.mbps * 1e6) - (time.monotonic() - started)
                if ahead > 0:
                    time.sleep(ahead)
            drain(a.workers * 2)
            if n % 500 == 0:
                log.flush()
                hashes.flush()
                print(f"{n}/{len(todo)} files, would not open {bad}, read {read_bytes / 1e9:.1f} GB, "
                      f"{(time.monotonic() - started) / 60:.0f} min", flush=True)
        drain(0)
    print(f"DONE {n} files, {bad} would not open, {(time.monotonic() - started) / 60:.1f} min", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
