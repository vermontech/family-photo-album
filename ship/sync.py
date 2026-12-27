"""Send the app folder to the family Mac over ssh, what makes it whole first.

  python3 sync.py --once            one round: everything that is new, then the catalogue
  python3 sync.py --loop            rounds until stopped; survives the family Mac sleeping and the drive dropping

Order in a round: thumbnails and faces, then the page and catalogue, then videos and previews. home.js is the
switch to a new build, so it goes last in its round, and only when every thumbnail its catalogue names is on the family Mac.
When all of that is there, the full-size originals follow in 1 GB pieces, newest years first.
Files are named by content, so a file that is there with the right size is finished. Nothing is ever deleted there.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shlex
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings  # noqa: E402

SITE, STAGE = settings.SITE, settings.WORK / "stage"
HOST, FAMILY_SITE = settings.HOST, settings.FAMILY_SITE
STAGE_KEEPS = 500_000_000  # bytes of thumbnail copies on this Mac
PHOTOS = "Originals"  # beside the app folder, on the photo drive and on the family Mac: where the page looks
# one ssh per stream on purpose: a home line often gives four connections more than one
SSH = "ssh -o ControlPath=none -o BatchMode=yes -o ConnectTimeout=15 -o ServerAliveInterval=15 -o ServerAliveCountMax=4"
STREAMS = 4
ALL_BUILT = STAGE.parent / "all_built"  # album.py writes it last: until then the drive belongs to the passes, not the originals
HEX = "0123456789abcdef"


def say(line: str) -> None:
    print(f"{datetime.now():%H:%M:%S} {line}", flush=True)


def remote(command: str, host: str, timeout: int = 60) -> subprocess.CompletedProcess:
    where = [*shlex.split(SSH), host] if host else ["sh", "-c"]  # no host: a folder on this Mac
    return subprocess.run([*where, command], capture_output=True, text=True, timeout=timeout)


def rsync(sources: list[str], site: Path, host: str, dest: str, extra: tuple[str, ...] = (),
          compare: str = "--size-only") -> tuple[int, str]:
    """-R keeps app/t/3f/ as the path on their side. No --delete, ever.

    compare: a file named by its content never changes, so its size is enough. A file whose content changes under the
    same name needs "--checksum", ALONE: the family Mac's own rsync lets --size-only win over it and keeps the old file."""
    target = f"{host}:{dest}/" if host else f"{dest}/"
    cmd = ["rsync", "-rtR", compare, "--timeout=90", "--chmod=D755,F644", "--exclude=._*", "--exclude=.DS_Store",
           "--exclude=*.part", "-e", SSH, *extra, *sources, target]
    done = subprocess.run(cmd, cwd=site, capture_output=True, text=True)
    return done.returncode, (done.stderr.strip().splitlines() or [""])[-1]


def shard_jobs(site: Path, kind: str, inside: str = "app/") -> list[list[str]]:
    """Sixteen jobs per kind, one per first hex digit."""
    jobs = [[f"./{inside}{kind}/{d.name}" for d in sorted((site / inside / kind).glob(f"{c}[0-9a-f]")) if d.is_dir()] for c in HEX]
    return [j for j in jobs if j]


def send(jobs: list[list[str]], site: Path, host: str, dest: str, what: str, compare: str = "--size-only") -> bool:
    if not jobs:
        return True
    began = time.monotonic()
    with ThreadPoolExecutor(STREAMS) as pool:
        results = list(pool.map(lambda j: rsync(j, site, host, dest, compare=compare), jobs))
    bad = [err for code, err in results if code]
    say(f"{what}: {len(jobs) - len(bad)}/{len(jobs)} parts sent in {(time.monotonic() - began) / 60:.1f} min"
        + (f"; stopped on: {bad[0]}" if bad else ""))
    return not bad


def read_call(path: Path) -> dict:
    """The JSON inside FP.home(...); or FP.catalog(...);"""
    text = path.read_text(encoding="utf-8")
    return json.loads(text[text.index("(") + 1:text.rindex(")")])


def catalog_ids(site: Path) -> tuple[str, set[str]]:
    """(catalogue file name, every picture id in it), read from the build on disk."""
    home = read_call(site / "app/data/home.js")
    ids = read_call(site / "app/data" / home["catalog"])["id"]
    return home["catalog"], {ids[i:i + 16] for i in range(0, len(ids), 16)}


