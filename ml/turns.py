"""Which untagged pictures are saved sideways: WORK/turns.json {sha: 90|180|270}, degrees CLOCKWISE to upright.

Camera-tagged pictures are known upright, so turned copies of them teach a four-way classifier on CLIP vectors.
Each camera-less picture is then judged at all four turns, and only a confident, consistent answer is written.

  .venv/bin/python turns.py        # trains, judges, writes turns.json and a contact sheet; look at it
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

import common
from embed import load_model, load_shards

CLASSES = 4          # class c = the upright picture turned c quarter turns ANTICLOCKWISE, so c*90 clockwise fixes it
SURE = 0.97
TRAIN = 2500
HELD_OUT = 400


def fit(x: np.ndarray, y: np.ndarray, steps: int = 600, rate: float = 0.5, decay: float = 1e-4) -> np.ndarray:
    """Softmax regression by gradient descent with momentum. Returns weights, the last row is the bias."""
    x = np.hstack([x * 10.0, np.ones((len(x), 1))]).astype(np.float64)
    w, v = np.zeros((x.shape[1], CLASSES)), np.zeros((x.shape[1], CLASSES))
    one = np.eye(CLASSES)[y]
    for _ in range(steps):
        v = 0.9 * v - rate * 0.1 * (x.T @ (softmax(x @ w) - one) / len(x) + decay * w)
        w += v
    return w


def softmax(z: np.ndarray) -> np.ndarray:
    e = np.exp(z - z.max(axis=1, keepdims=True))
    return e / e.sum(axis=1, keepdims=True)


def probs(w: np.ndarray, x: np.ndarray) -> np.ndarray:
    return softmax(np.hstack([x * 10.0, np.ones((len(x), 1))]) @ w)


def agree(p: np.ndarray) -> np.ndarray:
    """p[r, c] = chance that the picture turned r more quarter turns is in class c. A picture in class t turned r
    more is in class t+r, so the four looks vote on t together. Returns the four chances for t."""
    logs = np.array([np.mean([np.log(p[r, (t + r) % CLASSES] + 1e-9) for r in range(CLASSES)]) for t in range(CLASSES)])
    return softmax(logs[None, :])[0]


def decide(chance: np.ndarray) -> int:
    """Degrees clockwise to upright, or 0 when it is upright or we are not sure."""
    best = int(np.argmax(chance))
    return best * 90 if best and chance[best] >= SURE else 0


def facing(kps) -> int:
    """Degrees clockwise that put this face's eyes above its mouth. Points: eye, eye, nose, mouth, mouth."""
    k = np.asarray(kps, dtype=float)
    dx, dy = (k[3] + k[4]) / 2 - (k[0] + k[1]) / 2
    if abs(dy) >= abs(dx):
        return 0 if dy > 0 else 180
    return 270 if dx < 0 else 90


def by_faces(ways: list[int], chance: np.ndarray) -> int:
    """Faces that all point one way, unless the whole scene leans otherwise (people do lie down).
    `ways` = facing() of each sure face, `chance` = the classifier's four chances for the picture."""
    if len(set(ways)) != 1 or not ways[0]:
        return 0
    return ways[0] if int(np.argmax(chance)) == ways[0] // 90 else 0


def four(app: Path, sha: str, model, preprocess, device) -> np.ndarray | None:
    import torch

    try:
        im = common.load_rgb(common.read_bytes(common.thumb_path(common.STAGE, app, sha)))
    except Exception as e:
        print(f"cannot read {sha[:16]}: {type(e).__name__}", flush=True)
        return None
    im.thumbnail((448, 448))
    batch = torch.stack([preprocess(im.rotate(90 * r, expand=True)) for r in range(CLASSES)]).to(device)
    with torch.no_grad():
        v = model.encode_image(batch)
        v = v / v.norm(dim=-1, keepdim=True)
    return v.cpu().numpy().astype(np.float32)


