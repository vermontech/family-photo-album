"""Rules + the real pass on made-up pictures in a temp folder. No family photo is used here."""
import hashlib
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_site  # noqa: E402
import library as lib  # noqa: E402
import make_thumbs as mt  # noqa: E402

NOW = datetime(2026, 12, 25)
OLD, NEW = datetime(2011, 5, 1).timestamp(), datetime(2019, 5, 1).timestamp()


def row(path: str, size: int = 10, mtime: float = OLD) -> dict:
    ext = path.rsplit(".", 1)[-1].lower()
    return {"path": path, "bytes": size, "mtime": mtime, "ext": ext, "kind": "video" if ext in ("mov", "avi") else "photo"}


@pytest.mark.parametrize("path,shelf", [
    ("Users/Owner/Pictures/Lake Trip 2012/DSC_0881.JPG", lib.LIBRARY),
    ("Users/Public/Documents/CyberLink/DigitalHome/x/vthumb/a/tmp1_TN.jpg", lib.NOT_PHOTOS),
    ("$RECYCLE.BIN/S-1/$I00TEST.JPG", lib.NOT_PHOTOS),
    ("$RECYCLE.BIN/S-1/$R00TEST.JPG", lib.BIN),
    ("Users/Owner/AppData/Local/Microsoft/Windows Photo Gallery/Original Images/{A}-DSC_1.JPG", lib.ORIGINALS),
    ("$RECYCLE.BIN/S-1/$RO/Users/R/AppData/Local/Microsoft/Windows Photo Gallery/Original Images/{A}-DSC_1.JPG", lib.BIN),
    ("Users/Owner/AppData/Roaming/Apple Computer/MediaStream/Thumbnails/a.png", lib.NOT_PHOTOS),
    ("Users/Owner/Pictures/Page 09_files/a.gif", lib.NOT_PHOTOS),
    ("Users/Owner/Pictures/files from Frank/a.jpg", lib.LIBRARY),
    ("Users/Owner/Music/iTunes/iTunes Media/Music/X/AlbumArt_{1}_Small.jpg", lib.NOT_PHOTOS),
])
def test_shelf(path, shelf):
    assert lib.shelf_for(path)[0] == shelf


@pytest.mark.parametrize("path,name", [
    ("Users/Owner/Pictures/Lake Trip 2012/a.jpg", "Lake Trip 2012"),
    ("Users/Owner/Pictures/My Albums/City Trip 2010/ExportedAlbum/a.jpg", "City Trip 2010"),
    ("Users/Owner/Pictures/2013-10-18/a.jpg", None),
    ("Users/Owner/Pictures/2015-12/a.jpg", None),
    ("Users/Owner/Pictures/Pictures/2010-08 (Aug)-19/a.jpg", None),
    ("Users/Owner/Downloads/a.jpg", None),
    ("a.jpg", None),
])
def test_album_name(path, name):
    assert lib.album_for(path) == name


@pytest.mark.parametrize("raw", [None, "", "0000:00:00 00:00:00", "    :  :     :  :  ", "2012:13:40 10:00:00",
                                 "1980:01:01 00:00:00", "2031:01:01 00:00:00", b"\x00\x00", 7])
def test_bad_camera_dates_fall_back_to_the_oldest_file_date(raw):
    assert lib.best_date(raw, [NEW, OLD], NOW) == (datetime.fromtimestamp(OLD), True)


def test_camera_date_wins_over_file_date():
    assert lib.best_date("2012:07:14 15:01:02", [NEW], NOW) == (datetime(2012, 7, 14, 15, 1, 2), False)


def test_copies_collapse_and_the_named_folder_is_shown():
    rows = [row("$RECYCLE.BIN/S/$R1.JPG"), row("Users/Owner/Downloads/a.jpg"), row("Users/Owner/Pictures/Picnic 2012/a.jpg"),
            row("Users/Owner/Pictures/Backup/a.jpg", mtime=NEW)]
    pics, _, _ = lib.collapse(rows, {r["path"]: "s" for r in rows})
    assert len(pics) == 1 and pics[0].shelf == lib.LIBRARY and len(pics[0].paths) == 4
    assert "Picnic 2012" in pics[0].albums and "Backup" in pics[0].albums
    assert pics[0].path.split("/")[-2] in ("Picnic 2012", "Backup")


