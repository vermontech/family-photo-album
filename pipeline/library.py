"""Rules for a family photo library: what is a photo, when was it taken, which copy is shown.

Pure functions, no disk access. The manifest is the file list written by the drive copy
(path, bytes, mtime, ext, kind); hashes come from its checksum pass.
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

# Shelves, best first: when copies of one picture sit on several shelves, the best one shows it.
LIBRARY, ORIGINALS, BIN, SMALL, NOT_PHOTOS = "library", "originals", "bin", "small", "not_photos"
SHELF_ORDER = [LIBRARY, ORIGINALS, BIN, SMALL, NOT_PHOTOS]

# Pictures that belong to a program or a saved web page. Each rule has a name so the report can count it.
NOT_PHOTOS_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("video player thumbnail cache", re.compile(r"/CyberLink/DigitalHome/")),
    ("recycle bin index file", re.compile(r"(^|/)\$I[^/]*$")),
    ("photo stream thumbnail cache", re.compile(r"/MediaStream/Thumbnails/")),
    ("printer software", re.compile(r"^HP_LaserJet|/Program Files|^SYSTEM\.SAV/|^vcredist", re.I)),
    ("music cover or iTunes extra", re.compile(r"/iTunes Media/|/iTunes/Album Artwork/|/AlbumArt[^/]*$|/Folder\.jpg$", re.I)),
    ("saved web page", re.compile(r"/[^/]+_(files|data|data_\d+)/", re.I)),
    ("program or slideshow art", re.compile(r"/Items/(Button|CheckBox)/|/Help/|/styles/|/AccountPictures/", re.I)),
    ("sample picture that came with a program", re.compile(r"/Sample Pictures/|/Sample Videos/|/Tutorial Files/", re.I)),
    ("other program data", re.compile(r"/AppData/(?!Local/Microsoft/Windows Photo Gallery/Original Images/)")),
]
WPG_ORIGINAL = "/Windows Photo Gallery/Original Images/"
SMALL_SIDE = 320  # longest side under this = icon, web button or a tiny copy

GENERIC_FOLDER = re.compile(
    r"^(pictures|my pictures|my albums|photos|photo stream|my photo stream|downloads|desktop|documents|dropbox|"
    r"camera uploads|public|owner|onedrive|email attachments|original images|new folder.*|other|"
    r"icloud photos|shared|music|videos|video clips|saved pictures|camera roll|users|[\d\s\-_.,()]+|"
    r"\d{4}-\d{2} \([a-z]{3}\)-\d+|\$r.*)$", re.I)
WRAPPER_FOLDER = re.compile(r"^(exportedalbum|originals?|edited|web|full size)$", re.I)


def shelf_for(path: str) -> tuple[str, str]:
    """(shelf, reason) from the path alone."""
    probe = "/" + path
    for reason, rule in NOT_PHOTOS_RULES:
        if rule.search(path) or rule.search(probe):
            return NOT_PHOTOS, reason
    if path.startswith("$RECYCLE.BIN/"):
        return BIN, "in the recycle bin"
    if WPG_ORIGINAL in path:
        return ORIGINALS, "kept by Windows Photo Gallery before an edit"
    return LIBRARY, ""


def album_for(path: str) -> str | None:
    """The folder name somebody gave it, or None when the folder says nothing (dates, Downloads, Pictures)."""
    folders = path.split("/")[:-1]
    while folders and WRAPPER_FOLDER.match(folders[-1]):
        folders.pop()
    if not folders or GENERIC_FOLDER.match(folders[-1].strip()):
        return None
    return folders[-1].strip()


def parse_exif_date(raw: object, now: datetime) -> datetime | None:
    """EXIF 'YYYY:MM:DD HH:MM:SS' to a datetime. Blank, zeroed and impossible dates are None."""
    if isinstance(raw, bytes):
        raw = raw.decode("ascii", "ignore")
    m = re.match(r"\s*(\d{4})[:\-/](\d{2})[:\-/](\d{2})(?:[ T](\d{2}):(\d{2}):(\d{2}))?", str(raw or ""))
    if not m:
        return None
    try:
        taken = datetime(*(int(g or 0) for g in m.groups()))
    except ValueError:
        return None
    return taken if 1990 <= taken.year and taken <= now else None


MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
STAMPS = [re.compile(p, re.I) for p in (  # y, m, d, then a time when there is one
    r"(?<!\d)(?P<y>(?:19|20)\d\d)[-_. ](?P<m>\d\d)[-_. ](?P<d>\d\d)(?:[-_. ]+(?:at )?(?P<t>\d\d[-_.]\d\d[-_.]\d\d))?(?!\d)",
    r"(?<!\d)(?P<y>(?:19|20)\d\d)(?P<m>\d\d)(?P<d>\d\d)(?:[-_ ](?P<t>\d{6}))?(?!\d)",
    r"^Image_(?P<y>\d\d)(?P<m>\d\d)(?P<d>\d\d)_(?P<t>\d{6})",
    r"(?<!\d)(?P<y>(?:19|20)\d\d)-(?P<m>\d\d) \([a-z]{3}\)-(?P<d>\d\d?)(?!\d)",
    r"(?<!\d)(?P<m>\d\d?)[-.](?P<d>\d\d?)[-.](?P<y>(?:19|20)\d\d)(?!\d)")]
MONTH_YEAR = re.compile(r"(?<![a-z])(" + "|".join(MONTHS) + r")[a-z]*\.? ?,?((?:19|20)\d\d)(?!\d)|(?<!\d)((?:19|20)\d\d)-(\d\d)(?![\d-])", re.I)
YEAR = re.compile(r"(?<!\d)((?:19|20)\d\d)(?!\d)")


def written_day(name: str, now: datetime) -> datetime | None:
    """A whole date written in a file or folder name: 2013-07-08, 8-3-2012, 20140704_120500, 2011-03 (Mar)-09."""
    for rule in STAMPS:
        if m := rule.search(name):
            clock = re.sub(r"\D", "", m.groupdict().get("t") or "") or "120000"
            year = int(m["y"]) + (2000 if len(m["y"]) == 2 else 0)
            for hms in (clock, "120000"):
                try:
                    day = datetime(year, int(m["m"]), int(m["d"]), int(hms[:2]), int(hms[2:4]), int(hms[4:]))
                    return day if 1900 <= year and day <= now else None
                except ValueError:
                    continue
    return None


def written_month(name: str, now: datetime) -> tuple[int, int | None] | None:
    """(year, month or None) from a folder name: March2003, 2015-05, City Trip 2012. Two different years say nothing."""
    if m := MONTH_YEAR.search(name):
        year, month = (int(m[2]), MONTHS.index(m[1][:3].lower()) + 1) if m[1] else (int(m[3]), int(m[4]))
        if 1 <= month <= 12 and year <= now.year:
            return year, month
    years = {int(y) for y in YEAR.findall(name) if int(y) <= now.year}
    return (years.pop(), None) if len(years) == 1 else None


def best_date(exif: object, mtimes: list[float], now: datetime, paths: list[str] | None = None,
              trip: datetime | None = None) -> tuple[datetime, bool]:
    """(date, guessed). The camera's date, else a date written in the file name; both are facts.
    Then guesses, best first: a day in a folder name, the middle of the dated photos in the same folder (trip),
    the folder's month or year, and last the OLDEST file date among the copies (copying makes dates newer)."""
    taken = parse_exif_date(exif, now)
    if taken:
        return taken, False
    paths = paths or []
    for p in paths:
        if day := written_day(p.rsplit("/", 1)[-1].rsplit(".", 1)[0], now):
            return day, False
    folders = [f for p in paths for f in reversed(p.split("/")[:-1])]
    for f in folders:
        if day := written_day(f, now):
            return day, True
    if trip:
        return trip, True
    oldest = datetime.fromtimestamp(min(mtimes))
    for f in folders:
        if said := written_month(f, now):
            year, month = said
            if oldest.year == year and month in (None, oldest.month):
                return oldest, True
            return datetime(year, month or 7, 1, 12), True
    return oldest, True


