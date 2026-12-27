"""Save to Desktop: the Swift the app runs, against real video files and a folder standing in for the Desktop."""
import hashlib
import json
import os
import subprocess
from pathlib import Path

import pytest

MAC = Path(__file__).resolve().parents[1] / "viewer/mac"


def sha(f: Path) -> str:
    return hashlib.sha256(f.read_bytes()).hexdigest()


def clip(path: Path, *codec: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=160x120:d=1", *codec, str(path)], check=True, timeout=60)
    return path


@pytest.fixture(scope="module")
def tool(tmp_path_factory):
    out = tmp_path_factory.mktemp("bin") / "try"
    subprocess.run(["swiftc", "-swift-version", "5", str(MAC / "desktop.swift"), str(MAC / "try/main.swift"), "-o", str(out)], check=True, timeout=180)
    return out


@pytest.fixture(scope="module")
def media(tmp_path_factory):
    d = tmp_path_factory.mktemp("media")
    return {"mov": clip(d / "a/MVI_1.MOV", "-pix_fmt", "yuv420p"), "avi": clip(d / "a/old.avi", "-c:v", "mjpeg"),
            "wmv": clip(d / "a/old.wmv", "-c:v", "wmv2"), "mp4": clip(d / "v/ready.mp4", "-pix_fmt", "yuv420p")}


@pytest.fixture
def desk(tmp_path):
    d = tmp_path / "Desktop"
    d.mkdir()
    return d


def ask(tool, desk, *items, **more):
    done = subprocess.run([str(tool), str(desk), json.dumps({"items": list(items), **more})], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def item(name, *paths, ready=""):
    return {"name": name, "paths": [str(p) for p in paths], "ready": str(ready)}


def on(desk):
    return sorted(p.name for p in desk.iterdir())


def test_the_untouched_original_under_a_readable_name(tool, desk, media):
    for kind, name in (("mov", "July 4, 2012 - Ida.mov"), ("avi", "July 4, 2012 - Ida.avi")):
        r = ask(tool, desk, item("July 4, 2012 - Ida", "/nowhere/x.mov", media[kind], ready=media["mp4"]))
        assert (r["saved"], r["name"], r["path"]) == (1, name, str(desk / name))
        assert sha(desk / name) == sha(media[kind])


def test_a_second_save_never_overwrites(tool, desk, media):
    (desk / "July 4, 2012.mov").write_text("theirs")
    names = [ask(tool, desk, item("July 4, 2012", media["mov"]))["name"] for _ in range(2)]
    assert names == ["July 4, 2012 2.mov", "July 4, 2012 3.mov"]
    assert (desk / "July 4, 2012.mov").read_text() == "theirs"


def test_a_format_this_mac_cannot_open_gives_the_copy_that_plays(tool, desk, media):
    r = ask(tool, desk, item("May 1, 2003", media["wmv"], ready=media["mp4"]))
    assert r["name"] == "May 1, 2003.mp4" and sha(desk / r["name"]) == sha(media["mp4"])
    r = ask(tool, desk, item("May 1, 2003", media["wmv"], ready="/nowhere.mp4"))  # nothing better here: then the original it is
    assert r["name"] == "May 1, 2003.wmv"


def test_a_video_under_a_picture_name_does_not_become_a_dead_picture(tool, desk, media, tmp_path):
    wrong = tmp_path / "IMG_1.JPG"
    wrong.write_bytes(media["mov"].read_bytes())
    assert ask(tool, desk, item("June 2, 2015", wrong, ready=media["mp4"]))["name"] == "June 2, 2015.mp4"


def test_missing_says_so_and_leaves_nothing(tool, desk):
    r = ask(tool, desk, item("x", "/nowhere/a.mov", ready="/nowhere/b.mp4"))
    assert (r["saved"], r["missing"]) == (0, 1) and on(desk) == []


def test_names_stay_on_the_desktop_and_keep_their_dots(tool, desk, media):
    assert ask(tool, desk, item("../../St. Ida", media["mov"]))["saved"] == 1
    assert ask(tool, desk, item("July 4, 2012 - St. Ida", media["mov"]))["name"] == "July 4, 2012 - St. Ida.mov"
    assert ask(tool, desk, item("..", media["mov"]))["saved"] == 1
    assert len([p for p in desk.iterdir() if not p.name.startswith(".")]) == 3 and len(list(desk.parent.iterdir())) == 1


def test_several_go_into_one_folder(tool, desk, media):
    r = ask(tool, desk, item("July 4, 2012", media["mov"]), item("July 4, 2012", media["avi"]), item("July 4, 2012", media["mov"]), item("gone", "/no"), folder="3 videos")
    assert (r["saved"], r["missing"], r["name"]) == (3, 1, "3 videos")
    assert on(desk) == ["3 videos"] and on(desk / "3 videos") == ["July 4, 2012 2.mov", "July 4, 2012.avi", "July 4, 2012.mov"]
    assert ask(tool, desk, item("a", media["mov"]), folder="3 videos")["name"] == "3 videos 2"
    assert ask(tool, desk, item("a", "/no"), folder="none")["saved"] == 0 and "none" not in on(desk)


def test_a_desktop_that_refuses_is_said_in_words(tool, desk, media):
    os.chmod(desk, 0o555)
    try:
        r = ask(tool, desk, item("a", media["mov"]))
    finally:
        os.chmod(desk, 0o755)
    assert r["saved"] == 0 and "Desktop" in r["trouble"] and on(desk) == []
