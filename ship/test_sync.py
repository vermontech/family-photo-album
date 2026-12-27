"""The sync against a local folder standing in for the family Mac: real rsync, no network."""
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sync  # noqa: E402

A, B = "aa" + "0" * 14, "b1" + "1" * 14


def make_site(tmp: Path, ids: list[str], version: str = "1", **columns) -> Path:
    site = tmp / "Family Photos"
    for i in ids:
        for kind in "tp":
            f = site / "app" / kind / i[:2] / f"{i}.jpg"
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(kind + i)
    data = site / "app/data"
    data.mkdir(parents=True, exist_ok=True)
    (data / f"catalog-{version}.js").write_text(f"FP.catalog({json.dumps({'id': ''.join(ids), **columns})});\n")
    (data / "home.js").write_text(f"FP.home({json.dumps({'version': version, 'catalog': f'catalog-{version}.js'})});\n")
    for f in ("Family Photos.html", "app/app.js", "app/app.css"):
        (site / f).write_text("x")
    return site


@pytest.fixture
def far(tmp_path):
    d = tmp_path / "family mac" / "Family Photos"
    d.mkdir(parents=True)
    return d


def test_a_round_sends_everything_and_skips_junk(tmp_path, far):
    site = make_site(tmp_path, [A, B])
    (site / "app/t/aa/._x.jpg").write_text("finder junk")
    (site / f"app/t/aa/{A}.part").write_text("half")
    assert sync.round_trip(site, "", str(far))
    assert (far / f"app/p/b1/{B}.jpg").read_text() == "p" + B
    assert "catalog-1.js" in (far / "app/data/home.js").read_text()
    assert not list(far.rglob("._*")) and not list(far.rglob("*.part"))


def test_catalogue_waits_until_every_thumbnail_is_there(tmp_path, far):
    site = make_site(tmp_path, [A, B])
    (site / f"app/t/b1/{B}.jpg").unlink()
    assert not sync.round_trip(site, "", str(far))
    assert not (far / "app/data/home.js").exists()
    assert (far / f"app/p/b1/{B}.jpg").exists(), "previews still travel while the catalogue waits"


def test_a_same_size_new_home_js_is_still_sent(tmp_path, far):
    site = make_site(tmp_path, [A], "1")
    assert sync.round_trip(site, "", str(far))
    make_site(tmp_path, [A], "2")
    assert sync.round_trip(site, "", str(far))
    assert "catalog-2.js" in (far / "app/data/home.js").read_text()
    assert (far / "app/data/catalog-1.js").exists(), "an open window may still be using it"


def test_nothing_of_theirs_is_deleted(tmp_path, far):
    (far / "keep.txt").write_text("theirs")
    assert sync.round_trip(make_site(tmp_path, [A]), "", str(far))
    assert (far / "keep.txt").read_text() == "theirs"


def test_missing_drive_is_a_stop_not_an_empty_push(tmp_path, far):
    assert not sync.round_trip(tmp_path / "not mounted", "", str(far))
    assert not list(far.iterdir())


def test_a_build_made_during_previews_goes_out_before_the_round_ends(tmp_path, far, monkeypatch):
    site = make_site(tmp_path, [A, B], "1")
    order, real = [], sync.send

    def watched(jobs, *rest):
        order.append(rest[-1])
        if rest[-1] == "previews slice 1":
            make_site(tmp_path, [A, B], "2")
        return real(jobs, *rest)

    monkeypatch.setattr(sync, "send", watched)
    assert sync.round_trip(site, "", str(far))
    assert order == ["thumbnails", "previews slice 1", "thumbnails", "previews slice 2", "newest videos"]
    assert "catalog-2.js" in (far / "app/data/home.js").read_text()


def test_staged_thumbnails_and_extra_page_files_go_too(tmp_path, far):
    site, stage = make_site(tmp_path, [A]), tmp_path / "stage"
    (site / "app/data.js").write_text("more code")
    (stage / "t/b1").mkdir(parents=True)
    (stage / f"t/b1/{B}.jpg").write_text("new")
    assert sync.round_trip(site, "", str(far), stage)
    assert (far / f"app/t/b1/{B}.jpg").read_text() == "new" and (far / "app/data.js").exists()


def with_originals(tmp: Path) -> Path:
    names = ["old pic.jpg", "caf\u00e9.jpg", "clip.mov", "thrown away.jpg"]
    site = make_site(tmp, [A, B], name=names, folders=["Users/m/Trip 1"], folder=[0] * 4, shelves=["library", "bin"],
                     shelf=[0, 0, 0, 1], flags=[0, 0, 2, 0], when=["20010101000000", "20200101000000", "20210101000000", "20240101000000"], kb=[1] * 4)
    (tmp / sync.PHOTOS / "Users/m/Trip 1").mkdir(parents=True)
    for n in names:
        (tmp / sync.PHOTOS / "Users/m/Trip 1" / n).write_text(n)
    (tmp / sync.PHOTOS / "not in the app.exe").write_text("x")
    return site