def test_not_photos_and_empty_and_unhashed_are_counted_never_silent():
    rows = [row("Users/Public/Documents/CyberLink/DigitalHome/t.jpg"), row("Users/Owner/Pictures/z.jpg", size=0),
            row("Users/Owner/Pictures/y.jpg")]
    pics, not_photos, left = lib.collapse(rows, {})
    assert pics == [] and sum(not_photos.values()) + len(left) == 3
    assert {x["why"] for x in left} == {"empty file", "no checksum yet"}


# ---- the whole pass on a small made-up tree ----

def jpeg(path: Path, size=(1600, 1000), color=(90, 120, 60), taken=None, orientation=None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", size, color)
    ex = Image.Exif()
    if taken:
        ex.get_ifd(0x8769)[0x9003] = taken
    if orientation:
        ex[0x0112] = orientation
    im.save(path, "JPEG", exif=ex)


@pytest.fixture()
def tree(tmp_path):
    root = tmp_path / "PHOTOS"
    P = root / "Users/Owner/Pictures"
    jpeg(P / "Lake Trip 2012/one two #3 100%.jpg", taken="2012:07:14 10:00:00")
    jpeg(P / "Lake Trip 2012/caf\u00e9 \u2019quote.jpg", color=(1, 2, 3), taken="2012:07:15 10:00:00")
    jpeg(P / "no exif.jpg", color=(9, 9, 200))
    jpeg(P / "sideways.jpg", color=(200, 9, 9), taken="2013:01:01 00:00:00", orientation=6)
    jpeg(P / "icon.jpg", size=(40, 40), color=(5, 5, 5))
    (P / "broken.jpg").write_bytes(b"not a jpeg")
    (P / "empty.jpg").write_bytes(b"")
    (root / "Users/Owner/Downloads").mkdir(parents=True)
    (root / "Users/Owner/Downloads/copy.jpg").write_bytes((P / "no exif.jpg").read_bytes())
    man, ver = tmp_path / "m.jsonl", tmp_path / "v.jsonl"
    with open(man, "w") as m, open(ver, "w") as v:
        for f in sorted(x for x in root.rglob("*") if x.is_file()):
            rel, data = f.relative_to(root).as_posix(), f.read_bytes()
            m.write(json.dumps(row(rel, len(data))) + "\n")
            sha = hashlib.sha256(data).hexdigest()
            v.write(json.dumps({"path": rel, "ok": True, "dst": {"sha": sha}}) + "\n")
    return root, man, ver, tmp_path


def run(tree, *extra, app=None):
    root, man, ver, tmp = tree
    return subprocess.run([sys.executable, str(HERE / "make_thumbs.py"), "--root", str(root), "--manifest", str(man),
                           "--verify", str(ver), "--app", str(app or tmp / "Family Photos/app"), "--work", str(tmp / "work"),
                           "--workers", "2", *extra], capture_output=True, text=True, timeout=60)


def snapshot(root: Path) -> dict:
    return {str(f): (f.stat().st_mtime_ns, f.stat().st_size, hashlib.sha256(f.read_bytes()).hexdigest())
            for f in root.rglob("*") if f.is_file()}


def test_pass_end_to_end_and_originals_untouched(tree):
    root, man, ver, tmp = tree
    before = snapshot(root)
    r = run(tree)
    assert r.returncode == 0, r.stdout + r.stderr
    app = tmp / "Family Photos/app"
    sha_of = {x["path"]: x["dst"]["sha"] for x in mt.read_jsonl(ver)}
    s = build_site.build(mt.read_jsonl(man), sha_of, mt.read_jsonl(tmp / "work/results.jsonl"), app, ["../PHOTOS"], NOW)
    assert snapshot(root) == before
    assert s["library_photos"] == 4 and s["shown"][lib.SMALL] == 1
    assert s["extra_copies_collapsed"] == 1 and s["photos_with_guessed_date"] == 1
    assert [Path(b["path"]).name for b in s["would_not_open"]] == ["broken.jpg"] and s["left_out"] == 1
    assert s["years"] == {2011: 1, 2012: 2, 2013: 1}
    cat = read_catalog(app)
    n = cat["name"].index("sideways.jpg")
    assert (cat["w"][n], cat["h"][n]) == (1000, 1600)  # turned upright
    assert cat["when"] == sorted(cat["when"]) and len(cat["id"]) == 16 * len(cat["name"]) and len(cat["tone"]) == 6 * len(cat["name"])
    for k in range(len(cat["name"])):
        i = cat["id"][16 * k:16 * k + 16]
        assert (app / "t" / i[:2] / f"{i}.jpg").exists() and (app / "p" / i[:2] / f"{i}.jpg").exists()
    again = run(tree)
    assert ", 0 files to read" in again.stdout


def read_catalog(app: Path) -> dict:
    home = json.loads((app / "data/home.js").read_text()[len("FP.home("):-3])
    assert home["first"] == "people"  # people above the years
    return json.loads((app / "data" / home["catalog"]).read_text()[len("FP.catalog("):-3])


def undo_steps(rows: list[int]) -> list[int]:
    return [sum(rows[:k + 1]) for k in range(len(rows))]


def test_pictures_without_a_date_are_listed_and_keep_their_file_date(tree):
    root, man, ver, tmp = tree
    run(tree)
    app, sha_of = tmp / "Family Photos/app", {x["path"]: x["dst"]["sha"] for x in mt.read_jsonl(ver)}
    make = lambda tags: build_site.build(mt.read_jsonl(man), sha_of, mt.read_jsonl(tmp / "work/results.jsonl"), app, ["../PHOTOS"], NOW, tags=tags)
    make({})
    first = read_catalog(app)
    i = first["id"][:16]
    make({"undated": {i: "old", "f" * 16: "unknown"}})
    again = read_catalog(app)
    assert again["undated"] == {"old": [i], "unknown": []} and again["when"] == first["when"]


def test_people_and_subjects_land_on_the_right_rows(tree):
    root, man, ver, tmp = tree
    run(tree)
    sha_of = {x["path"]: x["dst"]["sha"] for x in mt.read_jsonl(ver)}
    pick = [s for p, s in sha_of.items() if "Lake Trip" in p or p.endswith("sideways.jpg")]
    tags = {"people": [{"id": "p0001", "near": ["p0002"], "likely": ["p0003"], "faces": [1], "walk": [pick[0][:16], "f" * 16], "shas": pick + ["unknown"]}, {"id": "p0002", "shas": ["unknown"]}],
            "subjects": [{"id": "beach", "name": "Beach", "shas": pick[::-1]}], "words": {"boat": pick[:1]},
            "scores": {pick[0]: 77}}
    app = tmp / "Family Photos/app"
    build_site.build(mt.read_jsonl(man), sha_of, mt.read_jsonl(tmp / "work/results.jsonl"), app, ["../PHOTOS"], NOW, tags=tags)
    cat = read_catalog(app)
    id_at = lambda k: cat["id"][16 * k:16 * k + 16]
    assert (cat["people"][0]["near"], cat["people"][0]["likely"]) == (["p0002"], ["p0003"]) and "faces" not in cat["people"][0]
    assert cat["people"][0]["walk"] == [pick[0][:16]]  # a picture that is not in the build is not offered
    assert [g["id"] for g in cat["people"]] == ["p0001"]  # a person with no shown picture is not a tile
    assert {id_at(k) for k in undo_steps(cat["people"][0]["rows"])} == {s[:16] for s in pick}
    beach = cat["subjects"][0]
    assert id_at(beach["best"][0]) == list(dict.fromkeys(pick[::-1]))[0][:16]  # best match first
    assert sorted(beach["best"]) == undo_steps(beach["rows"])
    assert cat["words"][0]["id"] == "boat" and cat["score"][undo_steps(cat["words"][0]["rows"])[0]] == 77
    assert [a["name"] for a in cat["albums"]] == ["Lake Trip 2012"] and undo_steps(cat["albums"][0]["rows"]) == [
        k for k, w in enumerate(cat["when"]) if w.startswith("2012")]


def test_a_new_build_keeps_one_older_catalogue(tree):
    root, man, ver, tmp = tree
    run(tree)
    app = tmp / "Family Photos/app"
    for minute in (1, 2, 3):
        build_site.build(mt.read_jsonl(man), mt.known_hashes(ver, tmp / "work"), mt.read_jsonl(tmp / "work/results.jsonl"),
                         app, ["../PHOTOS"], NOW.replace(minute=minute))
    names = sorted(p.name for p in (app / "data").glob("catalog-*.js"))
    assert len(names) == 2 and names[-1] in (app / "data/home.js").read_text()


def test_camera_and_place_are_read():
    ex = Image.Exif()
    ex[0x010F], ex[0x0110] = "PENTAX CORPORATION", "PENTAX K10D"
    assert mt.camera_name(ex) == "PENTAX K10D"
    ex[0x010F], ex[0x0110] = "SONY", "DSC-W290"
    assert mt.camera_name(ex) == "Sony DSC-W290"
    assert mt.camera_name(Image.Exif()) == "" and mt.gps_point(Image.Exif()) is None
    ex.get_ifd(0x8825).update({1: "N", 2: (42.0, 24.0, 0.0), 3: "W", 4: (86.0, 15.0, 0.0)})
    assert mt.gps_point(ex) == [42.4, -86.25]


def test_files_without_a_checksum_are_hashed_in_the_same_read(tree):
    root, man, ver, tmp = tree
    app = tmp / "Family Photos/app"
    full = {x["path"]: x["dst"]["sha"] for x in mt.read_jsonl(ver)}
    ver.write_text("")
    r = run(tree)
    assert r.returncode == 0, r.stdout + r.stderr
    known = mt.known_hashes(ver, tmp / "work")
    assert known == {p: s for p, s in full.items() if not p.endswith("empty.jpg")}
    got = mt.read_jsonl(tmp / "work/results.jsonl")
    assert len(got) == len({x["sha"] for x in got}) == 6  # the copy was read, not drawn twice
    s = build_site.build(mt.read_jsonl(man), known, got, app, ["../PHOTOS"], NOW)
    assert s["library_photos"] == 4 and s["extra_copies_collapsed"] == 1
    assert ", 0 files to read" in run(tree).stdout


def test_half_a_line_from_a_killed_run_is_ignored(tmp_path):
    (tmp_path / "x.jsonl").write_text('{"a": 1}\n{"a": ')
    assert mt.read_jsonl(tmp_path / "x.jsonl") == [{"a": 1}]


def test_refuses_to_write_inside_the_photos_or_on_a_forbidden_drive(tree, monkeypatch):
    root = tree[0]
    config = root.parent / "never.toml"
    config.write_text(f'[library]\nnever_write = ["{root.parent / "old"}"]\n')
    monkeypatch.setenv("FAMILY_ALBUM_CONFIG", str(config))
    assert "REFUSING" in run(tree, app=root / "app").stderr
    assert "REFUSING" in run(tree, app=root.parent / "old/app").stderr


def test_a_drive_that_is_gone_stops_the_pass(tree):
    root, man, ver, tmp = tree
    root.rename(tmp / "GONE")
    r = run(tree)
    assert r.returncode == 3 and "STOP" in r.stdout


def test_changed_bytes_are_reported(tree):
    root = tree[0]
    jpeg(root / "Users/Owner/Pictures/no exif.jpg", color=(0, 255, 0))
    jpeg(root / "Users/Owner/Downloads/copy.jpg", color=(0, 255, 0))
    run(tree)
    assert any("checksum" in x.get("error", "") for x in mt.read_jsonl(tree[3] / "work/results.jsonl"))


def test_code_is_ascii():
    for f in [*HERE.glob("*.py"), *(HERE / "web").glob("*")]:
        assert f.read_bytes().isascii(), f


# -------- the pass: what is read first, and a torn log --------
def test_library_photos_are_read_before_videos_and_the_bin():
    def pic(path, kind, sha):
        return lib.Picture(sha, kind, path.rsplit(".")[-1], 1, lib.shelf_for(path)[0], path)
    pics = [pic("$RECYCLE.BIN/S-1/$RA.jpg", "photo", "a"), pic("Users/m/Pictures/z.mov", "video", "b"),
            pic("Users/m/Pictures/z.jpg", "photo", "c"), pic("Users/m/Pictures/done.jpg", "photo", "d")]
    rows = {"Users/m/Pictures/new.jpg": {"kind": "photo", "ext": "JPG"}}
    left = [{"path": "Users/m/Pictures/new.jpg", "why": "no checksum yet"}, {"path": "Users/m/e.jpg", "why": "empty file"}]
    order = mt.reading_order(pics, left, rows, {"d"})
    assert [o[0].rsplit("/")[-1] for o in order] == ["new.jpg", "z.jpg", "z.mov", "$RA.jpg"]


def test_a_torn_last_line_does_not_swallow_the_next_record(tmp_path):
    log = tmp_path / "r.jsonl"
    log.write_text('{"sha": "a"}\n{"sha": "b", "w"')
    with mt.open_log(log) as f:
        f.write('{"sha": "c"}\n')
    assert [r["sha"] for r in mt.read_jsonl(log)] == ["a", "c"]


def staged(stage: Path, sha: str) -> dict:
    for size in "tp":
        f = mt.out_path(stage, size, sha)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(size)
    return {"sha": sha}


def test_flush_moves_both_sizes_and_keeps_only_the_thumbnail_here(tmp_path):
    stage, app, sha = tmp_path / "stage", tmp_path / "app", "ab" * 32
    ready = [staged(stage, sha), {"sha": "cd" * 32, "error": "broken"}]
    with mt.open_log(tmp_path / "r.jsonl") as log:
        mt.flush(ready, stage, app, log)
    assert mt.out_path(app, "t", sha).read_text() == "t" and mt.out_path(app, "p", sha).read_text() == "p"
    assert mt.out_path(stage, "t", sha).exists() and not mt.out_path(stage, "p", sha).exists()
    assert ready == [] and len(mt.read_jsonl(tmp_path / "r.jsonl")) == 2


def test_a_flush_that_fails_records_nothing(tmp_path):
    stage, app = tmp_path / "stage", tmp_path / "app"
    ready = [staged(stage, "ab" * 32)]
    app.write_text("not a folder: the drive went away")
    with mt.open_log(tmp_path / "r.jsonl") as log, pytest.raises(OSError):
        mt.flush(ready, stage, app, log)
    assert mt.read_jsonl(tmp_path / "r.jsonl") == []


# -------- dates written in names --------
@pytest.mark.parametrize("path, want, guessed", [
    ("P/2016-02-14 18.03.22.jpg", "2016-02-14 18:03:22", False),
    ("P/Image_190203_101112.jpeg", "2019-02-03 10:11:12", False),
    ("P/IMG_20150704_120501.jpg", "2015-07-04 12:05:01", False),
    ("P/8-3-2012/a.jpg", "2012-08-03 12:00:00", True),
    ("P/2011-03 (Mar)-09/a.jpg", "2011-03-09 12:00:00", True),
    ("P/March2003/a.jpg", "2003-03-01 12:00:00", True),
    ("P/2015-05/a.jpg", "2015-05-01 12:00:00", True),
    ("P/City Trip 2012/a.jpg", "2012-07-01 12:00:00", True),
    ("P/Boat trips 2004 & 2005/a.jpg", "2020-06-07 08:00:00", True),  # two years: the file date stands
    ("P/Scan 99999999/1920x1080 2048.jpg", "2020-06-07 08:00:00", True),
    ("P/2013-13-45/a.jpg", "2013-07-01 12:00:00", True),  # no such day, but the year is real
    ("P/Party 2020/a.jpg", "2020-06-07 08:00:00", True),  # the file date already agrees and says more
])
def test_a_date_in_a_name_beats_the_file_date(path, want, guessed):
    when, is_guess = lib.best_date(None, [datetime(2020, 6, 7, 8).timestamp()], datetime(2026, 12, 25), [path])
    assert (str(when), is_guess) == (want, guessed)


def test_the_camera_still_wins_over_the_folder():
    assert lib.best_date("2011:01:02 03:04:05", [0], datetime(2026, 12, 25), ["P/Trip 2012/a.jpg"])[0].year == 2011


def test_an_undated_photo_joins_its_trip_but_not_a_mixed_folder():
    trip = [(f"P/Cruise/{n}.jpg", datetime(2013, 2, 1 + n)) for n in range(9)]
    mixed = [(f"P/All/{n}.jpg", datetime(2005 + n, 1, 1)) for n in range(9)]
    assert lib.trips(trip + mixed) == {"P/Cruise": datetime(2013, 2, 5)}


def test_untagged_sideways_pictures_carry_their_turn(tree):
    root, man, ver, tmp = tree
    run(tree)
    sha_of = {x["path"]: x["dst"]["sha"] for x in mt.read_jsonl(ver)}
    a, b = sorted({s for p, s in sha_of.items() if "Lake Trip" in p or p.endswith("sideways.jpg")})[:2]
    app = tmp / "Family Photos/app"
    build_site.build(mt.read_jsonl(man), sha_of, mt.read_jsonl(tmp / "work/results.jsonl"), app, ["../PHOTOS"], NOW,
                     tags={"turns": {a: 270, b: 45, "unknown": 90}, "focus": {b: [12, 40], "unknown": [1, 2]}})
    assert read_catalog(app)["focus"] == {b[:16]: [12, 40]}
    assert read_catalog(app)["turns"] == {a[:16]: 270}  # only quarter turns, only pictures in the build


def test_a_clip_saved_as_jpg_is_listed_as_a_video(tmp_path):
    root, app, work = tmp_path / "PHOTOS", tmp_path / "Family Photos/app", tmp_path / "work"
    root.mkdir()
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=640x480:d=3:r=10", "-pix_fmt", "yuv420p", "-f", "mov",
                    str(root / "IMG_9000.JPG")], check=True)
    data = (root / "IMG_9000.JPG").read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    man, ver = tmp_path / "m.jsonl", tmp_path / "v.jsonl"
    rel = "Users/Owner/Pictures/IMG_9000.JPG"
    (root / rel).parent.mkdir(parents=True)
    (root / "IMG_9000.JPG").rename(root / rel)
    man.write_text(json.dumps(row(rel, len(data))) + "\n")
    ver.write_text(json.dumps({"path": rel, "ok": True, "dst": {"sha": sha}}) + "\n")
    run((root, man, ver, tmp_path))
    s = build_site.build(mt.read_jsonl(man), {rel: sha}, mt.read_jsonl(work / "results.jsonl"), app, ["../PHOTOS"], NOW)
    assert (s["library_videos"], s["library_photos"], s["would_not_open"]) == (1, 0, [])