def original_pieces(site: Path, size: int = 1_000_000) -> list[list[str]]:
    """Every full-size file the page can open, videos first, then newest first, cut into pieces of about `size` KB."""
    home = read_call(site / "app/data/home.js")
    c = read_call(site / "app/data" / home["catalog"])
    pieces: list[list[str]] = [[]]
    held = 0
    for n in sorted(range(len(c["name"])), key=lambda n: (c["shelf"][n] != 0, not c["flags"][n] & 2, -int(c["when"][n]))):
        if held > size:
            pieces.append([])
            held = 0
        pieces[-1].append(f"{c['folders'][c['folder'][n]]}/{c['name'][n]}".lstrip("/"))
        held += c["kb"][n]
    return [p for p in pieces if p]


def send_originals(site: Path, host: str, dest: str) -> bool:
    """Stops early when a new build is waiting, so nobody waits for it behind 130 GB."""
    photos, stamp = settings.PHOTOS if site == settings.SITE else site.parent / PHOTOS, build_stamp(site)
    if not photos.is_dir():
        return False
    pieces = original_pieces(site)
    for n, files in enumerate(pieces, 1):
        if build_stamp(site) != stamp:
            return False
        jobs = [files[k::STREAMS] for k in range(STREAMS) if files[k::STREAMS]]

        def go(names: list[str]) -> tuple[int, str]:
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt") as listing:
                listing.write("\0".join(names))
                listing.flush()
                return rsync(["./"], photos, host, f"{str(Path(dest).parent)}/{PHOTOS}",
                             ("--from0", f"--files-from={listing.name}", "--partial"))

        with ThreadPoolExecutor(STREAMS) as pool:
            bad = [err for code, err in pool.map(go, jobs) if code]
        say(f"originals {n}/{len(pieces)}" + (f": stopped on: {bad[0]}" if bad else ""))
        if bad:
            return False
    return True


def files_there(host: str, dest: str, kind: str) -> set[str]:
    find = f"find {shlex.quote(f'{dest}/app/{kind}')} -type f -name '*.jpg'"
    out = remote(find, host, 180) if host else subprocess.run(["bash", "-c", find], capture_output=True, text=True)
    if out.returncode:
        raise ConnectionError(out.stderr.strip()[-200:] or "the family Mac did not answer")
    return set(re.findall(r"/([0-9a-f]{16})\.jpg$", out.stdout, re.M))


def not_the_same(files: list[str], here: Path, host: str, dest: str) -> list[str]:
    """Which of these files read back differently (or not at all) on the family Mac."""
    out = remote("cd " + shlex.quote(dest) + " && shasum -a 256 " + " ".join(map(shlex.quote, files)), host, 60).stdout
    theirs = {name: digest for digest, _, name in (line.partition("  ") for line in out.splitlines())}
    return [f for f in files if theirs.get(f) != hashlib.sha256((here / f).read_bytes()).hexdigest()]


def publish(site: Path, host: str, dest: str) -> bool:
    """The page and catalogue, then home.js. Works from a private copy so a build that runs now cannot mix two versions."""
    with tempfile.TemporaryDirectory() as td:
        still = Path(td)
        (still / "app/data").mkdir(parents=True)
        code = [f"app/{f.name}" for f in sorted((site / "app").iterdir()) if f.suffix in (".js", ".css") and f.name[0] != "."]
        for f in ("Family Photos.html", "app/data/home.js", *code):
            (still / f).write_bytes((site / f).read_bytes())
        name = read_call(still / "app/data/home.js")["catalog"]
        (still / "app/data" / name).write_bytes((site / "app/data" / name).read_bytes())
        _, ids = catalog_ids(still)
        missing = ids - files_there(host, dest, "t")
        if missing:
            say(f"catalogue held back: {len(missing)} of {len(ids)} thumbnails are not on the family Mac yet")
            return False
        # contents can change without the size changing here, so these compare by checksum
        for part in ([f"./app/data/{name}", *(f"./{f}" for f in code), "./Family Photos.html"], ["./app/data/home.js"]):
            failed, err = rsync(part, still, host, dest, compare="--checksum")
            if failed:
                say(f"catalogue not sent: {err}")
                return False
            if stale := not_the_same(part, still, host, dest):  # rsync saying it went well is not proof
                say(f"NOT PUBLISHED: the family Mac still has an old {', '.join(stale)}")
                return False
    say(f"published {name}: {len(ids)} pictures, every thumbnail is on the family Mac, page read back")
    import web_view  # it uses this file too
    # the view-only page follows. Trouble there is said in the log and never holds this one back.
    try:
        web_view.publish(site, host, f"{Path(dest).parent}/{Path(web_view.WEB).name}")
    except (OSError, ValueError, KeyError, IndexError, subprocess.TimeoutExpired) as e:
        say(f"view-only page NOT updated: {type(e).__name__}: {str(e)[:200]}")
    return True


def build_stamp(site: Path) -> int:
    home = site / "app/data/home.js"
    return home.stat().st_mtime_ns if home.exists() else 0