def test_originals_their_videos_first_then_newest_photos_then_the_bin(tmp_path):
    site = with_originals(tmp_path)
    assert [p[0].rsplit("/")[-1] for p in sync.original_pieces(site, 0)] == ["clip.mov", "caf\u00e9.jpg", "old pic.jpg", "thrown away.jpg"]


def test_originals_land_beside_the_app_folder_and_only_the_ones_it_shows(tmp_path, far):
    assert sync.send_originals(with_originals(tmp_path), "", str(far))
    landed = far.parent / sync.PHOTOS
    assert (landed / "Users/m/Trip 1/old pic.jpg").read_text() == "old pic.jpg"
    assert sum(f.is_file() for f in landed.rglob("*")) == 4


def test_prune_drops_the_oldest_copies_and_never_one_the_passport_lacks(tmp_path):
    stage = tmp_path / "stage"
    names = [c * 16 for c in "abcd"]  # a is the oldest
    for n, name in enumerate(names):
        f = stage / "t" / name[:2] / f"{name}.jpg"
        f.parent.mkdir(parents=True)
        f.write_text("x" * 100)
        os.utime(f, (1000 + n, 1000 + n))
    assert sync.prune_stage(stage, 100) == 0  # no record of anything: nothing goes
    rows = [{"sha": names[0] + "0" * 48}, {"sha": names[1] + "0" * 48, "error": "no"}, {"sha": names[2] + "0" * 48}, {"sha": names[3] + "0" * 48}]
    (tmp_path / "results.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + '\n{"sha": "torn')
    assert sync.prune_stage(stage, 200) == 1
    assert sorted(f.stem for f in stage.rglob("*.jpg")) == names[1:]
    assert sync.prune_stage(stage, 200) == 0


def test_a_new_build_with_files_of_the_same_size_replaces_the_old(tmp_path, far):
    site = make_site(tmp_path, [A], "1")
    assert sync.round_trip(site, "", str(far))
    make_site(tmp_path, [A], "2")
    assert sync.round_trip(site, "", str(far))
    assert (far / "app/data/home.js").read_bytes() == (site / "app/data/home.js").read_bytes()


def test_never_says_published_when_their_mac_kept_the_old_page(tmp_path, far, monkeypatch, capsys):
    site = make_site(tmp_path, [A], "1")
    assert sync.round_trip(site, "", str(far))
    make_site(tmp_path, [A], "2")
    capsys.readouterr()
    monkeypatch.setattr(sync, "rsync", lambda *a, **k: (0, ""))  # reports success, copies nothing: what Apple's rsync did
    assert not sync.publish(site, "", str(far))
    said = capsys.readouterr().out
    assert "NOT PUBLISHED" in said and "published catalog" not in said


def test_size_only_is_never_mixed_with_checksum(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(sync.subprocess, "run", lambda cmd, **k: seen.append(cmd) or sync.subprocess.CompletedProcess(cmd, 0, "", ""))
    sync.rsync(["./x"], tmp_path, "", "/x", compare="--checksum")
    sync.rsync(["./x"], tmp_path, "", "/x")
    assert ["--size-only" in c for c in seen] == [False, True] and ["--checksum" in c for c in seen] == [True, False]


@pytest.mark.parametrize("built", [False, True])
def test_originals_wait_until_everything_is_built(tmp_path, far, monkeypatch, built):
    site, sent = make_site(tmp_path, [A]), []
    monkeypatch.setattr(sync, "ALL_BUILT", tmp_path / "all_built")
    monkeypatch.setattr(sync, "STAGE", tmp_path / "stage")
    monkeypatch.setattr(sync, "send_originals", lambda *a: sent.append(1) or True)
    monkeypatch.setattr(sync, "SSH", "true")
    monkeypatch.setattr(sys, "argv", ["sync.py", "--once", "--originals", "--site", str(site), "--host", "", "--dest", str(far)])
    if built:
        (tmp_path / "all_built").touch()
    assert sync.main() == 0
    assert bool(sent) == built


def test_a_video_made_after_its_turn_still_goes_out_in_the_same_round(tmp_path, far, monkeypatch):
    site, real = make_site(tmp_path, [A], "1"), sync.send

    def send(jobs, *rest):
        if rest[3].startswith("previews"):  # the videos had their turn before
            make_site(tmp_path, [A], "2")
            (site / "app/v/aa").mkdir(parents=True, exist_ok=True)
            (site / "app/v/aa/late.mp4").write_text("film")
        return real(jobs, *rest)

    monkeypatch.setattr(sync, "send", send)
    assert sync.round_trip(site, "", str(far)) and (far / "app/v/aa/late.mp4").read_text() == "film"
