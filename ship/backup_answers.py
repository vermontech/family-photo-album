"""Copies of what the family says in the app ("Who is this?"), every 2 minutes, in two places. Their live file is only read.

  python3 backup_answers.py --install   the job on the family Mac (its own copies there, also after a restart, without this Mac)
  python3 backup_answers.py --loop      the copies on this Mac, and the alarm

A copy gets a time-stamped name, is never overwritten or deleted, and is skipped when it equals the last one.
An alarm is one line in the log and a file in WORK/alarms, when the live file gets smaller, a person loses an answer, or the file stops being readable.
Counts only in the log and the rings: the files hold family names. Restore: cp <copy> over edits.json with the app closed.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

import sync
from sync import settings

HERE = settings.WORK / "edits_backups"
COPIES_THERE = settings.COPIES_THERE
ALARMS = settings.WORK / "alarms"  # one small file per alarm: look here, or point your own bell at it
JOB = "family.photos.backup"
EVERY = 120
ALIVE = settings.WORK / "answers.alive"
LIVE = """f="$(sudo -n sh -c 'ls -t /Users/*/Library/"Application Support/Family Photos/edits.json" 2>/dev/null | head -1')"; [ -n "$f" ] && sudo -n cat "$f\""""

ON_THE_FAMILY_MAC = r"""#!/bin/bash
# usage: backup_answers.sh [folder for the copies] [file to read, for the test]. Run by launchd every 2 minutes.
DIR="${1:-/Users/Shared/Family Photos Backups}"; umask 077; mkdir -p "$DIR"; new="$DIR/.new"
read_live() {
  if [ -n "$1" ]; then cat "$1"; else
    f="$(sudo -n sh -c 'ls -t /Users/*/Library/"Application Support/Family Photos/edits.json" 2>/dev/null | head -1')"
    [ -n "$f" ] && sudo -n cat "$f"
  fi
}
whole() { /usr/bin/perl -MJSON::PP -0777 -ne 'exit(ref(decode_json($_)) eq "HASH" ? 0 : 1)' "$new" 2>/dev/null && [ -s "$new" ]; }
kind=json
read_live "$2" >"$new" || exit 1
if ! whole; then sleep 2; read_live "$2" >"$new" || exit 1; whole || kind=broken; fi  # caught in the middle of a save? look again
last="$(ls -t "$DIR"/edits-*."$kind" 2>/dev/null | head -1)"
if [ -n "$last" ] && cmp -s "$new" "$last"; then rm -f "$new"; exit 0; fi
mv -n "$new" "$DIR/edits-$(date +%Y%m%d-%H%M%S).$kind"
"""


