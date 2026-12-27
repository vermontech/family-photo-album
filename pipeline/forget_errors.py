"""Drop the would-not-open lines from results.jsonl so the next pass looks at those files again. usage: forget_errors.py results.jsonl [videos.jsonl]"""
import json
import os
import shutil
import sys
from pathlib import Path

from make_thumbs import read_jsonl


def rewrite(log: Path, keep: list[dict]) -> None:
    shutil.copyfile(log, log.with_suffix(".before_redo.jsonl"))
    part = log.with_suffix(".part")
    part.write_text("".join(json.dumps(r) + "\n" for r in keep), encoding="utf-8")
    os.replace(part, log)


def main(log: Path, videos: Path | None = None) -> None:
    rows = read_jsonl(log)
    # a "video" that had nothing to play may be a photo with a video's name: look at the file itself again
    shots = read_jsonl(videos) if videos else []
    again = {r["sha"] for r in shots if "error" in r}
    keep = [r for r in rows if "error" not in r and r["sha"] not in again]
    rewrite(log, keep)
    if videos:
        rewrite(videos, [r for r in shots if "error" not in r])
    print(f"{len(rows) - len(keep)} verdicts erased, {len(keep)} kept")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
