"""Where things are. Every path, host and address of your family lives in config.toml, which git ignores.

No config.toml: everything stays inside ./library beside this file, there is no other Mac, and nobody may look.
FAMILY_ALBUM_CONFIG names another config file; the tests and the demo use that to stay away from a real library.
"""
from __future__ import annotations

import os
import sys
import tomllib
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
CONFIG = Path(os.environ.get("FAMILY_ALBUM_CONFIG") or ROOT / "config.toml")
_all = tomllib.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.is_file() else {}
_library, _mac, _web = (_all.get(part, {}) for part in ("library", "family_mac", "web"))


def _place(value: str) -> Path:
    p = Path(value).expanduser()
    return p if p.is_absolute() else ROOT / p


def _this_macs_zone() -> str:
    _, found, name = str(Path("/etc/localtime").resolve()).partition("zoneinfo/")
    return name if found else "UTC"


PHOTOS = _place(_library.get("photos") or "library/originals")      # only ever read
WORK = _place(_library.get("work") or "library/work")               # everything the passes learn; private
SITE = _place(_library.get("site") or "library/Family Photos")      # the folder that ships
TIMEZONE = ZoneInfo(_library.get("timezone") or _this_macs_zone())  # video clocks run in UTC
NEVER_WRITE = tuple(str(_place(p)) for p in _library.get("never_write", []))

HOST = _mac.get("host", "")  # the ssh name of the Mac the album is for; "" = there is none
ADMIN = _mac.get("admin", "")  # the account you log in with there; its jobs run as this account, never as root
FAMILY_SITE = _mac.get("site", "/Users/Shared/Family Photos")
COPIES_THERE = _mac.get("answers_backups", "/Users/Shared/Family Photos Backups")
APP_INTEL = bool(_mac.get("intel", True))

WEB = _web.get("folder", "/Users/Shared/Family Photos Web")
ADDRESS, PORT = _web.get("address", "127.0.0.1"), int(_web.get("port", 8480))
MAY_LOOK = list(_web.get("may_look", []))
WEB_NAMES = list(_web.get("names", ["localhost"]))


def need_host() -> str:
    if not HOST:
        sys.exit("There is no family Mac in config.toml yet: fill in [family_mac] host (docs/SETUP.md, step 6).")
    return HOST
