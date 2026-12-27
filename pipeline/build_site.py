"""Write the viewer's data files (CONTRACT.md sections 7 and 8) and copy the viewer beside them.

  python3 build_site.py --manifest ... --verify ... --work ... --app <SITE/app> --originals ../Originals

Safe to run at any time, also while the photo pass is still going: it shows what is finished so far.
People, subjects, words and scores are read from <work> when they exist. home.js is written last.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import dates
import library as lib
from make_thumbs import known_hashes, read_jsonl

VIEWER = Path(os.environ.get("VIEWER") or Path(__file__).resolve().parent.parent / "viewer")
GUESSED, VIDEO, PLAYS = 1, 2, 4
COPY_MARK = re.compile(r"( - copy)?( ?\(\d+\))?$", re.I)  # "Q7 - Copy (2)" is T3
CAMERA_NUMBER = re.compile(r"^(img|dsc|dscn|dscf|p|pict|100)_?\d{3,}$", re.I)


def is_video(r: dict) -> bool:
    """What the file turned out to be when it was read, whatever its name says."""
    return "seconds" in r


def item(p: lib.Picture, r: dict, when: datetime, guessed: bool, shelf: str, plays: bool, score: int) -> dict:
    flags = GUESSED * guessed | VIDEO * is_video(r) | PLAYS * plays
    folder, _, name = p.path.rpartition("/")
    return {"sha": p.sha, "id": p.sha[:16], "when": when, "flags": flags, "w": r["w"], "h": r["h"], "folder": folder,
            "name": name, "albums": p.albums, "copies": len(p.paths), "seconds": r.get("seconds", 0), "shelf": shelf,
            "tone": r.get("tone", "22303d"), "camera": r.get("camera") or "", "gps": r.get("gps"), "bytes": p.bytes,
            "score": score}


def album_groups(items: list[dict]) -> list[dict]:
    """Named folders, oldest first; two spellings of one name are one album."""
    named: dict[str, list[dict]] = defaultdict(list)
    spelling: dict[str, Counter] = defaultdict(Counter)
    for i in items:
        if i["shelf"] == lib.LIBRARY:
            for a in i["albums"]:
                named[a.lower()].append(i)
                spelling[a.lower()][a] += 1
    order = sorted(named, key=lambda k: named[k][len(named[k]) // 2]["when"])
    return [{"id": k, "name": spelling[k].most_common(1)[0][0], "shas": [i["sha"] for i in named[k]]} for k in order]


def twins(items: list[dict], by_sha: dict[str, dict]) -> dict[str, str]:
    """{id: id of the better copy}: one picture saved twice with different bytes. The rule is CONTRACT.md section 8."""
    same_second: dict[str, list[tuple[dict, int]]] = defaultdict(list)
    for i in items:
        r = by_sha[i["sha"]]
        exif = r.get("exif") or ""
        if i["shelf"] == lib.LIBRARY and not i["flags"] & (GUESSED | VIDEO) and r.get("look") and len(exif) >= 19 and exif[:4] != "0000":
            same_second[exif].append((i, int(r["look"], 16)))

    def burst(a: dict, b: dict) -> bool:  # two shots, not one picture twice
        x, y = (n["name"].rsplit(".", 1)[0] for n in (a, b))
        return ((a["w"], a["h"]) == (b["w"], b["h"]) and x.lower() != y.lower()
                and bool(CAMERA_NUMBER.match(x) and CAMERA_NUMBER.match(y)))

    out: dict[str, str] = {}
    for group in same_second.values():
        kept: list[tuple[dict, int]] = []
        for i, look in sorted(group, key=lambda g: (-g[0]["w"] * g[0]["h"], -g[0]["score"], g[0]["id"])):
            better = next((k for k, seen in kept if (look ^ seen).bit_count() <= 3
                           and abs(i["w"] / i["h"] / (k["w"] / k["h"]) - 1) < 0.03 and not burst(k, i)), None)
            if better:
                out[i["id"]] = better["id"]
            else:
                kept.append((i, look))
    return fold_old_scans(items, by_sha, out)


def fold_old_scans(items: list[dict], by_sha: dict[str, dict], out: dict[str, str]) -> dict[str, str]:
    """The second rule: scans whose date is only a guess, so the name and a stricter likeness have to agree instead."""
    same_name: dict[str, list[tuple[dict, int, tuple]]] = defaultdict(list)
    for i in items:
        look = int(by_sha[i["sha"]].get("look") or "0", 16)
        tone = tuple(bytes.fromhex(i["tone"]))
        if (i["shelf"] == lib.LIBRARY and not i["flags"] & VIDEO and i["id"] not in out and 8 <= look.bit_count() <= 56
                and sum(tone) / 3 < 200):  # white paper all looks alike
            same_name[COPY_MARK.sub("", i["name"].rsplit(".", 1)[0].lower())].append((i, look, tone))
    moved: dict[str, str] = {}
    for group in same_name.values():
        kept: list[tuple[dict, int, tuple]] = []
        for i, look, tone in sorted(group, key=lambda g: (g[0]["flags"] & GUESSED, -g[0]["w"] * g[0]["h"], -g[0]["score"], g[0]["id"])):
            better = next((k for k, seen, colour in kept if (i["flags"] | k["flags"]) & GUESSED and (look ^ seen).bit_count() <= 1
                           and abs(i["w"] / i["h"] / (k["w"] / k["h"]) - 1) < 0.03
                           and max(abs(a - b) for a, b in zip(tone, colour)) <= 6), None)
            if better:
                moved[i["id"]] = better["id"]
            else:
                kept.append((i, look, tone))
    return {a: moved.get(b, b) for a, b in out.items()} | moved  # a first-rule best copy may have moved: no chains


def catalog(items: list[dict], groups: dict[str, list[dict]], turns: dict[str, int] | None = None,
            focus: dict[str, list] | None = None, same: dict[str, str] | None = None) -> dict:
    """One list per fact, repeated words stored once, and a row list per group."""
    words: dict[str, dict[str, int]] = {"folders": {}, "cameras": {"": 0}, "shelves": {lib.LIBRARY: 0}}

    def ref(kind: str, value: str) -> int:
        return words[kind].setdefault(value, len(words[kind]))

    row_of = {i["sha"]: n for n, i in enumerate(items)}
    ids = {i["id"] for i in items}

    def packed(g: dict, with_best: bool) -> dict:
        found = [row_of[s] for s in dict.fromkeys(g["shas"]) if s in row_of]
        rows = sorted(found)
        out = {k: v for k, v in g.items() if k in ("id", "name", "near", "likely")}
        out["rows"] = [n - (rows[k - 1] if k else 0) for k, n in enumerate(rows)]
        if "walk" in g:  # the pictures beside "Who is this?"; one that is not in this build is left out
            out["walk"] = [i for i in g["walk"] if i in ids]
        return out | ({"best": found[:24]} if with_best else {})

    return {
        "id": "".join(i["id"] for i in items), "tone": "".join(i["tone"] for i in items),
        "when": [i["when"].strftime("%Y%m%d%H%M%S") for i in items],
        "flags": [i["flags"] for i in items], "w": [i["w"] for i in items], "h": [i["h"] for i in items],
        "folder": [ref("folders", i["folder"]) for i in items], "name": [i["name"] for i in items],
        "camera": [ref("cameras", i["camera"]) for i in items], "shelf": [ref("shelves", i["shelf"]) for i in items],
        "copies": [i["copies"] for i in items], "seconds": [i["seconds"] for i in items],
        "kb": [i["bytes"] // 1000 for i in items], "gps": [i["gps"] or 0 for i in items],
        "score": [i["score"] for i in items],
        # sideways in the file with no tag saying so: degrees clockwise to upright. The family's own Rotate wins over it.
        "turns": {i["id"]: t for i in items if (t := (turns or {}).get(i["sha"])) in (90, 180, 270)},
        # top and bottom of the faces, percent of the height, so a tile is cut around them
        "focus": {i["id"]: f for i in items if (f := (focus or {}).get(i["sha"]))},
        "twins": same or {},
        **{k: list(v) for k, v in words.items()},
        **{kind: [g for g in (packed(g, kind in ("subjects", "words")) for g in gs) if g["rows"]]
           for kind, gs in groups.items()}}


def write_js(path: Path, call: str, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(f"{call}({json.dumps(data, separators=(',', ':'))});\n", encoding="utf-8")
    part.replace(path)


def read_optional(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def build(manifest: list[dict], sha_of: dict[str, str], results: list[dict], app: Path, originals: list[str],
          now: datetime, note: str = "", tags: dict | None = None) -> dict:
    """tags: {"people": [...], "subjects": [...], "words": {word: [sha]}, "places": [...], "scores": {sha: n}, "turns": {sha: degrees}, "focus": {sha: [top, bottom]}}"""
    pictures, not_photos, left_out = lib.collapse(manifest, sha_of)
    by_sha = {r["sha"]: r for r in results}
    tags = tags or {}
    scores = tags.get("scores", {})
    trip_at = lib.trips([(path, taken) for p in pictures if (r := by_sha.get(p.sha))
                         and (taken := lib.parse_exif_date(r.get("exif"), now)) for path in p.paths])
    items: list[dict] = []
    broken, waiting = [], 0
    for p in pictures:
        r = by_sha.get(p.sha)
        if r is None:
            waiting += 1
        elif "error" in r:
            broken.append({"path": p.path, "why": r["error"]})
        else:
            when, guessed = lib.best_date(r.get("exif"), p.mtimes, now, p.paths, next(
                (trip_at[f] for f in (path.rpartition("/")[0] for path in p.paths) if f in trip_at), None))
            small = not is_video(r) and max(r["w"], r["h"]) < lib.SMALL_SIDE and p.shelf == lib.LIBRARY
            plays = is_video(r) and (app / "v" / p.sha[:2] / f"{p.sha[:16]}.mp4").exists()
            items.append(item(p, r, when, guessed, lib.SMALL if small else p.shelf, plays, scores.get(p.sha, 0)))
    items.sort(key=lambda i: (i["when"], i["name"], i["id"]))
    groups = {"albums": album_groups(items), "people": tags.get("people", []), "subjects": tags.get("subjects", []),
              "places": tags.get("places", []),
              "words": [{"id": w, "shas": s} for w, s in tags.get("words", {}).items()]}
    library = [i for i in items if i["shelf"] == lib.LIBRARY]
    same = twins(items, by_sha)
    videos = sum(bool(i["flags"] & VIDEO) for i in library)
    photos = [i for i in library if not i["flags"] & VIDEO and i["id"] not in same]
    version = now.strftime("%Y%m%d-%H%M%S")
    data = app / "data"
    write_js(data / f"catalog-{version}.js", "FP.catalog",
             dates.add(catalog(items, groups, tags.get("turns"), tags.get("focus"), same), tags.get("undated", {})))
    for f in [*VIEWER.glob("*.js"), *VIEWER.glob("*.css")]:
        shutil.copyfile(f, app / f.name)
    shutil.copyfile(VIEWER / "index.html", app.parent / "Family Photos.html")
    write_js(data / "home.js", "FP.home", {
        "version": version, "catalog": f"catalog-{version}.js", "first": "people", "photos": len(photos),
        "videos": videos, "originals": originals, "note": note})
    for old in sorted(data.glob("catalog-*.js"))[:-2]:  # the one before stays for a window that is still open
        old.unlink()
    return {"version": version, "files_in_manifest": len(manifest), "not_photos": not_photos, "left_out": len(left_out),
            "shown": dict(Counter(i["shelf"] for i in items)),
            "library_photos": len(photos), "library_videos": videos, "same_picture_twice": len(same),
            "waiting_for_thumbnails": waiting,
            "extra_copies_collapsed": sum(i["copies"] - 1 for i in items),
            "photos_with_guessed_date": sum(bool(i["flags"] & GUESSED) for i in photos),
            "photos_with_place": sum(bool(i["gps"]) for i in photos),
            "years": dict(sorted(Counter(i["when"].year for i in library).items())),
            "groups": {k: len(v) for k, v in groups.items()}, "would_not_open": broken}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("manifest", "verify", "work", "app"):
        ap.add_argument(f"--{name}", type=Path, required=True)
    ap.add_argument("--originals", action="append", required=True, help="where the full-size files may be, repeatable")
    ap.add_argument("--note", default="")
    a = ap.parse_args()
    sha_of = known_hashes(a.verify, a.work)
    tags: dict = {}
    for f in ("people", "subjects", "words", "places", "scores", "turns", "focus", "undated"):
        got = read_optional(a.work / f"{f}.json")
        tags[f] = got if f in ("scores", "turns", "focus", "undated") else got.get(f, {} if f == "words" else [])
    stats = build(read_jsonl(a.manifest), sha_of, read_jsonl(a.work / "results.jsonl"), a.app, a.originals,
                  datetime.now(), a.note, tags)
    (a.work / "stats.json").write_text(json.dumps(stats, indent=1))
    print(json.dumps({k: v for k, v in stats.items() if k != "would_not_open"}, indent=1))
    print("would not open:", len(stats["would_not_open"]))


if __name__ == "__main__":
    main()