def test_a_photo_saved_as_mov_is_listed_as_a_photo(tmp_path):
    root, app, work = tmp_path / "PHOTOS", tmp_path / "Family Photos/app", tmp_path / "work"
    rel = "Users/Owner/Pictures/IMG_0020.MOV"
    (root / rel).parent.mkdir(parents=True)
    Image.effect_noise((1600, 1200), 60).convert("RGB").save(root / rel, "JPEG")
    data = (root / rel).read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    man, ver = tmp_path / "m.jsonl", tmp_path / "v.jsonl"
    man.write_text(json.dumps(row(rel, len(data)) | {"kind": "video", "ext": "mov"}) + "\n")
    ver.write_text(json.dumps({"path": rel, "ok": True, "dst": {"sha": sha}}) + "\n")
    run((root, man, ver, tmp_path))
    s = build_site.build(mt.read_jsonl(man), {rel: sha}, mt.read_jsonl(work / "results.jsonl"), app, ["../PHOTOS"], NOW)
    assert (s["library_videos"], s["library_photos"], s["would_not_open"]) == (0, 1, [])


def test_a_photo_that_claims_gigabytes_is_never_read(tree):
    root, man, ver, tmp = tree
    rows = mt.read_jsonl(man)
    huge = next(r for r in rows if r["path"].endswith("no exif.jpg"))
    for r in rows:  # its copy too, they are one picture
        if r["path"].endswith(("no exif.jpg", "copy.jpg")):
            r["bytes"] = 4_294_971_129
    man.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    sha = {x["path"]: x["dst"]["sha"] for x in mt.read_jsonl(ver)}[huge["path"]]
    run(tree)
    got = {r["sha"]: r for r in mt.read_jsonl(tmp / "work/results.jsonl")}
    assert got[sha]["error"] == "4.3 GB is not a photo" and sum("error" not in r for r in got.values()) >= 4


