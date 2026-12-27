"""Write people.json, subjects.json, words.json, scores.json and a face picture per person (CONTRACT.md).

  .venv/bin/python make_groups.py

Takes a minute or two; re-run any time. Uses whatever the face and CLIP passes have finished so far.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

import common
import settings
import people as ppl
import subjects as subj
import vocabulary
from embed import load_model, load_shards
from faces import unpack

COVER = 480
WORD_SURE, WORD_FLOOR, WORD_MOST = 0.92, 0.20, 400
GOOD = ["a beautiful sharp well composed photograph", "a happy smiling family photo in good light"]
BAD = ["a blurry out of focus photo", "a dark underexposed photo", "an accidental picture of nothing"]
PEOPLE = ["a family posing together", "a photo of smiling people", "a portrait of a person", "a happy child"]
NOBODY = ["a landscape with nobody in it", "a house", "a room with nobody in it", "an object", "flowers", "a boat on the water"]
SHOWS_PEOPLE = 0.05  # pictures of people score above it; empty rooms, posters and cards with a photo on them below
GRAPHICS = ["a company logo", "clip art", "a line drawing", "a printed flyer with text", "a poster with words",
            "a printed calendar page", "a photo collage with text", "a map", "a sign with words on it",
            "a screenshot of a phone", "a meme with a caption", "a scanned document",
            "the blank back of an old photo with handwriting"]
PHOTOS = ["a photograph of people", "a photograph of a place", "a photograph of an animal", "a photograph of an object",
          "a snapshot taken with a phone camera", "a landscape photograph"]
IS_GRAPHIC = 0.035  # photos with a sign or lettering in them stay just under
CLEARLY_GRAPHIC = 0.05  # with people in it, a picture needs this much to count as a graphic
DOCUMENTS = ["a tax form", "a filled out paper form", "a typed letter", "a handwritten note on paper", "a driver's license",
             "a passport", "a social security card", "an identification card", "a bank check", "a credit card",
             "a medical record card", "an insurance card", "a bill or invoice", "a receipt", "a contract with signatures",
             "a screenshot of a phone", "a screenshot of a website", "a photo of a paper document with printed text",
             "a spreadsheet of numbers"]
NOT_DOCUMENTS = ["a photograph of people", "a photograph of a place", "a photograph of an animal", "a photograph of a house",
                 "a snapshot taken with a phone camera", "a landscape photograph", "a family portrait",
                 "an old family photograph"]
IS_DOCUMENT = 0.015  # real documents score far above; between 0 and this are signs, memes and a few portraits
WORDY = 150  # letters and digits read off one picture; a shop sign or a shirt stays well under
PRIVACY_LINE = 15
PEOPLE_LIFT = 0.5  # bigger than any quality spread: on a cover, any picture of people beats any without
LEANS_LISTING = 0.60  # weaker than what files it under Houses: a cover can be picky, hiding cannot


def load_faces(path: Path) -> tuple[list[ppl.Face], np.ndarray]:
    by_sha = {r["sha"]: r for r in common.read_jsonl(path)}
    faces, vecs = [], []
    for sha, r in by_sha.items():
        for n, f in enumerate(r["faces"]):
            faces.append(ppl.Face(f"{sha[:16]}:{n}", sha, f["px"], f["score"], f["norm"], f["box"],
                                  f.get("front", 1.0)))
            vecs.append(unpack(f["emb"]))
    vec = np.stack(vecs) if vecs else np.zeros((0, 512), np.float32)
    if len(vec):
        vec /= np.linalg.norm(vec, axis=1, keepdims=True)
    return faces, vec


def only(wanted: set[str], faces: list[ppl.Face], vec: np.ndarray, shas: list[str], images: np.ndarray):
    """Faces and CLIP vectors of the library shelf alone."""
    f = [i for i, face in enumerate(faces) if face.sha in wanted]
    c = [i for i, sha in enumerate(shas) if sha in wanted]
    return [faces[i] for i in f], vec[f], [shas[i] for i in c], images[c]


def drop_old_covers(app: Path, ids: list[str]) -> None:
    for f in (app / "f").glob("p[0-9]*.jpg"):
        if f.stem not in ids:
            f.unlink()


def people_list(faces: list[ppl.Face], groups: list[list[int]], ids: list[str], near: list[list[str]]) -> list[dict]:
    out = [{"id": pid, "shas": sorted({faces[i].sha for i in g}), "faces": len(g), "near": n}
           for pid, g, n in zip(ids, groups, near)]
    return sorted(out, key=lambda p: (-len(p["shas"]), p["id"]))


def crop_box(box: list, width: int, height: int) -> tuple[int, int, int, int]:
    """A square around the face with room for hair and chin, kept inside the picture."""
    x, y, w, h = box[0] * width, box[1] * height, box[2] * width, box[3] * height
    side = min(max(w, h) * 1.3, width, height)
    left = min(max(x + w / 2 - side / 2, 0), width - side)
    top = min(max(y + h / 2 - side / 2, 0), height - side)
    return int(left), int(top), int(left + side), int(top + side)


def face_pixels(app: Path, face: ppl.Face) -> np.ndarray:
    """The middle of one face, small: enough to judge the light on it."""
    im = common.load_rgb(common.read_bytes(common.thumb_path(common.STAGE, app, face.sha)))
    x, y, w, h = face.box
    W, H = im.size
    return np.asarray(im.crop((int((x + w * .2) * W), int((y + h * .2) * H),
                               max(int((x + w * .8) * W), int((x + w * .2) * W) + 1),
                               max(int((y + h * .8) * H), int((y + h * .2) * H) + 1))))


def save_cover(app: Path, face: ppl.Face, dest: Path, turn: int = 0) -> None:
    from PIL import Image

    im = common.load_rgb(common.read_bytes(common.preview_path(app, face.sha)))
    im = im.crop(crop_box(face.box, *im.size)).resize((COVER, COVER), Image.LANCZOS).rotate(-turn)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(".part")
    im.save(part, "JPEG", quality=85)
    os.replace(part, dest)


def paper_margin(paper: np.ndarray, graphic: np.ndarray, people: np.ndarray) -> np.ndarray:
    """The Papers margin, plus logos, posters, calendars and the like. With people in it, it must be clearly one."""
    cut = np.where(people >= SHOWS_PEOPLE, CLEARLY_GRAPHIC, IS_GRAPHIC)
    return np.where(graphic >= cut, np.maximum(paper, 1.0), paper)


def cover_lift(people: np.ndarray, listing: np.ndarray, faced: np.ndarray | None = None) -> np.ndarray:
    """For choosing covers only, nothing gets hidden: people up, anything that leans listing or paper to the bottom."""
    faced = np.zeros(len(people), bool) if faced is None else faced
    lean = (listing >= subj.needed(LEANS_LISTING)) & ~faced
    return np.where(people >= SHOWS_PEOPLE, PEOPLE_LIFT, 0.0) - np.where(lean, 1.0, 0.0)


def picture_scores(shas: list[str], quality: np.ndarray, face_count: dict[str, int],
                   lift: np.ndarray | None = None, hidden: np.ndarray | None = None) -> dict[str, int]:
    """CONTRACT 6: under PRIVACY_LINE never goes on a wall. Documents get 0; photos spread from the line to 100 by rank,
    with faces (and whatever `lift` says) deciding who is higher."""
    if not shas:
        return {}
    hidden = np.zeros(len(shas), bool) if hidden is None else hidden
    total = quality + np.array([min(face_count.get(s, 0), 4) * 0.008 for s in shas])
    total = total if lift is None else total + lift
    shown = np.flatnonzero(~hidden)
    shown = shown[np.argsort(total[shown], kind="stable")]
    out = {s: 0 for s in shas}
    for rank, i in enumerate(shown):
        top = rank / (len(shown) - 1) if len(shown) > 1 else 1.0
        out[shas[i]] = int(round(PRIVACY_LINE + (100 - PRIVACY_LINE) * top))
    return out


def private(sens: np.ndarray, paper: np.ndarray, people: np.ndarray) -> np.ndarray:
    """Papers, forms, IDs, checks, screenshots, graphics. Leans toward yes: a miss puts a tax form on the wall."""
    return ((sens >= IS_DOCUMENT) | (paper >= subj.needed(LEANS_LISTING))
            | ((sens >= 0.0) & (people < SHOWS_PEOPLE)))


def write_atomic(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps(payload, separators=(",", ":")), encoding="ascii")
    os.replace(part, path)


def shown_shas(work: Path) -> set[str] | None:
    """What the last scoring put at or above the line. None = never scored."""
    f = work / "scores.json"
    return {s for s, v in json.loads(f.read_text()).items() if v >= PRIVACY_LINE} if f.exists() else None


def text_private(path: Path) -> set[str]:
    """Pictures textscan found full of writing, or holding a number shaped like a social security number."""
    return {r["sha"] for r in common.read_jsonl(path) if r.get("ssn") or r.get("chars", 0) >= WORDY}


LIVING = -0.01  # pets, dolls and statues fall below it, people above
A_PERSON = ["a photo of a person's face", "a photo of a baby's face", "a black and white portrait of a person",
            "a smiling woman", "a man's face"]
NOT_A_PERSON = ["a doll's head", "a mannequin", "a toy figurine", "a statue", "a mask",
                "a drawing of a face"]


def living_margins(app: Path, ids: list[str], model, preprocess, encode) -> dict[str, float]:
    """How much each wall picture looks like a living person rather than a doll or a pet."""
    import torch

    if not ids:
        return {}
    batch = torch.stack([preprocess(common.load_rgb(common.read_bytes(app / "f" / f"{p}.jpg"))) for p in ids])
    with torch.no_grad():
        v = model.encode_image(batch)
    v = (v / v.norm(dim=-1, keepdim=True)).cpu().numpy()
    m = (v @ encode(A_PERSON).T).max(axis=1) - (v @ encode(NOT_A_PERSON).T).max(axis=1)
    return dict(zip(ids, m.tolist()))


def only_living(people: list[dict], margin: dict[str, float]) -> list[dict]:
    keep = {p["id"] for p in people if margin.get(p["id"], 0.0) >= LIVING}
    return [{**p, "near": [n for n in p["near"] if n in keep], "likely": [n for n in p["likely"] if n in keep]}
            for p in people if p["id"] in keep]


def crowded(faces: list[ppl.Face]) -> set[int]:
    """Row numbers of faces whose circle would take in somebody else. Boxes are fractions of one picture, so the
    reach is judged in those fractions."""
    by_sha: dict[str, list[int]] = {}
    for i, f in enumerate(faces):
        by_sha.setdefault(f.sha, []).append(i)
    out = set()
    for rows in by_sha.values():
        for i in rows:
            x, y, w, h = faces[i].box
            reach_x, reach_y = w * 0.9, h * 0.9
            for j in rows:
                u, v, s, t = faces[j].box
                if j != i and abs(u + s / 2 - x - w / 2) < reach_x + s / 4 and abs(v + t / 2 - y - h / 2) < reach_y + t / 4:
                    out.add(i)
    return out


def natural(rgb: np.ndarray) -> bool:
    """Skin in ordinary light (or a black and white print): not blue, not flooded red, neither dark nor blown out."""
    r, g, b = (float(v) for v in np.asarray(rgb).reshape(-1, 3).mean(axis=0))
    if not 55 <= (r + g + b) / 3 <= 210:
        return False
    return max(r, g, b) - min(r, g, b) < 8 or (r >= g >= b * 0.85 and b * 1.04 <= r <= g * 1.7)


def wall_face(faces: list[ppl.Face], rows: list[int], shared: set[int], fits=None, tries: int = 25) -> int:
    """The best sure face that has its circle to itself and, given `fits`, looks right in it; failing that,
    the best face."""
    alone = [i for i in rows if i not in shared and ppl.is_sure(faces[i])]
    pool = list(alone or rows)
    for _ in range(min(tries, len(pool)) if fits else 0):
        best = ppl.best_face(faces, pool)
        if fits(best):
            return best
        pool.remove(best)
        if not pool:
            break
    return ppl.best_face(faces, alone or rows)


def name_people(people: list[dict], names: dict[str, list[str]]) -> list[dict]:
    """The people you want named from the start (WORK/ml/names.json: {name: [pile ids]}): their piles become one, under
    the first id listed that exists, and they lead the wall in the order written. Ids that are gone are ignored."""
    by_id = {p["id"]: p for p in people}
    moved: dict[str, str] = {}
    named = []
    for name, ids in names.items():
        found = [by_id[i] for i in ids if i in by_id]
        if not found:
            continue
        keep = found[0]["id"]
        moved.update({p["id"]: keep for p in found})
        named.append({**found[0], "name": name, "shas": sorted({s for p in found for s in p["shas"]}),
                      "faces": sum(p["faces"] for p in found)})
    out = named + [p for p in people if p["id"] not in moved]

    def links(p: dict, key: str) -> list[str]:
        return [i for i in dict.fromkeys(moved.get(n, n) for n in p.get(key, [])) if i != p["id"]]

    return [{**p, "near": links(p, "near"), "likely": links(p, "likely")} for p in out]


def keep_apart(people: list[dict], pairs: list[list[str]]) -> list[dict]:
    """Pairs looked at and found to be two people (WORK/ml/apart.json) leave the 'likely' lists for good."""
    apart = {frozenset(p) for p in pairs}
    return [{**p, "likely": [o for o in p["likely"] if frozenset((p["id"], o)) not in apart]} for p in people]


def by_eye(people: list[dict], same: list[list[str]], hide: list[str]) -> list[dict]:
    """What a look at the wall found: piles that are one person (WORK/ml/same.json) become one, under the first id;
    piles that are no face (hide.json) go. Biggest first again."""
    merged = name_people(people, {f"same {n}": ids for n, ids in enumerate(same)})
    out = [{k: v for k, v in p.items() if k != "name"} for p in merged if p["id"] not in hide]
    return sorted(out, key=lambda p: (-len(p["shas"]), p["id"]))


def answered(edits: dict) -> set[str]:
    """Every pile somebody has said something about in the app (CONTRACT 9)."""
    ids = set(edits.get("names", {})) | set(edits.get("hidden", []))
    ids |= set(edits.get("same", {})) | set(edits.get("same", {}).values())
    return ids | {i for pair in edits.get("apart", []) for i in pair.split()}


def pin(faces: list[ppl.Face], groups: list[list[int]], table: dict[str, str], keep: set[str]) -> list[list[int]]:
    """An answered pile keeps the faces it had when it was answered, however the next clustering cuts them.
    New faces stay with whatever cluster found them; a cluster that is mostly that pile's lends them to it."""
    if not keep:
        return groups
    held: dict[str, list[int]] = {}
    for i, f in enumerate(faces):
        if table.get(f.id) in keep:
            held.setdefault(table[f.id], []).append(i)
    taken = {i for rows in held.values() for i in rows}
    out = []
    for g in groups:
        rest = [i for i in g if i not in taken]
        owners = [table[faces[i].id] for i in g if i in taken]
        if len(set(owners)) == 1 and len(owners) * 2 > len(g):
            held[owners[0]] += rest
        elif rest:
            out.append(rest)
    return out + [sorted(rows) for rows in held.values()]


