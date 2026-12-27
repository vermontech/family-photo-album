"""Second privacy net: count the text on each picture (macOS Vision) into WORK/ml/text.jsonl. Resumable.

  .venv/bin/python textscan.py        # reads every embedded picture (run embed.py first)
"""
from __future__ import annotations

import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import common
from embed import load_shards

HERE = Path(__file__).resolve().parent
OUT = common.MLWORK / "text.jsonl"
BUILT = common.MLWORK / "textscan"


def main() -> int:
    source = HERE / "textscan.swift"
    if not BUILT.exists() or BUILT.stat().st_mtime < source.stat().st_mtime:
        subprocess.run(["swiftc", "-O", str(source), "-o", str(BUILT)], check=True)
    while True:
        rows = common.read_jsonl(OUT)
        tries = Counter(r["sha"] for r in rows if "error" in r)
        done = {r["sha"] for r in rows if "error" not in r} | {s for s, n in tries.items() if n >= 3}
        todo = [s for s in load_shards(common.MLWORK / "clip")[0] if s not in done][:200]
        if not todo:
            print("text reader finished: nothing left", flush=True)
            return 0
        jobs = "".join(f"{s}\t{common.thumb_path(common.STAGE, common.APP, s)}\n" for s in todo)
        got = subprocess.run([str(BUILT)], input=jobs, capture_output=True, text=True, timeout=600).stdout
        with OUT.open("a") as f:
            f.write(got)
        print(f"read {len(done) + len(todo)}", flush=True)
        if '"chars"' not in got:
            print("STOP: nothing readable in that batch (drive gone?)", flush=True)
            return 3


if __name__ == "__main__":
    sys.exit(main())