def shot(n: int, look: int = 0, w: int = 4000, h: int = 3000, name: str = "party.jpg", score: int = 50, **more) -> tuple[dict, dict]:
    i = {"id": f"{n:016x}", "sha": f"{n:016x}" + "0" * 48, "flags": 0, "shelf": lib.LIBRARY, "w": w, "h": h, "name": name, "score": score, "tone": "505050"} | more
    return i, {"sha": i["sha"], "look": f"{look:016x}", "exif": more.get("exif", "2012:07:04 13:22:05")}


def twins_of(*shots) -> dict:
    return build_site.twins([i for i, _ in shots], {r["sha"]: r for _, r in shots})


def test_the_same_picture_saved_twice_points_at_the_better_copy():
    big, small = shot(9), shot(1, look=0b111, w=1600, h=1200)
    assert twins_of(small, big) == {small[0]["id"]: big[0]["id"]}
    a, b, c = shot(1, score=20), shot(2, score=90), shot(3, score=20)  # same size: the higher score, then the lower id
    assert twins_of(a, b, c) == {a[0]["id"]: b[0]["id"], c[0]["id"]: b[0]["id"]}  # a value is never itself a key


@pytest.mark.parametrize("other", [
    shot(2, look=0b1111),                                    # four bits apart
    shot(2, w=3000, h=3000),                                 # another shape
    shot(2, exif="2012:07:04 13:22:06"),                     # the next second
    shot(2, flags=build_site.GUESSED), shot(2, flags=build_site.VIDEO), shot(2, shelf=lib.BIN),
])
def test_what_is_not_the_same_picture(other):
    assert twins_of(shot(1), other) == {}


