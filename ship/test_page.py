"""The real page in WebKit with the app's real message handler, on a made-up library. Mac only; the window stays off the screen."""
import json
import os
import subprocess
from pathlib import Path

import pytest

import demo_site

HERE = Path(__file__).resolve().parent
MAC = HERE.parent / "viewer/mac"


@pytest.fixture(scope="module")
def proof(tmp_path_factory):
    out = tmp_path_factory.mktemp("bin") / "proof"
    subprocess.run(["swiftc", "-swift-version", "5", str(HERE / "proof/main.swift"), str(MAC / "bridge.swift"), str(MAC / "desktop.swift"), "-o", str(out)],
                   check=True, timeout=180, capture_output=True)
    return out


@pytest.fixture(scope="module")
def library(tmp_path_factory):
    site = demo_site.build(tmp_path_factory.mktemp("demo"), 12)
    home = site / "app/data/home.js"
    home.write_text(home.read_text().replace('"first":"people",', ""))  # the years-first order, unless a test says otherwise
    return site


def walk(proof, site: Path, tmp: Path, steps: list[str], hidden: list[str] = [], before: str = "", app: str = "") -> list[str]:
    """What each step answered. `before` runs in the page ahead of the viewer."""
    page = site / f"{tmp.name}.html"
    page.write_text((site / "Family Photos.html").read_text().replace('<script src="app/data.js">', f'<script>{before}</script><script src="app/data.js">'))
    edits = json.loads((site.parent / "edits.json").read_text()) | {"hidden": hidden}
    (tmp / "edits.json").write_text(json.dumps(edits))
    (tmp / "desk").mkdir()
    (tmp / "steps.json").write_text(json.dumps([{"js": s, "wait": 0.7} for s in steps]))
    done = subprocess.run([str(proof), str(page), str(tmp / "desk"), "1440", "800", str(tmp / "steps.json"), str(tmp)], capture_output=True, text=True,
                          timeout=60, env={**os.environ, "FAMILY_PHOTOS_EDITS": str(tmp / "edits.json"), "PROOF_AS": app, "PROOF_START": "1"})
    assert done.returncode == 0 and "ERROR" not in done.stdout, done.stdout + done.stderr
    return [part.partition(": ")[2].strip() for part in done.stdout.removesuffix("done\n").split("step ")[1:]]


HEADS = "[...document.querySelectorAll('h2')].map(h => h.innerText).join('|')"


def test_hidden_people_can_be_brought_back_by_the_family_and_are_not_seen_by_visitors(proof, library, tmp_path):
    (tmp_path / "family").mkdir(), (tmp_path / "visitor").mkdir()
    steps = ["location.hash='#/people'; 0", HEADS + " + ' ' + document.querySelectorAll('.person').length"]
    assert walk(proof, library, tmp_path / "family", steps, hidden=["p7", "p8"])[1] == "Hidden 8"
    assert walk(proof, library, tmp_path / "visitor", steps, hidden=["p7", "p8"], before="window.FP_VIEW_ONLY = true")[1] == "6"


def test_the_view_only_page_has_no_desktop_button(proof, library, tmp_path):
    out = walk(proof, library, tmp_path, ["location.hash='#/videos-all'; 0", "!!document.getElementById('several') + ''", "document.querySelector('.shot').click(); 0",
                                          "document.getElementById('deskKey').hidden + ''"], before="window.FP_VIEW_ONLY = true", app="browser")
    assert (out[1], out[3]) == ("false", "true")


def test_one_press_puts_the_video_on_the_desktop(proof, library, tmp_path):
    out = walk(proof, library, tmp_path, ["location.hash='#/videos-all'; 0", "document.querySelector('.shot').click(); 0",
                                          "document.getElementById('deskKey').click(); 0", "document.getElementById('toast').innerText"])
    (name,) = [p.name for p in (tmp_path / "desk").iterdir()]
    assert out[3].startswith(f"Saved to your Desktop: {name}") and "Show it" in out[3]


def test_a_new_page_in_the_older_app_still_asks_in_words_that_app_knows(proof, library, tmp_path):
    out = walk(proof, library, tmp_path, ["location.hash='#/videos-all'; 0", "!!document.getElementById('several') + ''", "document.querySelector('.shot').click(); 0",
                                          "document.getElementById('deskKey').click(); 0"], app="old")
    asked = json.loads("\n".join(out).partition("asked: ")[2].splitlines()[0])
    assert out[1] == "false" and asked["do"] == "copy" and asked["name"].endswith(".mov") and Path(asked["paths"][0]).is_file()


def test_years_come_first_until_home_js_says_people(proof, library, tmp_path):
    (tmp_path / "a").mkdir(), (tmp_path / "b").mkdir()
    assert walk(proof, library, tmp_path / "a", [HEADS])[0].startswith("Every year|No date on these|People")
    home = library / "app/data/home.js"
    was = home.read_text()
    try:
        home.write_text(was.replace('"version"', '"first": "people", "version"'))
        assert walk(proof, library, tmp_path / "b", [HEADS])[0].startswith("People|Every year")
    finally:
        home.write_text(was)


def test_undated_pictures_have_their_own_doors_and_name_no_year(proof, library, tmp_path):
    out = walk(proof, library, tmp_path, [HEADS, "[...document.querySelectorAll('a[href^=\"#/undated-\"]')].length + ''", "location.hash='#/undated-old'; 0",
                                          "document.querySelector('h1').innerText + '|' + document.getElementById('rail').innerText.replace(/\\n+/g, '|')",
                                          "document.querySelector('.shot').click(); 0", "document.querySelector('#when strong').innerText"])
    assert "Every year|No date on these|People" in out[0] and out[1] == "2"
    assert out[3].startswith("Old photos|") and "20" not in out[3] and out[5] == "Old photo, no date"