def prune_stage(stage: Path, keep_bytes: int = STAGE_KEEPS) -> int:
    """This Mac is short of disk: keep only the newest thumbnails for the subject pass. Only copies go, never the one
    good file: the pass records a picture after its files are on the photo drive, and nothing unrecorded is touched."""
    log = stage.parent / "results.jsonl"
    if not log.exists():
        return 0
    recorded = set()
    for line in log.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue  # the line being written right now
        if "error" not in r:
            recorded.add(r["sha"][:16])
    files = sorted(((f.stat(), f) for f in (stage / "t").glob("[0-9a-f][0-9a-f]/*.jpg")), key=lambda x: -x[0].st_mtime)
    held = gone = 0
    for st, f in files:
        held += st.st_size
        if held > keep_bytes and f.stem in recorded:
            f.unlink()
            gone += 1
    return gone


def essentials(site: Path, host: str, dest: str, stage: Path | None = None) -> bool:
    """What the app needs to be whole: every thumbnail and face, then the catalogue that names them."""
    if stage and (stage / "t").is_dir():  # the same thumbnails on this Mac's fast disk, while the pass keeps the drive busy
        send(shard_jobs(stage, "t", ""), stage, host, f"{dest}/app", "new thumbnails")
        if gone := prune_stage(stage):
            say(f"{gone} older thumbnail copies removed from this Mac, the photo drive has them")
    ok = send(shard_jobs(site, "t"), site, host, dest, "thumbnails")
    if (site / "app/f").is_dir():
        ok &= send([["./app/f"]], site, host, dest, "faces", "--checksum")
    if ok and (site / "app/data/home.js").exists():
        ok &= publish(site, host, dest)
    return ok


def round_trip(site: Path, host: str, dest: str, stage: Path | None = None) -> bool:
    if not (site / "app/t").is_dir():
        say(f"{site} is not there (drive not mounted?)")
        return False
    first = sent = build_stamp(site)
    ok = essentials(site, host, dest, stage)
    # previews take hours, so they go in slices: a new build made meanwhile arrives after the slice, not after the round
    for kind, what in (("v", "videos"), ("p", "previews")):  # a video without its file does not play; a photo without its preview still shows
        for n, shards in enumerate(shard_jobs(site, kind), 1):
            ok &= send([shards[k::STREAMS] for k in range(STREAMS) if shards[k::STREAMS]], site, host, dest, f"{what} slice {n}")
            if build_stamp(site) != sent:
                sent = build_stamp(site)
                ok &= essentials(site, host, dest, stage)
    if sent != first:  # videos made after their turn in this round: they do not wait behind hours of originals
        ok &= send(shard_jobs(site, "v"), site, host, dest, "newest videos")
    return ok


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--site", type=Path, default=SITE)
    ap.add_argument("--host", default=HOST)
    ap.add_argument("--dest", default=FAMILY_SITE)
    ap.add_argument("--originals", action="store_true", help="also send the full-size files, after everything else")
    ap.add_argument("--pause", type=int, default=120, help="seconds between rounds")
    a = ap.parse_args()
    if a.once == a.loop:
        ap.error("say --once or --loop")
    if a.dest == settings.FAMILY_SITE and not a.host:
        settings.need_host()
    while True:
        awake, stamp = None, build_stamp(a.site)
        try:
            up = remote(f"mkdir -p {shlex.quote(a.dest + '/app')}", a.host, 40)
            if up.returncode:
                raise ConnectionError(up.stderr.strip()[-200:])
            # the family Mac sleeps after a minute idle; this holds it awake only while this connection is open
            awake = subprocess.Popen([*shlex.split(SSH), a.host, "caffeinate -i cat >/dev/null"], stdin=subprocess.PIPE,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            ok = round_trip(a.site, a.host, a.dest, STAGE)
            if ok and a.originals and ALL_BUILT.exists():
                ok = send_originals(a.site, a.host, a.dest)
                if ok:
                    say("everything is on the family Mac, originals too")
        except (ConnectionError, subprocess.TimeoutExpired, OSError, ValueError) as e:
            say(f"round stopped: {type(e).__name__}: {str(e)[:200]}")
            ok = False
        finally:
            if awake:
                awake.kill()  # the far end of the pipe closes and caffeinate leaves with it
                awake.wait()
        if a.once:
            return 0 if ok else 1
        time.sleep(a.pause)
        built = ALL_BUILT.exists()
        while ok and build_stamp(a.site) == stamp and ALL_BUILT.exists() == built:  # all sent: leave the drive alone until something is new
            time.sleep(30)


if __name__ == "__main__":
    sys.exit(main())
