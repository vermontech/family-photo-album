"""Learn from the answers given in the app: offer "Is this <name>?" for unnamed piles that look like a named person.

Reads only the backup copies of the answers, never the live file, and never names anyone: it writes
WORK/suggest.json {"round": n, "suggest": [{"id", "name", "like", "score", "pics"}]}, strongest first. name "" asks
whether two unnamed piles are one person. pics = a picture of id and one of like, so an older page can check them.

  .venv/bin/python suggest.py                 # one round
  .venv/bin/python suggest.py --every 120     # a new round whenever the newest backup changes
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

import common
import make_groups as mg

BACKUPS = common.WORK / "edits_backups"
STRONG = 0.35   # above this mostly the same person, below it mostly somebody else
CLEAR_OF = 0.03  # and this far ahead of the next name


def newest(folder: Path) -> dict | None:
    for f in sorted(folder.glob("edits*.json"), key=lambda p: (p.stat().st_mtime, p.name), reverse=True):
        try:
            return json.loads(f.read_text())
        except (OSError, json.JSONDecodeError):
            continue
    return None


def names_of(people: list[dict], edits: dict) -> dict[str, str]:
    """pile id -> the name shown on it: what was typed beats ours, and a joined pile takes its partner's."""
    typed, same = edits.get("names", {}), edits.get("same", {})
    own = {p["id"]: typed.get(p["id"]) or p.get("name") for p in people}
    group: dict[str, str] = {}
    for p in people:
        root = same.get(p["id"], p["id"])
        if own[p["id"]] and (root not in group or p["id"] == root):
            group[root] = own[p["id"]]
    return {p["id"]: n for p in people if (n := group.get(same.get(p["id"], p["id"])))}


def closeness(mine: np.ndarray, theirs: np.ndarray) -> float:
    """For each of my faces the mean of its three closest among theirs; the median of that. Holds across ages
    better than average faces do, and one lucky look-alike cannot carry it."""
    sims = mine @ theirs.T
    k = min(3, sims.shape[1])
    return float(np.median(np.sort(sims, axis=1)[:, -k:].mean(axis=1)))


def spread(rows: list[int], most: int) -> list[int]:
    return rows if len(rows) <= most else [rows[k * len(rows) // most] for k in range(most)]


def suggestions(people: list[dict], rows: dict[str, list[int]], vec: np.ndarray, edits: dict,
                strong: float = STRONG) -> list[dict]:
    named = names_of(people, edits)
    shas = {p["id"]: set(p["shas"]) for p in people}
    by_name: dict[str, list[str]] = {}
    for p in people:
        if p["id"] in named:
            by_name.setdefault(named[p["id"]], []).append(p["id"])
    exemplars = {n: spread([i for p in ids for i in rows.get(p, [])], 400) for n, ids in by_name.items()}
    faces_of = {n: vec[r] for n, r in exemplars.items() if r}
    hidden = set(edits.get("hidden", []))
    apart = {frozenset(x.split()) for x in edits.get("apart", [])}
    out = []
    for p in people:
        pid = p["id"]
        if pid in named or pid in hidden or edits.get("same", {}).get(pid) or not rows.get(pid):
            continue
        mine = vec[spread(rows[pid], 40)]
        ranked = sorted(((closeness(mine, v), n) for n, v in faces_of.items()), reverse=True)
        if not ranked or ranked[0][0] < strong:
            continue
        best, name = ranked[0]
        if len(ranked) > 1 and best - ranked[1][0] < CLEAR_OF:
            continue
        ids = by_name[name]
        together = shas[pid] & set().union(*(shas[i] for i in ids))
        if len(together) > max(1, len(shas[pid]) // 50) or any(frozenset((pid, i)) in apart for i in ids):
            continue
        like = max(ids, key=lambda i: len(shas[i]))
        out.append({"id": pid, "name": name, "like": like, "score": round(best, 3)})
    asked = {s["id"] for s in out}
    loose = [p["id"] for p in sorted(people, key=lambda p: (-len(p["shas"]), p["id"]))
             if p["id"] not in named and p["id"] not in hidden and p["id"] not in edits.get("same", {}) and rows.get(p["id"])]
    for k, pid in enumerate(loose[1:], 1):  # the same person in two unnamed piles: the smaller asks about the bigger
        if pid in asked:
            continue
        mine = vec[spread(rows[pid], 40)]
        ranked = sorted(((closeness(mine, vec[spread(rows[o], 400)]), o) for o in loose[:k]
                         if len(shas[pid] & shas[o]) <= max(1, len(shas[pid]) // 50)
                         and frozenset((pid, o)) not in apart), reverse=True)
        if ranked and ranked[0][0] >= strong:
            out.append({"id": pid, "name": "", "like": ranked[0][1], "score": round(ranked[0][0], 3)})
    pictures = {p["id"]: (p.get("walk") or sorted(s[:16] for s in p["shas"]))[0] for p in people}
    out = [{**s, "pics": [pictures[s["id"]], pictures[s["like"]]]} for s in out]
    return sorted(out, key=lambda s: (-s["score"], s["id"]))


def load():
    people = json.loads((common.WORK / "people.json").read_text())["people"]
    table = json.loads((common.MLWORK / "face_ids.json").read_text())["faces"]
    faces, vec = mg.load_faces(common.MLWORK / "faces.jsonl")
    inside = {p["id"]: set(p["shas"]) for p in people}
    rows: dict[str, list[int]] = {}
    for i, f in enumerate(faces):
        pid = table.get(f.id)
        if f.clear and f.sha in inside.get(pid, ()):
            rows.setdefault(pid, []).append(i)
    return people, rows, vec


def calibrate(people, rows, vec, edits) -> str:
    """How close piles with the same name are to each other, against piles carrying different names."""
    named = names_of(people, edits)
    ids = [i for i in named if rows.get(i)]
    same, other = [], []
    for a in ids:
        for b in ids:
            if a < b:
                v = closeness(vec[spread(rows[a], 40)], vec[spread(rows[b], 400)])
                (same if named[a] == named[b] else other).append(v)
    q = lambda xs, at: [round(float(v), 2) for v in np.quantile(xs, at)] if xs else []
    return (f"same name {len(same)} pairs, quartiles {q(same, [.1, .25, .5, .75])} | different names {len(other)} "
            f"pairs, top {q(other, [.95, .99, 1.0])}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--every", type=int, default=0)
    a = ap.parse_args()
    out = common.WORK / "suggest.json"
    people, rows, vec = load()
    stamp = (common.WORK / "people.json").stat().st_mtime
    last = None
    while True:
        edits = newest(BACKUPS)
        if (common.WORK / "people.json").stat().st_mtime != stamp:
            people, rows, vec = load()
            stamp, last = (common.WORK / "people.json").stat().st_mtime, None
        if edits is not None and edits != last:
            last = edits
            found = suggestions(people, rows, vec, edits)
            before = json.loads(out.read_text()) if out.exists() else {"round": 0, "suggest": None}
            if found != before["suggest"]:
                mg.write_atomic(out, {"round": before["round"] + 1, "suggest": found})
                named = names_of(people, edits)
                left = [p for p in people if p["id"] not in named and p["id"] not in set(edits.get("hidden", []))]
                print(f"{time.strftime('%H:%M')} round {before['round'] + 1}: piles named {len(named)}, suggested "
                      f"{len(found)}, unnamed left {len(left)} of {len(people)}", flush=True)
        if not a.every:
            return 0
        time.sleep(a.every)


if __name__ == "__main__":
    sys.exit(main())
