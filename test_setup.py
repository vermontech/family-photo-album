"""The config, the scan and the runner."""
import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT / "pipeline")]
import scan  # noqa: E402
import settings  # noqa: E402


def with_config(monkeypatch, tmp_path, text):
    f = tmp_path / "config.toml"
    f.write_text(text)
    monkeypatch.setenv("FAMILY_ALBUM_CONFIG", str(f))
    return importlib.reload(settings)


@pytest.fixture(autouse=True)
def back_to_normal():
    yield
    importlib.reload(settings)


def test_without_a_config_nothing_leaves_the_folder(monkeypatch):
    monkeypatch.setenv("FAMILY_ALBUM_CONFIG", os.devnull)
    s = importlib.reload(settings)
    assert all(p.is_relative_to(ROOT) for p in (s.PHOTOS, s.WORK, s.SITE))
    assert s.HOST == "" and s.MAY_LOOK == []
    with pytest.raises(SystemExit):
        s.need_host()


def test_the_example_config_is_complete_and_reads(monkeypatch, tmp_path):
    text = (ROOT / "config.example.toml").read_text()
    s = with_config(monkeypatch, tmp_path, text)
    assert s.HOST == "" and s.PHOTOS and isinstance(s.NEVER_WRITE, tuple)  # one Mac, until somebody fills in a second
    s = with_config(monkeypatch, tmp_path, text.replace('host = ""', 'host = "family-mac"'))
    assert s.need_host() == "family-mac"


def test_a_scan_lists_files_and_skips_what_is_not_the_familys(tmp_path):
    photos = tmp_path / "photos"
    for f in ("Lake/a.jpg", "Lake/.hidden.jpg", "X.photoslibrary/b.jpg", "c.mov"):
        (photos / f).parent.mkdir(parents=True, exist_ok=True)
        (photos / f).write_text(f)
    (photos / "link.jpg").symlink_to(photos / "c.mov")
    scan.scan(photos, tmp_path / "work")
    rows = [json.loads(x) for x in (tmp_path / "work/manifest.jsonl").read_text().splitlines()]
    assert sorted(r["path"] for r in rows) == ["Lake/a.jpg", "c.mov"]


def test_a_missing_or_empty_folder_keeps_the_list_there_was(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    (work / "manifest.jsonl").write_text("before")
    (tmp_path / "empty").mkdir()
    for root in (tmp_path / "gone", tmp_path / "empty"):
        with pytest.raises(SystemExit):
            scan.scan(root, work)
    assert (work / "manifest.jsonl").read_text() == "before"


def test_the_runner_wants_a_config_before_it_touches_photos(tmp_path):
    got = subprocess.run([sys.executable, str(ROOT / "album.py"), "basic"], env=os.environ | {"FAMILY_ALBUM_CONFIG": str(tmp_path / "none.toml")}, capture_output=True, text=True)
    assert got.returncode and "config.example.toml" in got.stderr


def test_new_pictures_are_judged_before_their_faces_are_grouped():
    """make_groups.py groups what an earlier run of it judged, so one order has to run it twice, with nothing after it but the questions."""
    import album

    assert [c[0].name for c in album.STEPS["look"]][-3:] == ["make_groups.py", "make_groups.py", "suggest.py"]
