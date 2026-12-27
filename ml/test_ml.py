"""Faces and subjects. Made-up vectors and pictures only; no model is loaded.

  .venv/bin/python -m pytest -q test_ml.py
"""
from __future__ import annotations

import json
from types import SimpleNamespace

import numpy as np
import pytest

import common
import faces as fc
import make_groups
import people as ppl
import subjects as subj
import vocabulary
from embed import load_shards, save_shard

DIM = 512
RNG = np.random.default_rng(7)


def unit(v: np.ndarray) -> np.ndarray:
    return (v / np.linalg.norm(v)).astype(np.float32)


def someone(centre: np.ndarray, spread: float = 0.5) -> np.ndarray:
    return unit(centre + spread * unit(RNG.standard_normal(DIM)))


def family(counts: list[int], px: int = 120, norm: float = 22.0):
    centres = [unit(RNG.standard_normal(DIM)) for _ in counts]
    faces, vecs, truth = [], [], []
    for who, n in enumerate(counts):
        for k in range(n):
            sha = f"{who:02d}{k:014d}"
            faces.append(ppl.Face(f"{sha}:0", sha, px, 0.9, norm, [0.1, 0.1, 0.2, 0.2]))
            vecs.append(someone(centres[who]))
            truth.append(who)
    return faces, np.stack(vecs), truth, centres


def test_three_people_come_out_as_three_biggest_first():
    faces, vec, truth, _ = family([15, 40, 22])
    groups = ppl.cluster(faces, vec, least=12)
    assert [len(g) for g in groups] == [40, 22, 15]
    assert all(len({truth[i] for i in g}) == 1 for g in groups)


def test_two_faces_in_one_picture_never_become_one_person():
    faces, vec, _, centres = family([20])
    twin = ppl.Face("shared:1", faces[0].sha, 120, 0.9, 22.0)
    groups = ppl.cluster(faces + [twin], np.vstack([vec, someone(centres[0])]), least=12)
    for g in groups:
        shas = [(faces + [twin])[i].sha for i in g]
        assert len(shas) == len(set(shas))


def test_small_groups_are_not_people():
    faces, vec, _, _ = family([30, 4])
    assert [len(g) for g in ppl.cluster(faces, vec, least=12)] == [30]


def test_a_weak_face_attaches_but_cannot_start_a_person():
    faces, vec, _, centres = family([20])
    weak = [ppl.Face(f"w{k}:0", f"w{k}", 20, 0.6, 9.0) for k in range(30)]
    near = [someone(centres[0]) for _ in range(5)]
    far = unit(RNG.standard_normal(DIM))
    others = [someone(far) for _ in range(25)]
    groups = ppl.cluster(faces + weak, np.vstack([vec, *near, *others]), least=12)
    assert [len(g) for g in groups] == [25]


def test_no_faces_at_all():
    assert ppl.cluster([], np.zeros((0, DIM), np.float32)) == []


def test_grouping_is_the_same_every_time():
    faces, vec, _, _ = family([18, 25])
    assert ppl.cluster(faces, vec) == ppl.cluster(faces, vec)


def test_ids_follow_their_faces_through_a_regroup():
    faces, vec, _, _ = family([30, 20, 14])
    groups = ppl.cluster(faces, vec)
    ids, table = ppl.assign_ids(faces, groups, {})
    assert ids == ["p0001", "p0002", "p0003"] and table["next"] == 4
    again, _ = ppl.assign_ids(faces, list(reversed(groups)), table)
    assert again == list(reversed(ids))


def test_a_split_person_keeps_the_id_on_the_bigger_half_and_numbers_are_never_reused():
    faces, _, _, _ = family([30, 20])
    _, table = ppl.assign_ids(faces, [list(range(30)), list(range(30, 50))], {})
    ids, table = ppl.assign_ids(faces, [list(range(10)), list(range(10, 30))], table)
    assert ids == ["p0003", "p0001"]
    ids, _ = ppl.assign_ids(faces, [list(range(30, 50))], table)
    assert ids == ["p0002"]  # gone for a run, back with the same id


