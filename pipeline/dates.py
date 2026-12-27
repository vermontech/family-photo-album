"""Which pictures have no date to trust, and where they go instead of a year.

  "old"      a scan, or a print photographed without a camera date: the file knows the day it was scanned, not the day it was taken
  "unknown"  the only date is the file's own (texted, downloaded, copied)
  ""         a camera date, a day in the file name, or a folder that says when

  python3 dates.py --tags    read the raw tags from the originals (headers only) into WORK/date_tags.tsv
  python3 dates.py --doors   write WORK/undated.json {picture id: door}, counts to the screen

"Looks like a print" (ml/old_prints.py) is only asked when there is no
camera date: kitchens and tractors with a perfectly good date look old too. Nothing is re-dated: `when` stays as it was.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path

import library as lib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings  # noqa: E402

WORK = settings.WORK
LOOKS_OLD = 0.03  # above it: most known scans, and hardly any picture a camera dated
DEVICE = re.compile(r"scanjet|pakon|fastfoto|epson|scansnap|canoscan|scanner|kiosk", re.I)
NAMED = re.compile(r"fastfoto|(?<![a-z])scan(s|ned)?(?![a-z])", re.I)
COLUMNS = ("taken", "digitized", "changed", "make", "model", "software", "dpi")


def door(tags: dict, paths: list[str], looks: float, trip: bool, now: datetime) -> str:
    """tags: taken, device. A "digitized" date alone proves nothing.
    looks: how much like an old print. trip: the folder's other pictures have camera dates."""
    if DEVICE.search(tags.get("device", "")) or any(NAMED.search(p) for p in paths):
        return "old"
    if lib.parse_exif_date(tags.get("taken"), now):
        return ""
    if any(lib.written_day(p.rsplit("/", 1)[-1].rsplit(".", 1)[0], now) for p in paths):
        return ""
    if looks > LOOKS_OLD:
        return "old"
    folders = [f for p in paths for f in p.split("/")[:-1]]
    return "" if trip or any(lib.written_day(f, now) or lib.written_month(f, now) for f in folders) else "unknown"


def add(catalog: dict, doors: dict[str, str]) -> dict:
    """The same catalogue with "undated": {"old": [ids], "unknown": [ids]}. Photos only: a video's date comes from its own clock."""
    out: dict[str, list[str]] = {"old": [], "unknown": []}
    for n, flags in enumerate(catalog["flags"]):
        i = catalog["id"][16 * n:16 * n + 16]
        if not flags & 2 and doors.get(i):
            out[doors[i]].append(i)
    return catalog | {"undated": out}


def rows(path: Path) -> list[dict]:
    return [] if not path.exists() else [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.endswith("}")]


def pictures() -> list[lib.Picture]:
    sha_of = {r["path"]: r["dst"]["sha"] for r in rows(WORK / "verify.jsonl") if r.get("ok")}
    sha_of |= {r["path"]: r["sha"] for r in rows(WORK / "hashes.jsonl")}
    return lib.collapse(rows(WORK / "manifest.jsonl"), sha_of)[0]


def read_tags(photos: Path = settings.PHOTOS) -> int:
    with tempfile.TemporaryDirectory() as td:
        tool, listing = Path(td) / "tags", Path(td) / "photos.tsv"
        subprocess.run(["swiftc", "-O", str(Path(__file__).with_name("date_tags.swift")), "-o", str(tool)], check=True, timeout=180)
        listing.write_text("".join(f"{p.sha[:16]}\t{p.path}\n" for p in pictures() if p.shelf == lib.LIBRARY), encoding="utf-8")
        out = subprocess.run([str(tool), str(photos), str(listing)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True).stdout
    (WORK / "date_tags.tsv").write_bytes(out)
    print(f"{len(out.splitlines())} pictures read")
    return 0


def write_doors() -> int:
    tags = {}
    for line in (WORK / "date_tags.tsv").read_text(encoding="utf-8").splitlines():
        i, *f = line.split("\t")
        t = dict(zip(COLUMNS, f))
        tags[i] = t | {"device": " ".join((t["make"], t["model"], t["software"]))}
    looks_file = WORK / "ml/old_prints.json"  # not there before the first "look": then only tags and names decide
    looks = json.loads(looks_file.read_text()) if looks_file.exists() else {}
    exif, now, found = {r["sha"]: r.get("exif") for r in rows(WORK / "results.jsonl")}, datetime.now(), pictures()
    trip = lib.trips([(path, taken) for p in found if (taken := lib.parse_exif_date(exif.get(p.sha), now)) for path in p.paths])
    doors = {i: d for p in found if (i := p.sha[:16]) in tags
             and (d := door(tags[i], p.paths, looks.get(i, -1.0), any(path.rpartition("/")[0] in trip for path in p.paths), now))}
    part = WORK / "undated.part"
    part.write_text(json.dumps(doors))
    part.replace(WORK / "undated.json")
    print(f"{len(tags)} pictures, without a date to trust: {dict(Counter(doors.values()))}")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] not in (["--tags"], ["--doors"]):
        sys.exit(__doc__)
    sys.exit(read_tags() if sys.argv[1] == "--tags" else write_doors())