def job(folder: str = COPIES_THERE) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>{JOB}</string>
<key>UserName</key><string>{settings.ADMIN}</string>
<key>ProgramArguments</key><array><string>/bin/bash</string><string>{folder}/backup_answers.sh</string></array>
<key>RunAtLoad</key><true/>
<key>StartInterval</key><integer>{EVERY}</integer>
</dict></plist>
"""


def parsed(data: bytes) -> dict | None:
    try:
        d = json.loads(data)
        return d if isinstance(d, dict) else None
    except ValueError:
        return None


def answered(d: dict) -> set[str]:
    return {i for i, name in d.get("names", {}).items() if name} | set(d.get("same", {})) | set(d.get("hidden", [])) | set(d.get("later", []))


def counts(d: dict) -> str:
    return f"{sum(bool(n) for n in d.get('names', {}).values())} names, {len(d.get('same', {}))} joined, {len(d.get('hidden', []))} hidden, {len(d.get('asked', []))} asked"


def what_is_wrong(before: bytes, now: bytes) -> str:
    """'' when the new file is as good as the last one. Numbers only, never a name."""
    old, new = parsed(before), parsed(now)
    if new is None:
        return f"the answers file cannot be read as it is now ({len(now)} bytes)"
    if old is None:
        return ""
    lost = answered(old) - answered(new)
    unnamed = {i for i, n in old.get("names", {}).items() if n} - {i for i, n in new.get("names", {}).items() if n}
    if lost:
        return f"{len(lost)} people lost their answer ({counts(old)} -> {counts(new)})"
    if unnamed:
        return f"{len(unnamed)} names gone, but those people were joined, hidden or skipped instead: most likely a correction ({counts(new)})"
    if len(now) < len(before):
        return f"the file got smaller, {len(before)} -> {len(now)} bytes, nobody lost an answer: most likely a shorter name ({counts(new)})"
    return ""


def copies(folder: Path, kind: str = "json") -> list[Path]:
    return sorted(folder.glob(f"edits-*.{kind}"), key=lambda f: f.stat().st_mtime_ns)


def keep(data: bytes, folder: Path) -> tuple[Path | None, str]:
    """(the new copy or None, what to ring about or '')."""
    folder.mkdir(parents=True, exist_ok=True)
    good = parsed(data) is not None
    same_kind, last = copies(folder, "json" if good else "broken"), copies(folder)
    if same_kind and same_kind[-1].read_bytes() == data:
        return None, ""
    trouble = what_is_wrong(last[-1].read_bytes(), data) if last else "" if good else what_is_wrong(b"{}", data)
    stamp, end = f"{datetime.now():%Y%m%d-%H%M%S}", "json" if good else "broken"
    with tempfile.NamedTemporaryFile(dir=folder, prefix=".", delete=False) as f:
        f.write(data)
    try:
        for n in range(1, 100):
            dest = folder / f"edits-{stamp}{f'-{n}' if n > 1 else ''}.{end}"
            try:
                os.link(f.name, dest)  # refuses when the name is taken: a copy is never overwritten
                break
            except FileExistsError:
                continue
    finally:
        os.unlink(f.name)
    return dest, trouble


def ring(text: str, alarms: Path = ALARMS) -> None:
    alarms.mkdir(parents=True, exist_ok=True)
    (alarms / f"{datetime.now():%Y%m%d-%H%M%S-%f}_answers.md").write_text(f"Answers backup: {text}. Every copy is kept.\n")


def look(folder: Path = HERE) -> None:
    out = subprocess.run([*sync.shlex.split(sync.SSH), sync.HOST, LIVE], capture_output=True, timeout=60)
    if out.returncode or not out.stdout:
        sync.say("the family Mac did not give the file this time")
        return
    data = out.stdout
    if parsed(data) is None:  # in the middle of a save? look again
        time.sleep(2)
        data = subprocess.run([*sync.shlex.split(sync.SSH), sync.HOST, LIVE], capture_output=True, timeout=60).stdout
    made, trouble = keep(data, folder)
    ALIVE.touch()  # the file was read just now, also when there was nothing new to keep
    if made:
        sync.say(f"copy {len(copies(folder))}: {made.name}, {counts(parsed(data) or {})}")
    if trouble:
        sync.say(f"ALARM: {trouble}")
        ring(trouble)


def install() -> int:
    if not settings.ADMIN:
        sys.exit("config.toml: [family_mac] admin comes first")
    sync.remote(f'sudo -n mkdir -p "{COPIES_THERE}" && sudo -n chown {settings.ADMIN} "{COPIES_THERE}" && chmod 755 "{COPIES_THERE}"', sync.HOST, 30)
    with tempfile.TemporaryDirectory() as td:
        out = Path(td)
        (out / "backup_answers.sh").write_text(ON_THE_FAMILY_MAC, encoding="ascii")
        (out / f"{JOB}.plist").write_text(job(), encoding="ascii")
        failed, err = sync.rsync(["./backup_answers.sh", f"./{JOB}.plist"], out, sync.HOST, COPIES_THERE, compare="--checksum")
        if failed:
            sync.say(f"not sent: {err}")
            return 1
    done = sync.remote(f"""set -e; P=/Library/LaunchDaemons/{JOB}.plist
sudo -n install -o root -g wheel -m 644 "{COPIES_THERE}/{JOB}.plist" $P; plutil -lint -s $P
sudo -n launchctl bootout system/{JOB} 2>/dev/null || true; sleep 1; sudo -n launchctl bootstrap system $P; sleep 4
sudo -n launchctl print system/{JOB} | grep -E "runs|last exit"; ls "{COPIES_THERE}" | grep -c "edits-" """, sync.HOST, 60)
    print(done.stdout.strip(), done.stderr.strip())
    return done.returncode


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--install", action="store_true")
    ap.add_argument("--loop", action="store_true")
    a = ap.parse_args()
    if a.install == a.loop:
        ap.error("say --install or --loop")
    settings.need_host()
    if a.install:
        return install()
    while True:
        try:
            look()
        except (OSError, subprocess.TimeoutExpired) as e:
            sync.say(f"no look this time: {type(e).__name__}")
        time.sleep(EVERY)


if __name__ == "__main__":
    sys.exit(main())
