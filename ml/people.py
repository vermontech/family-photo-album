"""Group the faces into people, and give each person an id that stays.

Grouping (recomputed every time, never edited):
  1. clear faces first: closest pairs join while the two groups' average faces still agree, and
     two faces from the same picture never land in one person.
  2. blurry or tiny faces are then attached to the nearest person, or left out.

The names people type hang on the ids (they live in edits.json), so an id follows its FACES: after a
re-grouping, the group holding most of an old person's faces gets that person's id, and a new group
gets a number never used before. Splitting one person in two is cheaper for the family than un-mixing two.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

import numpy as np

JOIN = 0.52      # average faces must be this alike to join two groups
ATTACH = 0.45    # a weak face must be this close to a person's average
NEIGHBOUR = 0.45  # pairs below this are never considered
CLEAR_PX, CLEAR_SCORE, CLEAR_NORM = 48, 0.65, 17.0
MIN_PICTURES = 8   # smaller groups are strangers in the background
SURE_PX, SURE_SCORE, FRONTAL = 64, 0.75, 0.6   # the face good enough to stand for a person
LIKELY = 0.45      # average faces this alike are offered as probably the same person


@dataclass
class Face:
    id: str       # "<sha16>:<n>"
    sha: str
    px: int
    score: float
    norm: float
    box: list = field(default_factory=list)
    front: float = 1.0

    @property
    def clear(self) -> bool:
        return self.px >= CLEAR_PX and self.score >= CLEAR_SCORE and self.norm >= CLEAR_NORM


def neighbour_pairs(vec: np.ndarray, floor: float = NEIGHBOUR, k: int = 60, block: int = 2000) -> list[tuple]:
    """(similarity, a, b) for each face's k closest faces above the floor, most alike first."""
    pairs: dict[tuple[int, int], float] = {}
    for start in range(0, len(vec), block):
        sims = vec[start:start + block] @ vec.T
        for row, line in enumerate(sims):
            a = start + row
            near = np.flatnonzero(line >= floor)
            if len(near) > k + 1:
                near = near[np.argpartition(line[near], -(k + 1))[-(k + 1):]]
            for b in near:
                if b != a:
                    pairs[(min(a, int(b)), max(a, int(b)))] = float(line[b])
    return sorted(((s, a, b) for (a, b), s in pairs.items()), key=lambda p: (-p[0], p[1], p[2]))


def group(vec: np.ndarray, shas: list[str], join: float = JOIN) -> list[list[int]]:
    """Groups of face row numbers. Deterministic: same faces in, same groups out."""
    parent = list(range(len(vec)))
    total = vec.astype(np.float64).copy()
    pictures = [{s} for s in shas]
    members = [[i] for i in range(len(vec))]

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    pairs = neighbour_pairs(vec)
    for _ in range(3):  # groups that grew get another look at each other
        joined = 0
        for _, a, b in pairs:
            x, y = root(a), root(b)
            if x == y:
                continue
            if len(members[x]) < len(members[y]):
                x, y = y, x
            if not pictures[y].isdisjoint(pictures[x]):
                continue
            if total[x] @ total[y] < join * np.linalg.norm(total[x]) * np.linalg.norm(total[y]):
                continue
            parent[y] = x
            total[x] += total[y]
            pictures[x] |= pictures[y]
            members[x] += members[y]
            joined += 1
        if not joined:
            break
    return [sorted(members[i]) for i in range(len(vec)) if root(i) == i]


def cluster(faces: list[Face], vec: np.ndarray, join: float = JOIN, least: int = MIN_PICTURES) -> list[list[int]]:
    """Every person with at least `least` pictures, biggest first, as row numbers into faces."""
    clear = [i for i, f in enumerate(faces) if f.clear]
    groups = [[clear[i] for i in g] for g in group(vec[clear], [faces[i].sha for i in clear], join)]
    groups = [g for g in groups if len({faces[i].sha for i in g}) >= max(3, least // 3)]
    if not groups:
        return []
    centre = np.stack([vec[g].sum(axis=0) for g in groups])
    centre /= np.linalg.norm(centre, axis=1, keepdims=True)
    weak = [i for i, f in enumerate(faces) if not f.clear]
    taken = [{faces[i].sha for i in g} for g in groups]
    for start in range(0, len(weak), 2000):
        rows = weak[start:start + 2000]
        sims = vec[rows] @ centre.T
        for i, line in zip(rows, sims):
            best = int(line.argmax())
            if line[best] >= ATTACH and faces[i].sha not in taken[best]:
                groups[best].append(i)
                taken[best].add(faces[i].sha)
    groups = [sorted(g) for g in groups if len({faces[i].sha for i in g}) >= least]
    return sorted(groups, key=lambda g: (-len({faces[i].sha for i in g}), faces[g[0]].id))


def best_face(faces: list[Face], rows: list[int]) -> int:
    """The face that goes on the People wall."""
    return max(rows, key=lambda i: (is_sure(faces[i]), faces[i].clear, faces[i].front >= FRONTAL,
                                    faces[i].norm * min(faces[i].px, 200), faces[i].id))


def is_sure(face: Face) -> bool:
    """Plainly a face: large and confidently found. A pile without one is statues and reflections."""
    return face.clear and face.px >= SURE_PX and face.score >= SURE_SCORE


def likely(faces: list[Face], vec: np.ndarray, groups: list[list[int]], ids: list[str],
           cut: float = LIKELY) -> list[list[str]]:
    """Per person, who is PROBABLY the same, best first. Two people seen in one picture are never offered."""
    if not groups:
        return []
    centre = np.stack([vec[g].sum(axis=0) for g in groups])
    centre /= np.linalg.norm(centre, axis=1, keepdims=True)
    sims = centre @ centre.T
    seen = [{faces[i].sha for i in g} for g in groups]
    return [[ids[j] for j in np.argsort(-line, kind="stable")
             if j != k and line[j] >= cut and seen[k].isdisjoint(seen[j])] for k, line in enumerate(sims)]


def assign_ids(faces: list[Face], groups: list[list[int]], table: dict) -> tuple[list[str], dict]:
    """(one id per group, new table). table = {"next": 7, "faces": {face id: person id}}."""
    old = dict(table.get("faces", {}))
    number = int(table.get("next", 1))
    claims = []
    for g, rows in enumerate(groups):
        for pid, n in Counter(old[faces[i].id] for i in rows if faces[i].id in old).items():
            claims.append((-n, pid, g))
    ids: list[str] = [""] * len(groups)
    used: set[str] = set()
    for _, pid, g in sorted(claims):
        if not ids[g] and pid not in used:
            ids[g] = pid
            used.add(pid)
    for g in range(len(groups)):
        if not ids[g]:
            ids[g] = f"p{number:04d}"
            number += 1
    for pid, rows in zip(ids, groups):
        old.update({faces[i].id: pid for i in rows})
    return ids, {"next": number, "faces": old}


def nearest(vec: np.ndarray, groups: list[list[int]], ids: list[str], most: int = 12) -> list[list[str]]:
    """For each person, the ids of the people whose average face is most alike, closest first."""
    if len(groups) < 2:
        return [[] for _ in groups]
    centre = np.stack([vec[g].sum(axis=0) for g in groups])
    centre /= np.linalg.norm(centre, axis=1, keepdims=True)
    sims = centre @ centre.T
    np.fill_diagonal(sims, -2.0)
    return [[ids[j] for j in np.argsort(-line, kind="stable")[:min(most, len(groups) - 1)]] for line in sims]