def test_two_old_people_joined_into_one_keep_the_bigger_id():
    faces, _, _, _ = family([30, 20])
    _, table = ppl.assign_ids(faces, [list(range(30)), list(range(30, 50))], {})
    ids, table = ppl.assign_ids(faces, [list(range(50))], table)
    assert ids == ["p0001"] and table["next"] == 3


def test_no_names_and_the_contract_shape():
    faces, vec, _, _ = family([30, 20])
    groups = ppl.cluster(faces, vec)
    ids, _ = ppl.assign_ids(faces, groups, {})
    out = make_groups.people_list(faces, groups, ids, ppl.nearest(vec, groups, ids))
    assert [set(p) for p in out] == [{"id", "shas", "faces", "near"}] * 2
    assert [p["near"] for p in out] == [["p0002"], ["p0001"]]
    assert [p["faces"] for p in out] == [30, 20] and len(out[0]["shas"]) == 30


def test_face_record_keeps_good_faces_and_clips_to_the_picture():
    good = SimpleNamespace(det_score=0.9, bbox=np.array([-10, 20, 110, 220]), embedding=np.full(DIM, 1.0))
    faint = SimpleNamespace(det_score=0.3, bbox=np.array([0, 0, 50, 50]), embedding=np.full(DIM, 1.0))
    line = fc.record("abc", 1000, 500, [good, faint])
    assert len(line["faces"]) == 1
    face = line["faces"][0]
    assert face["box"] == [0.0, 0.04, 0.11, 0.4] and face["px"] == 110
    assert np.linalg.norm(fc.unpack(face["emb"])) == pytest.approx(1.0, abs=0.01)


@pytest.mark.parametrize("box", [[0, 0, 0.3, 0.3], [0.8, 0.8, 0.2, 0.2], [0.0, 0.0, 1.0, 1.0]])
def test_face_crop_is_square_and_inside(box):
    left, top, right, bottom = make_groups.crop_box(box, 2000, 1000)
    assert 0 <= left < right <= 2000 and 0 <= top < bottom <= 1000
    assert abs((right - left) - (bottom - top)) <= 1


def test_ready_pictures_skips_broken_lines_errors_and_repeats(tmp_path):
    f = tmp_path / "results.jsonl"
    f.write_text('{"sha": "a", "w": 1}\n{"sha": "b", "error": "x"}\n{"sha": "a", "w": 2}\n{"sha": "c", "w')
    assert common.ready_pictures(f) == [{"sha": "a", "w": 2}]
    assert common.ready_pictures(tmp_path / "missing") == []


def test_follow_gives_only_new_pictures(tmp_path, monkeypatch):
    f = tmp_path / "results.jsonl"
    f.write_text("".join(json.dumps({"sha": s}) + "\n" for s in "abcde"))
    got = [[r["sha"] for r in part] for part in common.follow(f, {"b"}, tmp_path, 2, wait=False)]
    assert got == [["a", "c"], ["d", "e"]]


def test_follow_stops_with_3_when_the_drive_is_gone(tmp_path):
    f = tmp_path / "results.jsonl"
    f.write_text('{"sha": "a"}\n')
    with pytest.raises(SystemExit) as stop:
        list(common.follow(f, set(), tmp_path / "gone", 2, wait=False))
    assert stop.value.code == 3


def test_shards_round_trip_and_ignore_a_half_written_piece(tmp_path):
    save_shard(tmp_path, 0, ["a", "b"], [np.eye(2, 768)])
    (tmp_path / "00001.part.npz").write_bytes(b"half")
    shas, vec = load_shards(tmp_path)
    assert shas == ["a", "b"] and vec.shape == (2, 768)
    assert load_shards(tmp_path / "empty")[0] == []