def walk_pictures(shas: list[str], year, score: dict[str, int], solo: set[str], face: str, most: int = 6) -> list[str]:
    """Other pictures of one person for "Who is this?": shown ones only, spread over the years, oldest first, and
    of each year the one with fewest other people, then the best."""
    by_year: dict = {}
    for s in shas:
        if s != face and score.get(s, 0) >= PRIVACY_LINE:
            by_year.setdefault(year(s) or 9999, []).append(s)
    for pool in by_year.values():
        pool.sort(key=lambda s: (s in solo, score[s], s))
    years = sorted(by_year)
    if len(years) > most:
        years = [years[k * (len(years) - 1) // (most - 1)] for k in range(most)]
    picked: list[str] = []
    while len(picked) < most and any(by_year[y] for y in years):
        picked += [by_year[y].pop() for y in years if by_year[y]][:most - len(picked)]
    return sorted(picked, key=lambda s: (year(s) or 9999, s))


READ_ANSWERS = ("f=$(sudo -n sh -c 'ls -t /Users/*/Library/\"Application Support/Family Photos/edits.json\" 2>/dev/null | head -1'); "
             '[ -z "$f" ] || sudo -n cat "$f"')  # the newest one on the family Mac

READ_HERE = 'f="${FAMILY_PHOTOS_EDITS:-$HOME/Library/Application Support/Family Photos/edits.json}"; [ ! -f "$f" ] || cat "$f"'


def family_answers(copy: Path) -> dict | None:
    """What the family has told the app, read (never written) on the family Mac, or on this one when there is no other. `copy` keeps the last good read. None = the read
    failed, which is not the same as "nobody has said anything"."""
    try:
        got = subprocess.run((["ssh", "-o", "ConnectTimeout=5", "-o", "BatchMode=yes", settings.HOST, READ_ANSWERS] if settings.HOST
                              else ["sh", "-c", READ_HERE]),
                             capture_output=True, text=True, timeout=20)
        if got.returncode == 0:
            if not got.stdout.strip():
                return {}
            edits = json.loads(got.stdout)
            write_atomic(copy, edits)
            return edits
        print(f"the answers were not read: {got.stderr.strip()[:80]}")
    except (subprocess.TimeoutExpired, json.JSONDecodeError) as e:
        print(f"the answers were not read: {type(e).__name__}")
    return None


def may_publish(pinned_from: set[str] | None, kept: set[str], now: dict | None) -> bool:
    """A new people file goes out only if the answers were read before pinning and nothing has been added since."""
    return pinned_from is not None and now is not None and answered(now) <= kept


def focus(faces: list[ppl.Face], turned: set[str] = frozenset()) -> dict[str, list[int]]:
    """CONTRACT 6b: per picture, where the faces start and end down the upright picture, in percent."""
    boxes: dict[str, list] = {}
    for f in faces:
        if f.clear and f.sha not in turned:
            boxes.setdefault(f.sha, []).append(f.box)
    out = {}
    for sha, found in boxes.items():
        tallest = max(b[3] for b in found)
        real = [b for b in found if b[3] >= tallest / 4]
        out[sha] = [round(min(b[1] for b in real) * 100), round(max(b[1] + b[3] for b in real) * 100)]
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--app", type=Path, default=common.APP)
    ap.add_argument("--work", type=Path, default=common.WORK)
    ap.add_argument("--join", type=float, default=ppl.JOIN)
    ap.add_argument("--least", type=int, default=ppl.MIN_PICTURES)
    a = ap.parse_args()
    ml = a.work / "ml"

    faces, vec = load_faces(ml / "faces.jsonl")
    shas, images = load_shards(ml / "clip")
    faces, vec, shas, images = only(common.library_shas(a.work), faces, vec, shas, images)
    all_faces = faces  # a neighbour counts even if their own picture of record is held back
    tf = a.work / "turns.json"
    write_atomic(a.work / "focus.json", focus(faces, set(json.loads(tf.read_text())) if tf.exists() else set()))
    safe = shown_shas(a.work)  # not judged = not shown, same as the walls
    keep = [i for i, f in enumerate(faces) if safe is None or f.sha in safe]
    faces, vec = [faces[i] for i in keep], vec[keep]
    groups = ppl.cluster(faces, vec, a.join, a.least)
    table_file = ml / "face_ids.json"
    table = json.loads(table_file.read_text()) if table_file.exists() else {}
    groups = [g for g in groups if ppl.is_sure(faces[ppl.best_face(faces, g)])]
    copy = ml / "answers_copy.json"
    said = family_answers(copy)
    pinned_from = None if said is None else answered(said)
    if said is None:  # still pin what we knew, though nothing will be written
        said = json.loads(copy.read_text()) if copy.exists() else {}
    kept = answered(said)
    groups = pin(faces, groups, table.get("faces", {}), kept)
    ids, table = ppl.assign_ids(faces, groups, table)
    shared = crowded(all_faces)
    face_of: dict[str, str] = {}
    picks = ml / "covers.json"
    chosen = json.loads(picks.read_text()) if picks.exists() else {}
    turns_file = a.work / "turns.json"
    turned = json.loads(turns_file.read_text()) if turns_file.exists() else {}
    row_of = {f.id: i for i, f in enumerate(all_faces)}
    for pid, g in zip(ids, groups):
        best = wall_face(all_faces, [row_of[faces[i].id] for i in g], shared, lambda i: natural(face_pixels(a.app, all_faces[i])))
        best = row_of.get(chosen.get(pid), best)  # a circle picked by hand (WORK/ml/covers.json)
        face_of[pid] = all_faces[best].sha
        save_cover(a.app, all_faces[best], a.app / "f" / f"{pid}.jpg", turned.get(all_faces[best].sha, 0))
    people = people_list(faces, groups, ids, ppl.nearest(vec, groups, ids))
    same = dict(zip(ids, ppl.likely(faces, vec, groups, ids)))
    people = [{**p, "likely": same[p["id"]]} for p in people]

    model, preprocess, tokenizer, device = load_model("cpu")  # the GPU belongs to one pass at a time

    def encode(words: list[str]) -> np.ndarray:
        return subj.text_vectors(model, tokenizer, device, words)

    people = only_living(people, living_margins(a.app, ids, model, preprocess, encode))
    looked = lambda f: json.loads((ml / f).read_text()) if (ml / f).exists() else []
    # what the family said outranks everything: never merge or hide an answered pile
    people = by_eye(people, [g for g in looked("same.json") if not kept.intersection(g[1:])],
                    [i for i in looked("hide.json") if i not in kept])
    names = ml / "names.json"
    people = name_people(people, json.loads(names.read_text()) if names.exists() else {})
    told = ml / "apart.json"
    people = keep_apart(people, json.loads(told.read_text()) if told.exists() else [])
    res = {r["sha"]: r for r in common.read_jsonl(a.work / "results.jsonl") if "error" not in r}
    year = lambda s: int(y) if (y := str(res.get(s, {}).get("exif") or "")[:4]).isdigit() and y > "1900" else None
    before = a.work / "scores.json"
    score = json.loads(before.read_text()) if before.exists() else {}
    in_picture: dict[str, int] = {}
    for f in all_faces:
        if f.clear:
            in_picture[f.sha] = in_picture.get(f.sha, 0) + 1
    solo = {s for s, n in in_picture.items() if n == 1}
    people = [{**p, "walk": [s[:16] for s in walk_pictures(p["shas"], year, score, solo, face_of.get(p["id"], ""))]}
              for p in people]
    if may_publish(pinned_from, kept, family_answers(copy)):
        write_atomic(table_file, table)
        drop_old_covers(a.app, [p["id"] for p in people])
        write_atomic(a.work / "people.json", {"people": people})
    else:
        print("people.json left as it was: the answers could not be read, or somebody answered during this run")
    print(f"faces {len(faces)}, people {len(people)}: {[len(p['shas']) for p in people[:30]]}")

    if not shas:
        for name, empty in (("subjects", []), ("words", {})):
            write_atomic(a.work / f"{name}.json", {name: empty})
        write_atomic(a.work / "scores.json", {})
        return 0
    with_faces = frozenset(f.sha for f in faces if f.clear)
    margin_of = subj.score_all(images, encode)
    people = (images @ encode(PEOPLE).T).max(axis=1) - (images @ encode(NOBODY).T).max(axis=1)
    graphic = (images @ encode(GRAPHICS).T).max(axis=1) - (images @ encode(PHOTOS).T).max(axis=1)
    paper = "Papers and screenshots"
    margin_of[paper] = paper_margin(margin_of[paper], graphic, people)
    sens = (images @ encode(DOCUMENTS).T).max(axis=1) - (images @ encode(NOT_DOCUMENTS).T).max(axis=1)
    written = text_private(a.work / "ml" / "text.jsonl")
    hidden = private(sens, margin_of[paper], people) | np.array([s in written for s in shas])
    margin_of[paper] = np.where(hidden, 1.0, margin_of[paper])  # off every other album too
    albums = subj.worth_showing(subj.albums(margin_of, shas, with_faces))
    write_atomic(a.work / "subjects.json", {"subjects": albums})
    for s in albums:
        print(f"  {s['name']}: {len(s['shas'])}")

    neutral = encode(subj.NEUTRAL)
    words = vocabulary.all_words()
    vectors = np.concatenate([encode([f"a photo of {w}" for w in words[k:k + 256]]) for k in range(0, len(words), 256)])
    plain = (images @ neutral.T).max(axis=1)
    found = {}
    for k in range(0, len(words), 128):
        sims = images @ vectors[k:k + 128].T
        for j, word in enumerate(words[k:k + 128]):
            score = np.where(sims[:, j] >= WORD_FLOOR, sims[:, j] - plain, -1.0)
            hit = subj.best_first(score, subj.needed(WORD_SURE), WORD_MOST)
            if len(hit):
                found[word] = [shas[i] for i in hit]
    write_atomic(a.work / "words.json", {"words": found})
    print(f"words with pictures: {len(found)} of {len(words)}")

    good, bad = encode(GOOD), encode(BAD)
    quality = (images @ good.T).max(axis=1) - (images @ bad.T).max(axis=1)
    count: dict[str, int] = {}
    for f in faces:
        if f.clear:
            count[f.sha] = count.get(f.sha, 0) + 1
    faced = np.array([s in with_faces for s in shas])
    lift = cover_lift(people, margin_of["Houses and property"], faced)
    write_atomic(a.work / "scores.json", picture_scores(shas, quality, count, lift, hidden))
    print(f"private (under {PRIVACY_LINE}): {int(hidden.sum())}")
    print(f"scored {len(shas)} pictures")
    return 0


if __name__ == "__main__":
    sys.exit(main())