@pytest.mark.parametrize("exif", [None, "", "0000:00:00 00:00:00", "2012:07"])
def test_no_real_camera_second_no_twins(exif):
    assert twins_of(shot(1, exif=exif), shot(2, exif=exif)) == {}


def test_two_shots_of_a_burst_both_stay():
    assert twins_of(shot(1, name="IMG_7006.JPG"), shot(2, name="IMG_7009.JPG")) == {}
    assert len(twins_of(shot(1, name="IMG_7006.JPG"), shot(2, name="img_7006.jpg"))) == 1  # one number, two folders
    assert len(twins_of(shot(1, name="IMG_7006.JPG"), shot(2, name="IMG_7009.JPG", w=1600, h=1200))) == 1  # a small copy, renamed


SCAN = 0xFFFF  # a likeness with enough in it to compare


def scan(n: int, **more) -> tuple[dict, dict]:
    return shot(n, **({"look": SCAN, "name": "Q7.jpg", "flags": build_site.GUESSED, "exif": None} | more))


@pytest.mark.parametrize("name", ["Q7.jpg", "q7.JPG", "Q7 - Copy.jpg", "Q7 (1).jpg", "Q7 - Copy (2).jpg"])
def test_an_old_scan_saved_twice_folds_by_name_and_likeness(name):
    assert twins_of(scan(1), scan(2, name=name, w=1600, h=1200)) == {f"{2:016x}": f"{1:016x}"}