def test_subject_wins_only_when_clearly_more_than_a_snapshot():
    subject, neutral = np.eye(3, dtype=np.float32)[0], np.eye(3, dtype=np.float32)[1:]
    images = np.array([[0.30, 0.20, 0.0], [0.20, 0.30, 0.0], [0.33, 0.20, 0.0], [0.21, 0.20, 0.0]], np.float32)
    m = subj.margins(images, subject, neutral)
    assert list(subj.best_first(m, subj.needed(0.9))) == [2, 0]
    assert list(subj.best_first(m, subj.needed(0.9), limit=1)) == [2]
    assert list(subj.best_first(m, 1.0)) == []


def test_every_subject_has_plain_ascii_words_and_a_stable_id():
    ids = [subj.slug(n) for n in subj.SUBJECTS]
    assert len(ids) == len(set(ids)) and "papers" in ids
    for name, (prompts, sure) in subj.SUBJECTS.items():
        assert name.isascii() and prompts and all(p.isascii() for p in prompts)
        assert 0.5 <= sure < 1


def test_search_words_are_lower_case_unique_and_plenty():
    w = vocabulary.all_words()
    assert 1500 <= len(w) <= 3000 and len(w) == len(set(w))
    assert all(x == x.lower() and x.isascii() and x == x.strip() for x in w)
    assert {"sunset", "bicycle", "red dress"} <= set(w)


def test_scores_run_0_to_100_and_faces_help():
    quality = np.array([0.0, 0.0, 0.05, -0.05])
    s = make_groups.picture_scores(["a", "b", "c", "d"], quality, {"b": 2})
    assert s["d"] < s["a"] < s["b"] and s["d"] < s["c"]
    assert all(0 <= v <= 100 for v in s.values())
    assert make_groups.picture_scores([], np.zeros(0), {}) == {}


def test_thumbnails_come_from_the_ssd_when_it_has_them(tmp_path):
    sha = "ab" * 32
    stage, app = tmp_path / "stage", tmp_path / "app"
    assert common.thumb_path(stage, app, sha) == app / "t" / "ab" / f"{sha[:16]}.jpg"
    here = stage / "t" / "ab" / f"{sha[:16]}.jpg"
    here.parent.mkdir(parents=True)
    here.write_bytes(b"x")
    assert common.thumb_path(stage, app, sha) == here


def test_while_the_pass_runs_only_usable_pictures_are_taken(tmp_path, monkeypatch):
    f = tmp_path / "results.jsonl"
    f.write_text("".join(json.dumps({"sha": s}) + "\n" for s in "abc"))
    running = iter([True, False])
    monkeypatch.setattr(common, "thumbnail_pass_running", lambda: next(running))
    monkeypatch.setattr(common.time, "sleep", lambda s: None)
    got = [[r["sha"] for r in part] for part in
           common.follow(f, set(), tmp_path, 5, wait=True, usable=lambda r: r["sha"] == "b")]
    assert got == [["b"], ["a", "c"]]


def test_a_paper_is_filed_as_a_paper_and_nowhere_else():
    margin_of = {"Dogs": np.array([0.10, 0.05, -0.10]), "Papers and screenshots": np.array([0.08, -0.1, -0.1])}
    got = {a["id"]: a["shas"] for a in subj.albums(margin_of, ["flyer", "dog", "lake"])}
    assert got == {"dogs": ["dog"], "papers": ["flyer"]}


def test_near_lists_the_closest_first_never_itself_and_at_most_12():
    vec = np.array([[1, 0, 0], [0.9, 0.4, 0], [0, 1, 0]] + [[0, 0, 1]] * 14, np.float32)
    ids = [f"p{n}" for n in range(len(vec))]
    near = ppl.nearest(vec, [[i] for i in range(len(vec))], ids)
    assert near[0][:2] == ["p1", "p2"] and all(len(n) == 12 and ids[i] not in n for i, n in enumerate(near))
    assert ppl.nearest(vec, [[0]], ["p0"]) == [[]]


