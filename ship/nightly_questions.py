"""Once a night on this Mac: fetch the newest backup of the answers, make new "Is this ...?" questions, send them if they changed.

  .venv/bin/python ship/nightly_questions.py             one night, now
  .venv/bin/python ship/nightly_questions.py --install   the launchd job (03:40; a Mac asleep then runs it when it wakes)

One line per night in ~/Library/Logs/Family Photos/questions.log, numbers only. Trouble also puts a note in WORK/alarms.
Their live file is never touched: this reads the copies the backup job on the family Mac makes. No photo drive and no model needed.
"Changed" is measured against the file on the family Mac, so a night that could not send is made good by the next one.
"""
from __future__ import annotations

import contextlib
import io
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import backup_answers
import carry_suggest
import sync

HERE = Path(__file__).resolve()
PYTHON = HERE.parents[1] / ".venv/bin/python"
JOB = "family.photos-questions"
LOG = Path.home() / "Library/Logs/Family Photos/questions.log"


@dataclass
class Places:
    host: str = sync.HOST
    copies: str = backup_answers.COPIES_THERE
    site: str = sync.FAMILY_SITE
    here: Path = backup_answers.HERE
    questions: Path = carry_suggest.ROUND
    inbox: Path = backup_answers.ALARMS
    make: list[str] = field(default_factory=lambda: [str(PYTHON), str(HERE.parents[1] / "ml/suggest.py")])
    pause: int = 60  # seconds between tries: a Mac that just woke has no network yet


def fetch(p: Places) -> bytes:
    """The newest backup, whole. Raises ConnectionError."""
    newest = f'cd {sync.shlex.quote(p.copies)} && f="$(ls -t edits-*.json | head -1)" && [ -n "$f" ] && cat "$f"'
    why = ""
    for n in range(3):
        if n:
            time.sleep(p.pause)
        try:
            out = sync.remote(newest, p.host, 60)
        except subprocess.TimeoutExpired:
            why = "no answer in 60 s"
            continue
        if out.returncode == 0 and backup_answers.parsed(out.stdout.encode()) is not None:
            return out.stdout.encode()
        why = f"exit {out.returncode}, {len(out.stdout)} bytes, not a whole backup"
    raise ConnectionError(f"the newest backup could not be fetched, 3 tries ({why})")


def one_night(p: Places) -> str:
    made, trouble = backup_answers.keep(fetch(p), p.here)
    if trouble:
        note(p, f"answers: {trouble}")
    done = subprocess.run(p.make, capture_output=True, timeout=300)
    if done.returncode:
        raise RuntimeError(f"the question maker stopped with exit {done.returncode}")
    asked = len(sync.json.loads(p.questions.read_text())["suggest"])
    with sync.tempfile.TemporaryDirectory() as td:  # the same bytes carry() would send, held against what is there
        out = Path(td) / "app/data/suggest.js"
        out.parent.mkdir(parents=True)
        out.write_bytes(b"FP.suggest(" + p.questions.read_bytes() + b");\n")
        behind = sync.not_the_same([carry_suggest.FILE], Path(td), p.host, p.site)
    words = f"answers {'new' if made else 'unchanged'}, {asked} questions"
    if not behind:
        return f"{words}, same as on the family Mac, not sent"
    with contextlib.redirect_stdout(io.StringIO()):
        there = carry_suggest.carry(p.questions, p.host, p.site)
    if not there:
        raise ConnectionError("the questions did not arrive on the family Mac")
    return f"{words}, sent and read back"


def note(p: Places, text: str) -> None:
    p.inbox.mkdir(parents=True, exist_ok=True)
    (p.inbox / f"{datetime.now():%Y%m%d-%H%M%S-%f}_questions.md").write_text(
        f"Nightly questions: {text}.\nThe app and the answers are not affected. Log: {LOG}\nRun again: {PYTHON} {HERE}\n")


def run(p: Places) -> tuple[int, str]:
    try:
        return 0, one_night(p)
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.TimeoutExpired) as e:
        text = str(e) if type(e) in (ConnectionError, RuntimeError) else type(e).__name__  # other errors may quote a name
        note(p, text)
        return 1, f"ALARM: {text}"


def job() -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>{JOB}</string>
<key>ProgramArguments</key><array><string>{PYTHON}</string><string>{HERE}</string></array>
<key>EnvironmentVariables</key><dict><key>PATH</key><string>/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin</string></dict>
<key>StartCalendarInterval</key><dict><key>Hour</key><integer>3</integer><key>Minute</key><integer>40</integer></dict>
<key>StandardOutPath</key><string>{LOG}</string>
<key>StandardErrorPath</key><string>{LOG}</string>
</dict></plist>
"""


def install() -> int:
    sync.settings.need_host()
    LOG.parent.mkdir(parents=True, exist_ok=True)
    place, me = Path.home() / f"Library/LaunchAgents/{JOB}.plist", f"gui/{os.getuid()}"
    place.write_text(job(), encoding="ascii")
    subprocess.run(["launchctl", "bootout", f"{me}/{JOB}"], capture_output=True)
    time.sleep(1)
    return subprocess.run(["launchctl", "bootstrap", me, str(place)]).returncode


if __name__ == "__main__":
    if sys.argv[1:] == ["--install"]:
        sys.exit(install())
    sync.settings.need_host()
    code, line = run(Places())
    print(f"{datetime.now():%Y-%m-%d %H:%M:%S} {line}", flush=True)
    sys.exit(code)
