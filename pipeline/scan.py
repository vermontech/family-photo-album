"""List every photo and video under a folder: WORK/manifest.jsonl, one line per file. Names, sizes and dates only; nothing is opened.

  python3 scan.py --root <photos> --work <dir>

Line: {"path": relative to root, "bytes", "mtime", "ext", "kind": "photo"|"video"}. Checksums come later: make_thumbs.py takes
them from its own single read. A folder that cannot be listed stops the scan: half a list would make pictures disappear.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path

PHOTO = set("jpg jpeg jpe png gif bmp tif tiff heic heif webp dng cr2 nef arw orf rw2".split())
VIDEO = set("mov mp4 m4v avi wmv mpg mpeg mts m2ts 3gp mkv asf flv dv vob".split())
PACKAGES = (".app", ".photoslibrary", ".lrdata")  # another program's own folder: export from that program instead


def _stop(e: OSError) -> None:
    raise e


def rows(root: Path) -> list[dict]:
    out = []
    for folder, inside, files in os.walk(root, onerror=_stop):
        inside[:] = sorted(d for d in inside if not d.startswith(".") and not d.lower().endswith(PACKAGES))
        for name in sorted(files):
            ext = name.rpartition(".")[2].lower()
            if name.startswith(".") or ext not in PHOTO | VIDEO:
                continue
            f = Path(folder) / name
            if f.is_symlink():
                continue
            st = f.stat()
            out.append({"path": f.relative_to(root).as_posix(), "bytes": st.st_size, "mtime": st.st_mtime, "ext": ext,
                        "kind": "video" if ext in VIDEO else "photo"})
    return out


def scan(root: Path, work: Path) -> Counter:
    if not root.is_dir():
        sys.exit(f"STOP: {root} is not there. Is the drive plugged in?")
    found = rows(root)
    if not found:
        sys.exit(f"STOP: no photo or video under {root}. The old list was kept.")
    work.mkdir(parents=True, exist_ok=True)
    part = work / "manifest.part"
    part.write_text("".join(json.dumps(r) + "\n" for r in found), encoding="utf-8")
    part.replace(work / "manifest.jsonl")
    return Counter(r["kind"] for r in found)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--work", type=Path, required=True)
    a = ap.parse_args()
    print(dict(scan(a.root, a.work)))