def test_a_listing_with_a_face_in_it_stays_out_of_houses():
    margin_of = {"Houses and property": np.array([0.10, 0.09])}
    got = subj.albums(margin_of, ["empty", "family"], frozenset({"family"}))
    assert got == [{"id": "houses", "name": "Houses and property", "shas": ["empty"]}]


def test_the_library_is_what_the_pipeline_says_it_is(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    rows = [{"path": p, "bytes": 9, "mtime": 1.0, "ext": "jpg", "kind": "photo"}
            for p in ("Pictures/Lake/a.jpg", "$RECYCLE.BIN/S-1/$Rabc.jpg", "Pictures/Lake/b.jpg")]
    (work / "manifest.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (work / "verify.jsonl").write_text(json.dumps({"path": rows[0]["path"], "ok": True, "dst": {"sha": "A"}}) + "\n")
    (work / "hashes.jsonl").write_text(json.dumps({"path": rows[1]["path"], "sha": "B"}) + "\n"
                                       + json.dumps({"path": rows[2]["path"], "sha": "C"}) + "\n")
    assert common.library_shas(work) == {"A", "C"}


def test_bin_pictures_never_reach_the_walls(tmp_path):
    faces, vec, _, _ = family([3, 2])
    wanted = {f.sha for f in faces[:3]}
    got_faces, got_vec, shas, images = make_groups.only(wanted, faces, vec, [faces[0].sha, faces[4].sha], np.eye(2))
    assert len(got_faces) == len(got_vec) == 3 and shas == [faces[0].sha] and len(images) == 1


def test_only_stale_person_covers_are_removed(tmp_path):
    (tmp_path / "f").mkdir()
    for name in ("p0001.jpg", "p0002.jpg", "keep.txt"):
        (tmp_path / "f" / name).write_bytes(b"x")
    make_groups.drop_old_covers(tmp_path, ["p0002"])
    assert sorted(f.name for f in (tmp_path / "f").iterdir()) == ["keep.txt", "p0002.jpg"]


def test_clip_art_that_is_only_slightly_paper_like_is_not_an_animal():
    margin_of = {"Horses and farm animals": np.array([0.06, 0.06]), "Papers and screenshots": np.array([-0.013, -0.048])}
    got = subj.albums(margin_of, ["clipart", "horse"])
    assert got == [{"id": "horses-and-farm-animals", "name": "Horses and farm animals", "shas": ["horse"]}]


def test_an_album_of_one_or_two_is_not_shown_but_the_hiding_ones_always_are():
    def album(name, n):
        return {"id": subj.slug(name), "name": name, "shas": [str(i) for i in range(n)]}

    got = subj.worth_showing([album("Cats", 1), album("Sports", 3), album("Papers and screenshots", 1),
                              album("Houses and property", 2)])
    assert [a["name"] for a in got] == ["Sports", "Papers and screenshots", "Houses and property"]


def test_a_listing_never_stands_for_a_year_over_family_and_people_beat_scenery():
    quality = np.array([0.08, 0.01, 0.03])          # the house is the best-looking picture
    listing = np.array([0.0098, -0.10, -0.08])      # only just like a listing
    people = np.array([-0.05, 0.06, -0.05])
    got = make_groups.picture_scores(["house", "family", "lake"], quality, {}, make_groups.cover_lift(people, listing))
    assert got["family"] > got["lake"] > got["house"]


def test_a_face_keeps_a_kitchen_picture_from_being_marked_down():
    lift = make_groups.cover_lift(np.array([-0.05]), np.array([0.05]), np.array([True]))
    assert lift[0] == 0


def test_a_deck_or_a_poster_is_not_a_picture_of_people():
    likeness = np.array([0.0015, 0.0439, 0.060, 0.154])   # a deck, a card with a photo on it, a weak and a strong family cover
    lift = make_groups.cover_lift(likeness, np.full(4, -0.1))
    assert list(lift > 0) == [False, False, True, True]


def test_graphics_are_filed_as_paper_but_a_real_picture_of_people_needs_to_be_clearly_one():
    #                    logo   shop sign  baby by a printed pillow  couple by a sign  clip art filed already
    graphic = np.array([0.105, 0.039, 0.042, 0.026, -0.05])
    people = np.array([-0.10, -0.08, 0.12, 0.10, -0.10])
    paper = np.array([-0.10, -0.10, -0.10, -0.10, 0.030])
    got = make_groups.paper_margin(paper, graphic, people)
    assert list(got >= subj.needed(subj.SUBJECTS["Papers and screenshots"][1])) == [True, True, False, False, True]


def test_anything_like_a_document_is_private_even_with_a_face_on_it():
    #                    tax form  licence w/ face  form-ish no people  portrait leaning 0.003  logo filed as paper  lake
    sens = np.array([0.140, 0.020, 0.004, 0.003, -0.05, -0.05])
    paper = np.array([0.0, -0.1, -0.1, -0.1, 1.0, -0.1])
    people = np.array([-0.1, 0.10, -0.1, 0.10, -0.1, -0.1])
    assert list(make_groups.private(sens, paper, people)) == [True, True, True, False, True, False]


def test_private_scores_under_the_line_and_photos_spread_over_15_to_100_people_high_listings_low():
    shas = ["form", "house", "lake", "family"]
    lift = np.array([0.0, -1.0, 0.0, 0.5])
    got = make_groups.picture_scores(shas, np.array([0.9, 0.8, 0.1, 0.0]), {}, lift, np.array([True, False, False, False]))
    assert got == {"form": 0, "house": 15, "lake": 58, "family": 100}


def test_one_lone_photo_is_still_above_the_line():
    assert make_groups.picture_scores(["a"], np.array([0.0]), {})["a"] >= 15


def test_a_picture_full_of_text_or_with_a_number_like_an_ssn_is_private(tmp_path):
    rows = [{"sha": "form", "chars": 900, "ssn": False}, {"sha": "card", "chars": 30, "ssn": True},
            {"sha": "shirt", "chars": 20, "ssn": False}, {"sha": "broke", "error": True}]
    (tmp_path / "text.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    assert make_groups.text_private(tmp_path / "text.jsonl") == {"form", "card"}


def test_four_looks_agree_on_the_turn_and_doubt_writes_nothing():
    import turns

    sure = np.full((4, 4), 0.005)
    for r in range(4):
        sure[r, (1 + r) % 4] = 0.985          # really in class 1: 90 clockwise puts it right
    assert turns.decide(turns.agree(sure)) == 90
    assert turns.decide(turns.agree(np.full((4, 4), 0.25))) == 0
    upright = np.roll(sure, 1, axis=0)
    assert turns.decide(turns.agree(upright)) == 0


def test_the_little_classifier_learns_four_separable_classes():
    import turns

    y = np.tile(np.arange(4), 20)
    x = np.eye(4)[y] + RNG.normal(0, 0.05, (80, 4))
    assert (turns.probs(turns.fit(x, y), x).argmax(1) == y).all()


def test_likely_is_strict_and_never_two_people_from_one_picture():
    unit = lambda *v: np.array(v, np.float32) / np.linalg.norm(v)
    vec = np.stack([unit(1, 0, 0), unit(.5, .87, 0), unit(.6, 0, .8), unit(.3, -.95, 0)])
    faces = [ppl.Face("a:0", "one", 90, .9, 20), ppl.Face("b:0", "two", 90, .9, 20),
             ppl.Face("c:0", "one", 90, .9, 20), ppl.Face("d:0", "four", 90, .9, 20)]
    got = ppl.likely(faces, vec, [[0], [1], [2], [3]], ["p1", "p2", "p3", "p4"])
    assert got == [["p2"], ["p1"], [], []]     # p3 is alike but stands beside p1; p4 is only a bit alike


def test_the_wall_face_is_the_frontal_one_and_a_pile_needs_a_sure_face():
    side = ppl.Face("a:0", "a", 200, .9, 25, front=0.1)
    front = ppl.Face("b:0", "b", 120, .9, 22, front=0.9)
    assert ppl.best_face([side, front], [0, 1]) == 1
    assert ppl.is_sure(front)
    assert not ppl.is_sure(ppl.Face("c:0", "c", 40, .9, 22)) and not ppl.is_sure(ppl.Face("d:0", "d", 120, .66, 22))


def test_frontness_is_the_nose_between_the_eyes():
    import faces

    assert faces.frontness([[30, 40], [70, 40], [50, 60]]) == 1.0
    assert faces.frontness([[30, 40], [70, 40], [70, 60]]) == 0.0


def test_previews_are_read_in_folder_order():
    import faces

    got = list(faces.folder_order([[{"sha": "ff"}, {"sha": "00"}, {"sha": "7a"}]], size=2))
    assert [[r["sha"] for r in part] for part in got] == [["00", "7a"], ["ff"]]


def test_a_band_of_grown_ups_playing_is_not_kids_playing():
    kids, band = [1.0, 0.0], [0.0, 1.0]
    words = {"children playing": kids, "a young child having fun": kids, "kids on a playground": kids}
    encode = lambda said: np.array([words.get(w, band if w in subj.NOT["Kids playing"] else [-1.0, -1.0]) for w in said])
    images = np.array([[0.9, 0.1], [0.5, 0.8]])
    margin = subj.score_all(images, encode)["Kids playing"]
    assert margin[0] > 0 > margin[1]


def test_focus_is_the_top_and_bottom_of_the_real_faces_and_skips_tiny_ones_behind():
    big = ppl.Face("a:0", "a", 200, .9, 25, [0.1, 0.20, 0.2, 0.40])
    low = ppl.Face("a:1", "a", 150, .9, 22, [0.5, 0.50, 0.2, 0.30])
    crowd = ppl.Face("a:2", "a", 60, .9, 22, [0.5, 0.02, 0.05, 0.08])
    smudge = ppl.Face("b:0", "b", 30, .6, 9, [0.5, 0.5, 0.1, 0.1])
    assert make_groups.focus([big, low, crowd, smudge]) == {"a": [20, 80]}
    assert make_groups.focus([big], turned={"a"}) == {}


def test_a_doll_or_a_dog_is_not_a_person_and_nobody_links_to_it():
    people = [{"id": "p1", "near": ["p2"], "likely": ["p2"]}, {"id": "p2", "near": ["p1"], "likely": []}]
    got = make_groups.only_living(people, {"p1": 0.03, "p2": -0.04})
    assert got == [{"id": "p1", "near": [], "likely": []}]


def test_the_circle_prefers_a_shot_with_nobody_else_inside_it():
    couple = ppl.Face("a:0", "a", 300, .9, 28, [0.30, 0.30, 0.20, 0.20])
    partner = ppl.Face("a:1", "a", 300, .9, 28, [0.50, 0.30, 0.20, 0.20])
    solo = ppl.Face("b:0", "b", 100, .9, 20, [0.40, 0.40, 0.20, 0.20])
    faces = [couple, partner, solo]
    assert make_groups.crowded(faces) == {0, 1}
    assert make_groups.wall_face(faces, [0, 2], {0, 1}) == 2
    assert make_groups.wall_face(faces, [0], {0, 1}) == 0


def test_the_turn_that_puts_eyes_above_the_mouth():
    import turns

    kps = lambda eyes, mouth: [eyes, eyes, [0, 0], mouth, mouth]
    assert turns.facing(kps([0, 0], [0, 9])) == 0
    assert turns.facing(kps([9, 0], [0, 0])) == 270     # chin points left
    assert turns.facing(kps([0, 0], [9, 0])) == 90
    assert turns.facing(kps([0, 9], [0, 0])) == 180


def test_faces_turn_a_picture_only_when_they_agree_and_the_scene_does_not_object():
    import turns

    upright, quarter = np.array([.9, .04, .03, .03]), np.array([.05, .85, .05, .05])
    assert turns.by_faces([90, 90], quarter) == 90
    assert turns.by_faces([90], quarter) == 90
    assert turns.by_faces([90], upright) == 0           # one person lying down
    assert turns.by_faces([90, 270], quarter) == 0
    assert turns.by_faces([], quarter) == 0


def test_a_named_person_takes_in_their_other_piles_and_leads_the_wall():
    p = lambda i, shas, **k: {"id": i, "shas": shas, "faces": len(shas), "near": ["p2", "p3"], "likely": [], **k}
    got = make_groups.name_people([p("p1", ["a", "b", "c"]), p("p2", ["d"]), p("p3", ["c", "e"])], {"Frank": ["p2", "p3", "p9"]})
    assert [(g["id"], g.get("name"), g["shas"], g["faces"]) for g in got] == [
        ("p2", "Frank", ["c", "d", "e"], 3), ("p1", None, ["a", "b", "c"], 3)]
    assert got[1]["near"] == ["p2"]


def test_a_face_under_coloured_light_does_not_stand_for_a_person():
    tone = lambda *c: np.full((8, 8, 3), c, np.uint8)
    assert make_groups.natural(tone(190, 140, 120)) and make_groups.natural(tone(128, 128, 128))
    assert not make_groups.natural(tone(40, 60, 200))     # blue stage light
    assert not make_groups.natural(tone(230, 40, 60))     # red room
    assert not make_groups.natural(tone(30, 22, 18))      # in the dark


def test_a_pair_somebody_called_different_is_never_offered_again():
    people = [{"id": "p1", "likely": ["p2", "p3"]}, {"id": "p2", "likely": ["p1"]}]
    got = make_groups.keep_apart(people, [["p2", "p1"]])
    assert [p["likely"] for p in got] == [["p3"], []]


def test_piles_seen_to_be_one_person_become_one_and_a_blur_is_hidden():
    p = lambda i, shas: {"id": i, "shas": shas, "faces": len(shas), "near": [], "likely": []}
    got = make_groups.by_eye([p("p1", ["a"]), p("p2", ["b", "c"]), p("p3", ["d"]), p("p4", ["e"])], [["p2", "p3"]], ["p4"])
    assert [(g["id"], g["shas"], g.get("name")) for g in got] == [("p2", ["b", "c", "d"], None), ("p1", ["a"], None)]


def test_a_pile_they_answered_keeps_its_faces_whatever_the_clustering_does_next():
    faces = [ppl.Face(f"f{n}", s, 90, .9, 20) for n, s in enumerate("abcdefg")]
    table = {"f0": "p1", "f1": "p1", "f2": "p2", "f3": "p2", "f4": "p3"}
    # the new clustering lumps p1 and p2 together, loses p3 altogether, and finds one new face for them
    got = make_groups.pin(faces, [[0, 1, 2, 3, 5], [6]], table, {"p1", "p3"})
    assert sorted(got) == [[0, 1], [2, 3, 5], [4], [6]]
    assert make_groups.pin(faces, [[0, 1, 5]], table, set()) == [[0, 1, 5]]


def test_answered_ids_are_every_one_they_named_joined_hid_or_kept_apart():
    edits = {"names": {"p1": "Ida"}, "same": {"p2": "p3"}, "hidden": ["p4"], "apart": ["p5 p6"]}
    assert make_groups.answered(edits) == {"p1", "p2", "p3", "p4", "p5", "p6"}


def test_the_walk_shows_up_to_six_other_pictures_spread_over_the_years():
    years = {f"s{y}{n}": y for y in range(2000, 2008) for n in range(3)}
    got = make_groups.walk_pictures(sorted(years), years.get, {s: 50 for s in years}, solo=set(), face="s20000")
    assert len(got) == 6 and "s20000" not in got and len({years[s] for s in got}) == 6
    assert years[got[0]] < years[got[-1]]
    assert make_groups.walk_pictures(["a", "b"], lambda s: None, {"a": 0, "b": 40}, set(), "x") == ["b"]


def test_no_new_people_file_when_family_answers_cannot_be_read_or_have_moved_on():
    now = {"names": {"p1": "Ida", "p2": "Bo"}}
    assert make_groups.may_publish({"p1", "p2"}, {"p1", "p2"}, now)
    assert not make_groups.may_publish({"p1"}, {"p1"}, now)           # answered during the run
    assert not make_groups.may_publish({"p1"}, {"p1"}, None)          # cannot read now
    assert not make_groups.may_publish(None, set(), {"names": {}})    # could not read before pinning


def test_a_failed_read_of_family_answers_says_so(tmp_path, monkeypatch):
    fail = type("R", (), {"returncode": 255, "stdout": "", "stderr": "no route"})
    monkeypatch.setattr(make_groups.subprocess, "run", lambda *a, **k: fail)
    assert make_groups.family_answers(tmp_path / "e.json") is None


def _three_piles():
    unit = lambda *v: np.array(v, np.float32) / np.linalg.norm(v)
    vec = np.stack([unit(1, 0), unit(1, .1), unit(1, .2), unit(.1, 1)])
    people = [{"id": f"p{n}", "shas": [f"s{n}"]} for n in range(4)]
    return people, {f"p{n}": [n] for n in range(4)}, vec


def test_a_pile_that_looks_like_a_named_person_is_asked_about_never_named():
    import suggest

    people, rows, vec = _three_piles()
    got = suggest.suggestions(people, rows, vec, {"names": {"p0": "Ida"}})
    assert [(s["id"], s["name"], s["like"]) for s in got] == [("p1", "Ida", "p0"), ("p2", "Ida", "p0")]
    assert got[0]["score"] >= got[1]["score"] and "name" not in people[1]


def test_hidden_said_no_and_joined_piles_are_not_asked_about():
    import suggest

    people, rows, vec = _three_piles()
    edits = {"names": {"p0": "Ida"}, "hidden": ["p1"], "apart": ["p2 p0"]}
    assert suggest.suggestions(people, rows, vec, edits) == []
    assert suggest.names_of(people, {"names": {"p0": "Ida"}, "same": {"p1": "p0"}}) == {"p0": "Ida", "p1": "Ida"}


def test_the_newest_readable_backup_is_the_one_read(tmp_path):
    import os
    import suggest

    for n, text in enumerate(['{"names": {"p1": "A"}}', '{"names": {"p1": "B"}}', "half wr"]):
        f = tmp_path / f"edits-{n}.json"
        f.write_text(text)
        os.utime(f, (100 + n, 100 + n))
    assert suggest.newest(tmp_path) == {"names": {"p1": "B"}}


def test_two_unnamed_piles_that_look_alike_are_asked_about_and_every_row_carries_a_picture_of_each():
    import suggest

    people, rows, vec = _three_piles()
    people[0]["shas"] = ["s0", "t0"]
    got = suggest.suggestions(people, rows, vec, {})
    assert [(s["id"], s["name"], s["like"]) for s in got] == [("p1", "", "p0"), ("p2", "", "p1")]  # the closest, not merely the biggest
    assert got[0]["pics"] == ["s1", "s0"]
    named = suggest.suggestions(people, rows, vec, {"names": {"p0": "Ida"}})
    assert named[0]["pics"] == ["s1", "s0"] and all(s["name"] == "Ida" for s in named)
    assert make_groups.answered({"apart": ["p1 p2"]}) == {"p1", "p2"}


def test_a_small_library_skips_the_sideways_pass(monkeypatch, tmp_path, capsys):
    import turns

    monkeypatch.setattr(common, "WORK", tmp_path)
    monkeypatch.setattr(common, "MLWORK", tmp_path / "ml")
    monkeypatch.setattr("sys.argv", ["turns.py"])
    (tmp_path / "manifest.jsonl").write_text("")
    (tmp_path / "results.jsonl").write_text("")
    assert turns.main() == 0 and "skipped" in capsys.readouterr().out and not (tmp_path / "turns.json").exists()