def trips(dated: list[tuple[str, datetime]]) -> dict[str, datetime]:
    """Folder -> middle date, for folders whose dated photos were nearly all taken within two months."""
    by_folder: dict[str, list[datetime]] = defaultdict(list)
    for path, when in dated:
        by_folder[path.rpartition("/")[0]].append(when)
    out = {}
    for folder, days in by_folder.items():
        days.sort()
        low, high = days[len(days) // 10], days[-1 - len(days) // 10]
        if len(days) >= 5 and (high - low).days <= 62:
            out[folder] = days[len(days) // 2]
    return out


@dataclass
class Picture:
    sha: str
    kind: str
    ext: str
    bytes: int
    shelf: str
    path: str                                   # the copy that is shown
    paths: list[str] = field(default_factory=list)
    mtimes: list[float] = field(default_factory=list)
    albums: list[str] = field(default_factory=list)


def collapse(rows: list[dict], sha_of: dict[str, str]) -> tuple[list[Picture], dict[str, int], list[dict]]:
    """Exact copies become one Picture. Returns (pictures, not-a-photo counts by reason, rows left out)."""
    groups: dict[str, list[tuple[int, str, dict]]] = defaultdict(list)
    not_photos: dict[str, int] = defaultdict(int)
    left_out: list[dict] = []
    for r in rows:
        shelf, reason = shelf_for(r["path"])
        if shelf == NOT_PHOTOS:
            not_photos[reason] += 1
        elif not r["bytes"]:
            left_out.append({"path": r["path"], "why": "empty file"})
        elif r["path"] not in sha_of:
            left_out.append({"path": r["path"], "why": "no checksum yet"})
        else:
            groups[sha_of[r["path"]]].append((SHELF_ORDER.index(shelf), shelf, r))
    out = []
    for sha, members in groups.items():
        # best shelf, then a named folder, then the shortest path
        members.sort(key=lambda m: (m[0], album_for(m[2]["path"]) is None, len(m[2]["path"]), m[2]["path"]))
        _, shelf, top = members[0]
        albums: list[str] = []
        for _, s, r in members:
            name = album_for(r["path"])
            if s == LIBRARY and name and name.lower() not in [a.lower() for a in albums]:
                albums.append(name)
        out.append(Picture(sha, top["kind"], top["ext"].lower(), top["bytes"], shelf, top["path"],
                           [m[2]["path"] for m in members], [m[2]["mtime"] for m in members], albums))
    return out, dict(not_photos), left_out
