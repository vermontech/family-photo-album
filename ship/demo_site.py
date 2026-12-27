"""A made-up library, run through the real pipeline: drawn pictures that say STAND-IN on them, invented names. For tests,
for screenshots anyone may see, and for a first look at the app.

  python3 demo_site.py <folder> [how many]     writes originals/, work/, config.toml, edits.json and "Family Photos/"

Real here: scan, thumbnails, videos, dates, catalogue, viewer. Written by hand here, because drawings have no faces to find:
who is in which picture, the subjects and the scores. A folder that is there already is only replaced when it is a demo.
"""
from __future__ import annotations

import datetime
import json
import math
import os
import random
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
TONES = ["3f6f8f", "8f6a3f", "4f7f55", "7a4f7f", "9a5a4a", "4a8a8a", "6a6f9a", "8a8a4a"]
NAMES = {"p1": "Ida", "p2": "Ned", "p3": "Carol", "p4": "Walt"}
MARK = "MADE BY demo_site.py"
KINDS = [("MOV", ("-pix_fmt", "yuv420p")), ("avi", ("-c:v", "mjpeg")), ("wmv", ("-c:v", "wmv2"))]


def shade(tone: str, by: float) -> tuple[int, ...]:
    return tuple(max(0, min(255, int(int(tone[k:k + 2], 16) * by))) for k in (0, 2, 4))


def label(im: Image.Image, words: str, size: int, top: float) -> None:
    pen, font = ImageDraw.Draw(im), ImageFont.load_default(size)
    left, _, right, _ = pen.textbbox((0, 0), words, font=font)
    pen.text(((im.width - right + left) / 2, im.height * top), words, font=font, fill="white", stroke_width=max(1, size // 14), stroke_fill="#1d2a34")


def scene(n: int, tone: str, words: str) -> Image.Image:
    """Sky, sun, two hills, water: different for every n."""
    w, h = 1600, 900
    im = Image.linear_gradient("L").resize((w, h))
    im = Image.composite(Image.new("RGB", (w, h), shade(tone, 1.7)), Image.new("RGB", (w, h), shade(tone, 1.0)), im)
    pen, sun = ImageDraw.Draw(im), 160 + n * 211 % 1280
    pen.ellipse((sun - 80, 110 + n * 37 % 160, sun + 80, 270 + n * 37 % 160), fill="#ffe6a3")
    for depth, dark in ((0, 0.75), (1, 0.55)):
        line = [(x, 520 + 90 * depth + 70 * math.sin(x / (170 + 23 * (n % 7)) + n * 1.7 + depth * 2)) for x in range(0, w + 20, 20)]
        pen.polygon([(0, h), *line, (w, h)], fill=shade(tone, dark))
    pen.rectangle((0, 770, w, h), fill=shade(tone, 0.4))
    label(im, "STAND-IN", 110, 0.36)
    label(im, words, 60, 0.53)
    return im


def head(tone: str, letter: str) -> Image.Image:
    """A plain head and shoulders. Nobody."""
    im = Image.new("RGB", (480, 480), shade(tone, 1.2))
    pen = ImageDraw.Draw(im)
    pen.ellipse((60, 330, 420, 700), fill=shade(tone, 0.55))
    pen.ellipse((140, 90, 340, 340), fill="#e9d9c4")
    label(im, letter, 120, 0.28)
    label(im, "STAND-IN", 56, 0.78)
    return im


def film(out: Path, still: Path, when: str, *codec: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", str(still), "-t", "2", "-vf", "scale=640:360", *codec,
                    "-metadata", f"creation_time={when}", str(out)], check=True, timeout=60)


def originals(folder: Path, count: int) -> None:
    folder.mkdir(parents=True)
    still = folder / "still.png"
    for n in range(count):
        video, words = n % 4 == 1, f"{'Video' if n % 4 == 1 else 'Photo'} {n + 1}"
        year, month, day = 2008 + n // 6, 3 + n % 6, 5 + n % 20
        im = scene(n, TONES[n % 8], words)
        clock = f"{year}:{month:02d}:{day:02d} 14:15:00"
        scan, texted = not video and n % 5 in (2, 3), not video and n % 10 == 4
        place = folder / ("Lake house" if n % 5 == 0 else "Scans" if scan else "From phone" if texted else "Family")
        place.mkdir(exist_ok=True)
        if video:
            ext, codec = KINDS[n // 4 % 3]
            im.save(still)
            out = place / f"IMG_{1000 + n}.{ext}"
            film(out, still, f"{year}-{month:02d}-{day:02d}T18:15:00Z", *codec)
        else:
            out, exif = place / f"IMG_{1000 + n}.JPG", Image.Exif()
            if not (scan or texted):
                exif[0x0110] = "Stand-in Camera"
                exif.get_ifd(0x8769)[0x9003] = clock
            im.save(out, quality=88, exif=exif)
        at = datetime.datetime(year, month, day, 14, 15).timestamp()
        os.utime(out, (at, at))
    still.unlink(missing_ok=True)


def by_hand(work: Path, app: Path) -> None:
    """What the faces and subject passes would have written."""
    rows = [json.loads(x) for x in (work / "hashes.jsonl").read_text().splitlines()]
    shas = {int("".join(c for c in r["path"].rsplit("/", 1)[-1] if c.isdigit())) - 1000: r["sha"] for r in rows}
    people = [{"id": f"p{k}", "shas": [shas[n] for n in shas if random.Random(100 * k + n).random() < 0.5 - k / 20 or n % 12 == k]}
              | ({"name": NAMES[f"p{k}"]} if f"p{k}" in NAMES else {}) for k in range(1, 9)]
    for name, data in (("people", {"people": people}), ("scores", {s: 70 for s in shas.values()}),
                       ("subjects", {"subjects": [{"id": "lake", "name": "Lake", "shas": [shas[n] for n in shas if n % 3 == 0]}]})):
        (work / f"{name}.json").write_text(json.dumps(data))
    (app / "f").mkdir(exist_ok=True)
    for k in range(1, 9):
        head(TONES[k - 1], NAMES.get(f"p{k}", "?")[0]).save(app / f"f/p{k}.jpg")


def build(root: Path, count: int = 48) -> Path:
    if root.exists() and any(root.iterdir()):
        if not (root / MARK).exists():
            sys.exit(f"STOP: {root} is not empty and not a demo.")
        shutil.rmtree(root)
    root.mkdir(parents=True, exist_ok=True)
    (root / MARK).touch()
    originals(root / "originals", count)
    (root / "config.toml").write_text(f'[library]\nphotos = "{root / "originals"}"\nwork = "{root / "work"}"\nsite = "{root / "Family Photos"}"\ntimezone = "America/New_York"\n')
    env = os.environ | {"FAMILY_ALBUM_CONFIG": str(root / "config.toml")}

    def album(step: str) -> None:
        done = subprocess.run([sys.executable, str(ROOT / "album.py"), step], env=env, capture_output=True, text=True, timeout=300)
        if done.returncode:
            sys.exit(done.stdout[-2000:] + done.stderr[-2000:])

    for step in ("scan", "thumbs", "videos", "dates"):
        album(step)
    by_hand(root / "work", root / "Family Photos/app")
    album("build")
    (root / "edits.json").write_text(json.dumps({"names": NAMES, "asked": [f"p{k}" for k in range(1, 9)], "walked": True}))
    return root / "Family Photos"


if __name__ == "__main__":
    site = build(Path(sys.argv[1]).resolve(), int(sys.argv[2]) if len(sys.argv) > 2 else 48)
    print(f"Open this: {site / 'Family Photos.html'}")
