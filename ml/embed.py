"""Turn every thumbnail (720 px; CLIP looks at 224) into one CLIP vector, so subjects and free words can be scored later in seconds.

  .venv/bin/python embed.py --wait

Vectors are saved in pieces (work/ml/clip/NNNN.npz). Safe to stop and run again. Exit 3 = drive gone.
"""
from __future__ import annotations

import argparse
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

import common

REVISION = "84c9828e63dc9a9351d1fe637c346d4c1c4db341"  # the exact weights ml/get_models.py fetches

MODEL = "ViT-L-14"  # the datacomp_xl_s13b_b90k weights
SHARD = 1024
BATCH = 16  # bigger batches push a small Mac into swap


def weights() -> str:
    """The weights file on this Mac, fetched the first time only. Pinned: another revision would give other vectors."""
    from huggingface_hub import hf_hub_download

    return hf_hub_download("laion/CLIP-ViT-L-14-DataComp.XL-s13B-b90K", "open_clip_pytorch_model.bin", revision=REVISION)


def load_model(on: str = ""):
    import open_clip
    import torch

    device = on or ("mps" if torch.backends.mps.is_available() else "cpu")
    model, _, preprocess = open_clip.create_model_and_transforms(MODEL, pretrained=weights())
    model = model.eval().to(device)
    return model, preprocess, open_clip.get_tokenizer(MODEL), device


def save_shard(folder: Path, number: int, shas: list[str], vectors: list[np.ndarray]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    part = folder / f"{number:05d}.part.npz"
    np.savez(part, shas=np.array(shas), vec=np.concatenate(vectors).astype(np.float16))
    part.rename(folder / f"{number:05d}.npz")


def load_shards(folder: Path) -> tuple[list[str], np.ndarray]:
    shas: list[str] = []
    vecs = []
    for f in sorted(folder.glob("[0-9]*.npz")):
        if f.name.endswith(".part.npz"):
            continue
        with np.load(f) as z:
            shas.extend(str(s) for s in z["shas"])
            vecs.append(z["vec"].astype(np.float32))
    return shas, (np.concatenate(vecs) if vecs else np.zeros((0, 768), np.float32))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--app", type=Path, default=common.APP)
    ap.add_argument("--results", type=Path, default=common.WORK / "results.jsonl")
    ap.add_argument("--out", type=Path, default=common.MLWORK / "clip")
    ap.add_argument("--stage", type=Path, default=common.STAGE)
    ap.add_argument("--wait", action="store_true")
    a = ap.parse_args()
    import torch

    done = set(load_shards(a.out)[0])
    numbers = [int(f.name[:5]) for f in a.out.glob("[0-9]*.npz")]
    number = max(numbers, default=-1) + 1
    model, preprocess, _, device = load_model()
    print(f"{len(done)} pictures done before, running on {device}", flush=True)
    started, n, shas, vectors = time.monotonic(), 0, [], []

    def fetch(r: dict):
        try:
            return r["sha"], preprocess(common.load_rgb(common.read_bytes(common.thumb_path(a.stage, a.app, r["sha"]))))
        except Exception as e:
            print(f"cannot read thumbnail {r['sha'][:16]}: {type(e).__name__}: {e}", flush=True)
            return r["sha"], None

    with ThreadPoolExecutor(6) as io_pool:
        for part in common.follow(a.results, done, a.app, BATCH, a.wait,
                                  lambda r: (a.stage / "t" / r["sha"][:2] / f"{r['sha'][:16]}.jpg").exists(), wanted=common.library_shas):
            got = [(s, t) for s, t in io_pool.map(fetch, part) if t is not None]
            if got:
                with torch.no_grad():
                    v = model.encode_image(torch.stack([t for _, t in got]).to(device))
                    v = v / v.norm(dim=-1, keepdim=True)
                vectors.append(v.cpu().numpy())
                shas.extend(s for s, _ in got)
                n += len(got)
            if len(shas) >= SHARD:
                save_shard(a.out, number, shas, vectors)
                number, shas, vectors = number + 1, [], []
                print(f"{n} pictures, {n / (time.monotonic() - started):.1f} pictures/s", flush=True)
    if shas:
        save_shard(a.out, number, shas, vectors)
    print(f"DONE {n} pictures, {(time.monotonic() - started) / 60:.1f} min", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