def test_a_real_date_beats_more_pixels_for_an_old_scan():
    dated = scan(2, flags=0, exif="2012:07:04 13:22:05", w=1600, h=1200)
    assert twins_of(scan(1), dated) == {f"{1:016x}": f"{2:016x}"}


@pytest.mark.parametrize("a,b", [
    (scan(1), scan(2, name="Q9.jpg")), (scan(1), scan(2, look=SCAN ^ 0b11)), (scan(1), scan(2, tone="575050")),
    (scan(1), scan(2, w=3000, h=3000)), (scan(1), scan(2, shelf=lib.BIN)), (scan(1), scan(2, flags=build_site.VIDEO)),
    (scan(1, tone="f0f0f0"), scan(2, tone="f0f0f0")),  # two papers, both white
    (scan(1, look=1), scan(2, look=1)),                # nearly blank
    (scan(1, flags=0, exif="2012:07:04 13:22:05"), scan(2, flags=0, exif="2013:07:04 13:22:05")),  # two real dates
])
def test_old_scans_that_are_not_copies_both_stay(a, b):
    assert twins_of(a, b) == {}


def test_both_rules_together_leave_no_chain():
    small, big = shot(1, look=SCAN, name="Q7.jpg", w=1600, h=1200), shot(2, look=SCAN, name="Q7.jpg")
    dated_later = shot(3, look=SCAN, name="Q7.jpg", w=8000, h=6000, exif="2014:01:01 10:00:00")
    t = twins_of(small, big, dated_later, scan(4))
    assert t[small[0]["id"]] == big[0]["id"] and not set(t) & set(t.values()) and len(t) == 2


