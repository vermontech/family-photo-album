"""Find every face in every preview and describe it with 512 numbers. All on this Mac.

  .venv/bin/python faces.py --wait

One line per picture in work/ml/faces.jsonl (a picture with no face gets an empty list, so it is
never read twice). Safe to stop and run again. Exit 3 = the drive went away.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ.setdefault("NO_ALBUMENTATIONS_UPDATE", "1")  # it phones home for a version check otherwise

import numpy as np

import common

DET_SIZE = 640
MIN_SCORE = 0.55
SMALL_SIDE = 320  # icons and web buttons hold no family


def frontness(kps) -> float:
    """1 = nose midway between the eyes, 0 = in line with an eye or past it (a profile). Points: eye, eye, nose."""
    (ax, ay), (bx, by), (nx, ny) = (map(float, p) for p in list(kps)[:3])
    dx, dy = bx - ax, by - ay
    along = ((nx - ax) * dx + (ny - ay) * dy) / (dx * dx + dy * dy or 1.0)
    return round(max(0.0, 1.0 - abs(along - 0.5) * 2), 2)


def pack(vec: np.ndarray) -> str:
    return base64.b64encode(np.asarray(vec, dtype=np.float16).tobytes()).decode("ascii")


def unpack(text: str) -> np.ndarray:
    return np.frombuffer(base64.b64decode(text), dtype=np.float16).astype(np.float32)


def record(sha: str, width: int, height: int, found: list) -> dict:
    """insightface results to the stored line. Boxes are fractions of the picture."""
    faces = []
    for f in found:
        if float(f.det_score) < MIN_SCORE:
            continue
        x1, y1, x2, y2 = (float(v) for v in f.bbox)
        x1, y1, x2, y2 = max(x1, 0.0), max(y1, 0.0), min(x2, width), min(y2, height)
        if x2 <= x1 or y2 <= y1:
            continue
        norm = float(np.linalg.norm(f.embedding))
        if norm <= 0:
            continue
        faces.append({"box": [round(x1 / width, 4), round(y1 / height, 4), round((x2 - x1) / width, 4),
                              round((y2 - y1) / height, 4)],
                      "px": int(min(x2 - x1, y2 - y1)), "score": round(float(f.det_score), 3),
                      "norm": round(norm, 2), "front": frontness(f.kps) if getattr(f, "kps", None) is not None else 1.0, "emb": pack(f.embedding / norm)})
    return {"sha": sha, "faces": faces}


def folder_order(batches, size: int = 32):
    """Each batch sorted the way the folders lie (00..ff), handed on a few at a time."""
    for batch in batches:
        batch = sorted(batch, key=lambda r: r["sha"])
        for k in range(0, len(batch), size):
            yield batch[k:k + size]


def load_models(det_size: int = DET_SIZE):
    from insightface.app import FaceAnalysis

    app = FaceAnalysis(name="buffalo_l", allowed_modules=["detection", "recognition"],
                       providers=["CoreMLExecutionProvider", "CPUExecutionProvider"])
    app.prepare(ctx_id=0, det_size=(det_size, det_size))
    return app


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--app", type=Path, default=common.APP)
    ap.add_argument("--results", type=Path, default=common.WORK / "results.jsonl")
    ap.add_argument("--out", type=Path, default=common.MLWORK / "faces.jsonl")
    ap.add_argument("--wait", action="store_true", help="keep going while the thumbnail pass is still running")
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    done = {r["sha"] for r in common.read_jsonl(a.out)}
    model = load_models()
    print(f"{len(done)} pictures done before", flush=True)
    started, n, total, unread = time.monotonic(), 0, 0, 0

    def fetch(r: dict):
        if max(r["w"], r["h"]) < SMALL_SIDE:
            return r, None
        try:
            return r, common.load_rgb(common.read_bytes(common.preview_path(a.app, r["sha"])))
        except Exception as e:
            print(f"cannot read preview {r['sha'][:16]}: {type(e).__name__}: {e}", flush=True)
            return r, e

    with open(a.out, "a", encoding="utf-8") as log, ThreadPoolExecutor(1) as io_pool:  # one reader: the photo drive is one spinning head
        for part in folder_order(common.follow(a.results, done, a.app, 10**6, a.wait, wanted=common.library_shas)):
            log.flush()
            for r, im in io_pool.map(fetch, part):
                if isinstance(im, Exception):  # not a verdict about the picture: no line, next run retries
                    unread += 1
                    continue
                found = model.get(np.asarray(im)[:, :, ::-1]) if im is not None else []
                line = record(r["sha"], *(im.size if im is not None else (1, 1)), found)
                log.write(json.dumps(line) + "\n")
                n += 1
                total += len(line["faces"])
                if n % 500 == 0:
                    log.flush()
                    print(f"{n} pictures, {total} faces, {n / (time.monotonic() - started):.1f} pictures/s", flush=True)
                if a.limit and n >= a.limit:
                    break
            if a.limit and n >= a.limit:
                break
    print(f"DONE {n} pictures, {total} faces, {unread} previews unread, "
          f"{(time.monotonic() - started) / 60:.1f} min", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
