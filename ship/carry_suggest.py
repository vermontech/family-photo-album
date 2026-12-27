"""Carry the newest round of suggestions ("Is this ...?") to the open walk on the family Mac: one small file, at once.

  python3 carry_suggest.py --loop

WORK/suggest.json goes to app/data/suggest.js as FP.suggest(<the file as it is>); nothing else is sent, so the open page
is never told about a new build. rsync writes a temp file there and renames it, so the walk never reads half a file.
It holds family names: never on the view-only page (ship/web_view.py serves only the files it names), never in git.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import sync
from sync import settings

ROUND = sync.STAGE.parent / "suggest.json"
FILE = "./app/data/suggest.js"


def carry(source: Path, host: str, dest: str) -> bool:
    """True when the file on the family Mac reads back the same. A half-written or missing round changes nothing there."""
    try:
        data = source.read_bytes()
        json.loads(data)
    except (OSError, ValueError):
        return False
    with tempfile.TemporaryDirectory() as td:
        out = Path(td)
        (out / FILE).parent.mkdir(parents=True)
        (out / FILE).write_bytes(b"FP.suggest(" + data + b");\n")
        failed, err = sync.rsync([FILE], out, host, dest, compare="--checksum")
        wrong = err if failed else ", ".join(sync.not_the_same([FILE], out, host, dest))
    sync.say(f"suggestions NOT there: {wrong}" if wrong else f"suggestions on the family Mac: {len(data)} bytes")
    return not wrong


def main() -> int:
    if sys.argv[1:] != ["--loop"]:
        sys.exit("usage: carry_suggest.py --loop")
    settings.need_host()
    sent = None
    while True:
        try:
            now = (ROUND.stat().st_mtime_ns, ROUND.stat().st_size) if ROUND.exists() else None
            if now and now != sent and carry(ROUND, sync.HOST, sync.FAMILY_SITE):
                sent = now
        except (OSError, subprocess.TimeoutExpired) as e:
            sync.say(f"suggestions: the family Mac did not answer ({type(e).__name__}), next try soon")
        time.sleep(3)


if __name__ == "__main__":
    sys.exit(main())
