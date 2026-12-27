"""One command for every step. Reads config.toml (settings.py); each step can be stopped and run again.

  python3 album.py basic      scan, thumbnails, videos, places, dates, build: an album by year and folder
  python3 album.py faces      people, things and the private check, then build again
  python3 album.py all        basic, then faces
  python3 album.py <step>     one of: scan thumbs videos places dates look build
  python3 album.py demo       a made-up library in ./demo, to see the app before you use your own photos
  python3 album.py test       every test

Until "faces" has run, no picture has been judged, and what nobody judged is private: years and albums show plain tiles.
"""
from __future__ import annotations

import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import settings
from settings import PHOTOS, ROOT, SITE, WORK

PIPE, ML = ROOT / "pipeline", ROOT / "ml"
APP, WHOLE = SITE / "app", WORK / "all_built"
FILES = ["--manifest", WORK / "manifest.jsonl", "--verify", WORK / "verify.jsonl", "--app", APP, "--work", WORK]
STEPS: dict[str, list[list]] = {
    "scan": [[PIPE / "scan.py", "--root", PHOTOS, "--work", WORK]],
    "thumbs": [[PIPE / "make_thumbs.py", "--root", PHOTOS, *FILES]],
    "videos": [[PIPE / "videos.py", "--root", PHOTOS, *FILES]],
    "places": [[PIPE / "places.py", "--geonames", WORK / "geonames", "--work", WORK]],
    "dates": [[PIPE / "dates.py", "--tags"], [PIPE / "dates.py", "--doors"]],
    # embed first: the text reader, the turns and the walls all start from its vectors. Groups last, they use everything.
    # Groups twice: the first run judges the new pictures, the second groups the faces of the judged ones. Not judged = private.
    "look": [[ML / "embed.py"], [ML / "faces.py"], [ML / "turns.py"], [ML / "textscan.py"], [ML / "old_prints.py"], [ML / "make_groups.py"], [ML / "make_groups.py"], [ML / "suggest.py"]],
    "build": [[PIPE / "build_site.py", *FILES, "--originals", "../Originals", "--originals", PHOTOS]],
}
ORDERS = {"basic": ["scan", "thumbs", "videos", "places", "dates", "build"], "faces": ["look", "dates", "build"]}
ORDERS["all"] = ORDERS["basic"] + ORDERS["faces"]
QUIET = {"HF_HUB_DISABLE_TELEMETRY": "1", "NO_ALBUMENTATIONS_UPDATE": "1", "PYTHONUNBUFFERED": "1"}


def run(step: str) -> None:
    if step == "places" and not (WORK / "geonames").is_dir():
        print("places: skipped, no town list yet (python3 pipeline/get_towns.py)", flush=True)
        return
    for command in STEPS[step]:
        print(f"== {step}: {command[0].name}", flush=True)
        code = subprocess.run([sys.executable, *map(str, command)], env=QUIET | os.environ).returncode
        if code:
            sys.exit(f"STOP: {command[0].name} ended with {code}. Fix that and run the same command again; finished work is kept.")


def test() -> int:
    """Every test file by itself, side by side: they share nothing. The page tests are the slow ones, so those are dealt out in three."""
    env = os.environ | {"FAMILY_ALBUM_CONFIG": os.devnull}  # never your own library
    py = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]
    suites = {"viewer/test_data.mjs": ["node", "--test", "viewer/test_data.mjs"]}
    for f in sorted(p for d in (".", "pipeline", "ml", "ship") for p in (ROOT / d).glob("test_*.py")):
        name = str(f.relative_to(ROOT))
        tests = [f"{name}::{line[4:line.index('(')]}" for line in f.read_text(encoding="utf-8").splitlines() if line.startswith("def test_")]
        if f.name == "test_page.py":
            suites |= {f"{name} ({k + 1} of 3)": [*py, *tests[k::3]] for k in range(3) if tests[k::3]}
        else:
            suites[name] = [*py, name]
    with ThreadPoolExecutor(max(2, min(6, (os.cpu_count() or 2) - 1))) as pool:
        done = dict(zip(suites, pool.map(lambda c: subprocess.run(c, cwd=ROOT, env=env, capture_output=True, text=True), suites.values())))
    for name, r in done.items():
        total = [x for x in r.stdout.splitlines() if " passed" in x or " failed" in x or x.endswith(tuple("0123456789")) and " pass " in x]
        print(f"{'ok    ' if r.returncode == 0 else 'FAILED'} {name}: {total[-1].strip() if total else '?'}")
        if r.returncode:
            print(r.stdout[-6000:] + r.stderr[-2000:])
    return int(any(r.returncode for r in done.values()))


def main() -> int:
    what = sys.argv[1] if len(sys.argv) == 2 else ""
    if what == "test":
        return test()
    if what == "demo":
        return subprocess.run([sys.executable, str(ROOT / "ship/demo_site.py"), str(ROOT / "demo")]).returncode
    steps = ORDERS.get(what) or ([what] if what in STEPS else [])
    if not steps:
        sys.exit(__doc__)
    if not settings.CONFIG.is_file():
        sys.exit("There is no config.toml yet: cp config.example.toml config.toml, then say where your photos are.")
    WHOLE.unlink(missing_ok=True)
    for step in steps:
        run(step)
    if what == "all":
        WHOLE.touch()  # ship/sync.py sends the full-size files only after this
    print(f"\nOpen this: {SITE / 'Family Photos.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