def test_the_catalogue_carries_twins_and_the_count_leaves_them_out(tree, monkeypatch):
    root, man, ver, tmp = tree
    run(tree)
    sha_of = {x["path"]: x["dst"]["sha"] for x in mt.read_jsonl(ver)}
    app, results = tmp / "Family Photos/app", mt.read_jsonl(tmp / "work/results.jsonl")
    build = lambda: build_site.build(mt.read_jsonl(man), sha_of, results, app, ["../PHOTOS"], NOW)
    before = build()["library_photos"]
    ids = [r["sha"][:16] for r in results if "error" not in r]
    monkeypatch.setattr(build_site, "twins", lambda items, by_sha: {ids[0]: ids[1]})
    s = build()
    home = json.loads((app / "data/home.js").read_text()[len("FP.home("):-3])
    assert read_catalog(app)["twins"] == {ids[0]: ids[1]} and s["same_picture_twice"] == 1
    assert home["photos"] == s["library_photos"] == before - 1


@pytest.mark.parametrize("raw,taken", [
    ("2009-02-16/ 05:05  ", "2009:02:16 05:05:00"), ("2012-07-04T13:22:05-0500", "2012:07:04 13:22:05"), ("2012-07-04T18:22:05.000000Z", "2012:07:04 "),
    ("0000-00-00/ 00:00", None), ("2009-13-40/ 05:05", None), ("some day", None), ("", None), (None, None)])
def test_an_odd_date_never_loses_the_video(raw, taken):
    import make_thumbs
    got = make_thumbs.video_date(raw)
    assert got == taken if taken is None or not taken.endswith(" ") else got.startswith(taken)


def test_forgetting_covers_videos_with_nothing_to_play(tmp_path):
    import forget_errors
    results, videos = tmp_path / "results.jsonl", tmp_path / "videos.jsonl"
    results.write_text("".join(json.dumps(r) + "\n" for r in [{"sha": "a"}, {"sha": "b", "error": "x"}, {"sha": "c", "seconds": 0}, {"sha": "d", "seconds": 9}]))
    videos.write_text("".join(json.dumps(r) + "\n" for r in [{"sha": "c", "error": "nothing playable in it"}, {"sha": "d", "how": "copied"}]))
    forget_errors.main(results, videos)
    assert [r["sha"] for r in mt.read_jsonl(results)] == ["a", "d"] and [r["sha"] for r in mt.read_jsonl(videos)] == ["d"]