def face_ways(app: Path, shas: list[str]) -> dict[str, list[int]]:
    """facing() of every sure face, read once and kept in WORK/ml/ways.jsonl."""
    import faces as fc

    log = common.MLWORK / "ways.jsonl"
    got = {r["sha"]: r["ways"] for r in common.read_jsonl(log)}
    todo = [s for s in shas if s not in got]
    if not todo:
        return got
    model = fc.load_models()
    print(f"face direction for {len(todo)} pictures", flush=True)
    with open(log, "a", encoding="utf-8") as out:
        for n, sha in enumerate(todo):
            try:
                im = common.load_rgb(common.read_bytes(common.preview_path(app, sha)))
            except Exception as e:
                print(f"cannot read {sha[:16]}: {type(e).__name__}", flush=True)
                continue
            got[sha] = [facing(f.kps) for f in model.get(np.asarray(im)[:, :, ::-1]) if f.det_score >= 0.7]
            out.write(json.dumps({"sha": sha, "ways": got[sha]}) + "\n")
            if n % 500 == 499:
                out.flush()
                print(f"{n + 1} faces looked at", flush=True)
    return got


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--app", type=Path, default=common.APP)
    ap.add_argument("--cached", action="store_true", help="CPU: judge what was already looked at, plus --also")
    ap.add_argument("--also", nargs="*", default=[], help="shas (or their first 16) to look at even with --cached")
    a = ap.parse_args()
    res = {r["sha"]: r for r in common.read_jsonl(common.WORK / "results.jsonl") if "error" not in r}
    library = common.library_shas(common.WORK)
    embedded = set(load_shards(common.MLWORK / "clip")[0])
    camera = sorted(s for s in library & embedded if res.get(s, {}).get("camera"))
    if len(camera) < 2 * HELD_OUT:
        print(f"sideways pictures: skipped, only {len(camera)} camera pictures to learn from, {2 * HELD_OUT} needed")
        return 0
    rng = np.random.default_rng(1)
    teach = [camera[i] for i in rng.choice(len(camera), min(TRAIN + HELD_OUT, len(camera)), replace=False)]
    found = {r["sha"]: r["faces"] for r in common.read_jsonl(common.MLWORK / "faces.jsonl")}
    unknown = sorted(s for s in library & embedded if s in res and (not res[s].get("camera") or found.get(s)))
    ways = face_ways(a.app, [s for s in unknown if found.get(s)])
    # a faced picture only needs the scene's opinion when its faces agree it is turned
    judge = [s for s in unknown if not found.get(s) or (ways.get(s) and by_faces(ways[s], np.eye(4)[ways[s][0] // 90]))]
    model, preprocess, _, device = load_model("cpu" if a.cached else "")
    store = common.MLWORK / "turns_vectors.npz"
    known = dict(zip(*(lambda z: (z["shas"].tolist(), z["vec"]))(np.load(store)))) if store.exists() else {}
    asked = [s for s in unknown if s[:16] in {x[:16] for x in a.also}]
    todo = [s for s in (asked if a.cached else teach + judge) if s not in known]
    print(f"{len(teach)} teaching, {len(unknown)} to judge, {len(todo)} to look at", flush=True)
    with ThreadPoolExecutor(3) as pool:
        for k, (sha, v) in enumerate(zip(todo, pool.map(lambda s: four(a.app, s, model, preprocess, device), todo))):
            if v is not None:
                known[sha] = v
            if k % 500 == 499 or k == len(todo) - 1:
                np.savez(store.with_suffix(".part.npz"), shas=np.array(list(known)), vec=np.stack(list(known.values())))
                store.with_suffix(".part.npz").rename(store)
                print(f"looked at {k + 1}", flush=True)
    teach = [s for s in teach if s in known]
    train, test = teach[HELD_OUT:], teach[:HELD_OUT]
    w = fit(np.concatenate([known[s] for s in train]), np.tile(np.arange(CLASSES), len(train)))
    single = np.mean(probs(w, np.concatenate([known[s] for s in test])).argmax(1) == np.tile(np.arange(CLASSES), len(test)))
    right = wrong = 0
    for s in test:                       # every held-out picture at every turn, through the same rule
        p = probs(w, known[s])
        for t in range(CLASSES):
            d = decide(agree(np.roll(p, -t, axis=0)))
            right += bool(d) and d == t * 90
            wrong += bool(d) and d != t * 90
    print(f"held out: one look {single:.3f}; when it speaks {right} right, {wrong} wrong of {3 * len(test)} sideways", flush=True)
    turns = {}
    for s in unknown:
        if s not in known:
            continue
        chance = agree(probs(w, known[s]))
        d = by_faces(ways[s], chance) if ways.get(s) else 0 if found.get(s) else decide(chance)
        if d:
            turns[s] = d
    seen = common.MLWORK / "turns_seen.json"
    turns.update(json.loads(seen.read_text()) if seen.exists() else {})
    part = common.WORK / "turns.proposed.json"
    part.write_text(json.dumps(turns, indent=0))
    print(f"proposed {len(turns)} turns: " + ", ".join(f"{d}: {list(turns.values()).count(d)}" for d in (90, 180, 270)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
