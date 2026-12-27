"""Shared by the face and subject passes: which pictures are ready, and how to read them safely.

Both passes read only the screen-size previews the thumbnail pass wrote, never an original.
"""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path += [str(Path(__file__).resolve().parents[1] / "pipeline"), str(Path(__file__).resolve().parents[1])]
import library  # noqa: E402 -- the pipeline owns which pictures are photos; asked, never copied
import settings  # noqa: E402

WORK = settings.WORK
MLWORK = WORK / "ml"
APP = settings.SITE / "app"
STAGE = WORK / "stage"  # the pass keeps 720 px thumbnails here too, on the SSD
READ_DEADLINE = 60


def read_jsonl(path: Path) -> list[dict]:
    """A killed run can leave half a line; that picture is simply done again."""
    out = []
    if not path.exists():
        return out
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out


def ready_pictures(results: Path) -> list[dict]:
    """Every picture that has a preview, in the order it was made, once each."""
    seen: dict[str, dict] = {}
    for r in read_jsonl(results):
        if "error" not in r and r.get("sha"):
            seen[r["sha"]] = r
    return list(seen.values())


def library_shas(work: Path = WORK) -> set[str]:
    """Pictures on the 'library' shelf: what the walls show. Recycle-bin and program pictures are not."""
    sha_of = {r["path"]: r["dst"]["sha"] for r in read_jsonl(work / "verify.jsonl") if r.get("ok")}
    sha_of.update({r["path"]: r["sha"] for r in read_jsonl(work / "hashes.jsonl")})
    pictures = library.collapse(read_jsonl(work / "manifest.jsonl"), sha_of)[0]
    return {p.sha for p in pictures if p.shelf == library.LIBRARY}


def preview_path(app: Path, sha: str) -> Path:
    return app / "p" / sha[:2] / f"{sha[:16]}.jpg"


def thumb_path(stage: Path, app: Path, sha: str) -> Path:
    """The SSD copy when there is one; the photo drive is a spinning drive the thumbnail pass is using."""
    here = stage / "t" / sha[:2] / f"{sha[:16]}.jpg"
    return here if here.exists() else app / "t" / sha[:2] / f"{sha[:16]}.jpg"


def read_bytes(path: Path) -> bytes:
    """A read against a dropped drive can hang forever; leave after a deadline (the runner restarts us)."""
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


def load_rgb(data: bytes):
    from PIL import Image

    return Image.open(io.BytesIO(data)).convert("RGB")


def thumbnail_pass_running() -> bool:
    return subprocess.run(["pgrep", "-qf", "pipeline/make_thumbs[.]py"]).returncode == 0


def follow(results: Path, done: set[str], app: Path, batch: int, wait: bool, usable=None, wanted=None):
    """Yield batches of not-yet-done pictures; with wait=True keep going while the thumbnail pass runs.

    usable(record) narrows what is taken WHILE the pass runs; everything is taken once it has ended.
    wanted() returns the only shas ever taken, asked again at every listing."""
    while True:
        running = wait and thumbnail_pass_running()  # ask BEFORE listing, so the last pictures are not missed
        todo = [r for r in ready_pictures(results) if r["sha"] not in done]
        if wanted:
            keep = wanted()
            todo = [r for r in todo if r["sha"] in keep]
        if running and usable:
            todo = [r for r in todo if usable(r)]
        for k in range(0, len(todo), batch):
            part = todo[k:k + batch]
            if not app.exists():
                print("STOP: the drive is not mounted", flush=True)
                raise SystemExit(3)
            yield part
            done.update(r["sha"] for r in part)
        if not running:
            return
        if not todo:
            time.sleep(20)
