"""The view-only copy of the app that a relative opens in a browser: Apple's own httpd on the family Mac, read only, private network only.

  python3 web_view.py --install     put the server on the family Mac and start it (no password needed)
  python3 web_view.py --publish     send the visitors' catalogue and allow lists now (sync.py does this with every build)

What visitors get is the catalogue without every private picture: not judged, under the privacy line, on the papers list, thrown
away, or the same picture as one of those. The server answers for an id only when it is on the allow list made from that
catalogue, so a private picture is refused by its address too, and so is anything nobody thought of.
"""
from __future__ import annotations

import argparse
import json
import shlex
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote

import sync
from sync import settings

WEB = settings.WEB  # beside the app folder, never inside it
ADDRESS, PORT = settings.ADDRESS, settings.PORT  # the family Mac on your private network
MAY_LOOK = settings.MAY_LOOK  # the only machines that get an answer; empty = nobody
NAMES = settings.WEB_NAMES
LINE = 15  # CONTRACT.md section 6: under it is private, and a missing score is 0
PRIVATE_SHELVES = {"bin"}  # thrown away
MODULES = "mpm_event unixd authz_core authz_host allowmethods rewrite headers mime deflate filter log_config setenvif reqtimeout"


# -------- what visitors may see --------

def steps_off(steps: list[int]) -> list[int]:
    at, out = 0, []
    for s in steps:
        at += s
        out.append(at)
    return out


def steps_on(rows: list[int]) -> list[int]:
    return [n - (rows[k - 1] if k else 0) for k, n in enumerate(rows)]


def id_at(c: dict, n: int) -> str:
    return c["id"][16 * n:16 * n + 16]


def public_rows(c: dict) -> list[int]:
    count = len(c["name"])
    papers = {n for g in c.get("subjects", []) if g["id"] == "papers" for n in steps_off(g["rows"])}
    hidden = {id_at(c, n) for n in range(count)
              if c["score"][n] < LINE or n in papers or c["shelves"][c["shelf"][n]] in PRIVATE_SHELVES}
    # a picture judged private is private in every copy; one that passed by itself is not hidden by a copy nobody has judged yet
    judged_private = {id_at(c, n) for n in range(count) if n in papers or 0 < c["score"][n] < LINE}
    family: dict[str, set[str]] = {}
    for copy, better in c.get("twins", {}).items():
        family.setdefault(better, {better}).add(copy)
    for same in family.values():
        if same & judged_private:
            hidden |= same
    return [n for n in range(count) if id_at(c, n) not in hidden]


def twins_left(c: dict, row: dict[str, int]) -> dict[str, str]:
    """The repeats among the pictures visitors may see. If the best copy is held back, the best of the rest stands in for it."""
    family: dict[str, set[str]] = {}
    for copy, better in c.get("twins", {}).items():
        family.setdefault(better, {better}).add(copy)
    out = {}
    for better, same in family.items():
        # the order of CONTRACT.md section 8: a real date, more pixels, the higher score, the lower id
        seen = sorted(same & row.keys(), key=lambda i: (i != better, c["flags"][row[i]] & 1, -c["w"][row[i]] * c["h"][row[i]], -c["score"][row[i]], i))
        out |= {i: seen[0] for i in seen[1:]}
    return out


def web_catalog(c: dict) -> dict:
    """The same catalogue with the private rows gone, and every word that only those used."""
    keep = public_rows(c)
    new_row = {n: k for k, n in enumerate(keep)}
    ids = {id_at(c, n) for n in keep}
    out: dict = {"id": "".join(id_at(c, n) for n in keep), "tone": "".join(c["tone"][6 * n:6 * n + 6] for n in keep)}
    for col in ("when", "flags", "w", "h", "name", "copies", "seconds", "kb", "gps", "score"):
        out[col] = [c[col][n] for n in keep]
    for col, words in (("folder", "folders"), ("camera", "cameras"), ("shelf", "shelves")):
        first = {"cameras": [""], "shelves": ["library"]}.get(words, [])
        used = list(dict.fromkeys(first + [c[words][c[col][n]] for n in keep]))
        place = {w: k for k, w in enumerate(used)}
        out[words], out[col] = used, [place[c[words][c[col][n]]] for n in keep]
    for by_id in ("turns", "focus"):
        out[by_id] = {i: v for i, v in c.get(by_id, {}).items() if i in ids}
    if "undated" in c:
        out["undated"] = {door: [i for i in found if i in ids] for door, found in c["undated"].items()}
    out["twins"] = twins_left(c, {id_at(c, n): n for n in keep})
    for kind in ("albums", "people", "subjects", "places", "words"):
        groups = []
        for g in c.get(kind, []):
            rows = [new_row[n] for n in steps_off(g["rows"]) if n in new_row]
            if rows:
                best = {"best": [new_row[n] for n in g["best"] if n in new_row]} if "best" in g else {}
                groups.append({k: v for k, v in g.items() if k in ("id", "name", "near", "likely")} | {"rows": steps_on(rows)} | best)
        out[kind] = groups
    people = {g["id"] for g in out["people"]}
    for g in out["people"]:
        g.update({k: [p for p in g[k] if p in people] for k in ("near", "likely") if k in g})
    return out


def as_apache_writes(path: str) -> str:
    """A path the way httpd's own escape map spells it: the allow list cannot hold a space."""
    return "".join(ch if len(ch) == 1 else ch.lower() for ch in _pieces(quote(path.encode(), safe="$-_.+!*'(),:@&=/~")))


def _pieces(text: str) -> list[str]:
    out, k = [], 0
    while k < len(text):
        size = 3 if text[k] == "%" else 1
        out.append(text[k:k + size])
        k += size
    return out


def allow_lists(c: dict) -> tuple[str, str]:
    """(ids and people, full-size files) as httpd RewriteMap text, made from the visitors' catalogue only."""
    count = len(c["name"])
    names = [id_at(c, n) for n in range(count)] + [g["id"] for g in c["people"]]
    files = [as_apache_writes(f"{c['folders'][c['folder'][n]]}/{c['name'][n]}".lstrip("/")) for n in range(count)]
    return "".join(f"{x} yes\n" for x in names), "".join(f"{x} yes\n" for x in files)


def web_home(home: dict, c: dict) -> dict:
    library = [n for n in range(len(c["name"])) if c["shelves"][c["shelf"][n]] == "library"]
    videos = sum(bool(c["flags"][n] & 2) for n in library)
    photos = sum(not c["flags"][n] & 2 and id_at(c, n) not in c["twins"] for n in library)
    return home | {"catalog": f"catalog.js?{home['version']}", "photos": photos, "videos": videos, "originals": ["originals"]}


# -------- the server --------

def httpd_conf(web: str, site: str, photos: str, address: str = ADDRESS, port: int = PORT,
               may_look: list[str] | None = None, names: list[str] | None = None) -> str:
    may_look, names = may_look or MAY_LOOK, names or NAMES
    hosts = "|".join(n.replace(".", r"\.") for n in [address, *names])
    load = "\n".join(f"LoadModule {m}_module /usr/libexec/apache2/mod_{m}.so" for m in MODULES.split())
    return f"""# Written by ship/web_view.py. Read only, one address, everything refused unless a rule below names it.
{load}
ServerRoot "{web}"
ServerName {address}:{port}
Listen {address}:{port}
PidFile "{web}/logs/httpd.pid"
DefaultRuntimeDir "{web}/logs"
ErrorLog "|/usr/sbin/rotatelogs -n 2 '{web}/logs/error.log' 2M"
LogLevel warn
# who, when, how much; never which picture. The Mac's own check and an idle open page do not count as somebody looking.
LogFormat "%t %a %>s %B" plain
SetEnvIf Remote_Addr "^{address.replace(".", "[.]")}$" idle
SetEnvIf Request_URI "^/app/data/home[.]js" idle
CustomLog "|/usr/sbin/rotatelogs -n 2 '{web}/logs/access.log' 2M" plain env=!idle
# one process, so there is one memory of the allow list; it re-reads a list whose time differs by a whole second
ServerLimit 1
StartServers 1
ThreadsPerChild 64
MaxRequestWorkers 64
MinSpareThreads 1
MaxSpareThreads 64
KeepAlive On
KeepAliveTimeout 5
Timeout 60
RequestReadTimeout header=10-20,MinRate=500 body=10,MinRate=500
LimitRequestBody 1
ServerTokens Prod
ServerSignature Off
TraceEnable Off
FileETag MTime Size
DocumentRoot "{web}/site"
<Directory />
  AllowOverride None
  Options None
  Require all denied
</Directory>
<DirectoryMatch "^({"|".join(p.replace(".", "[.]") for p in (web + "/site", site + "/app", photos))})(/|$)">
  AllowMethods GET HEAD
  {"Require ip " + " ".join(may_look) if may_look else "Require all denied"}
</DirectoryMatch>
AddType text/html .html
AddType text/javascript .js
AddType text/css .css
AddType image/jpeg .jpg .jpeg
AddType image/png .png
AddType image/gif .gif
AddType image/bmp .bmp
AddType image/tiff .tif .tiff
AddType image/heic .heic
AddType video/mp4 .mp4 .m4v
AddType video/quicktime .mov
AddDefaultCharset utf-8
AddOutputFilterByType DEFLATE text/html text/javascript text/css
Header always set X-Content-Type-Options nosniff
Header always set X-Frame-Options DENY
Header always set Referrer-Policy no-referrer
Header always set Cross-Origin-Resource-Policy same-origin
Header set Cache-Control "no-cache"
<LocationMatch "^/app/[tpv]/">
  Header set Cache-Control "private, max-age=86400"
</LocationMatch>
ErrorDocument 403 "This page is only for the family."
ErrorDocument 404 "Not here. If this is a full-size photo, it may still be on its way."
ErrorDocument 405 "You can look, not change."
RewriteEngine On
RewriteMap allowed "txt:{web}/allow/ids.txt"
RewriteMap files "txt:{web}/allow/originals.txt"
RewriteMap spelled int:escape
# another website in a visitor's browser must not be able to borrow this address under its own name
RewriteCond %{{HTTP_HOST}} !^({hosts})(:{port})?$ [NC]
RewriteRule ^ - [F,END]
RewriteCond %{{REQUEST_METHOD}} !^(GET|HEAD)$
RewriteRule ^ - [R=405,END]
RewriteRule "^/$" "{web}/site/index.html" [END]
RewriteRule "^/app/data/(home|catalog|names)\\.js$" "{web}/site/$1.js" [END]
RewriteRule "^/app/([a-z_]+\\.(js|css))$" "{site}/app/$1" [END]
RewriteCond ${{allowed:$3|no}} =yes
RewriteRule "^/app/([tp])/([0-9a-f]{{2}})/(\\2[0-9a-f]{{14}})\\.jpg$" "{site}/app/$1/$2/$3.jpg" [END]
RewriteCond ${{allowed:$2|no}} =yes
RewriteRule "^/app/v/([0-9a-f]{{2}})/(\\1[0-9a-f]{{14}})\\.mp4$" "{site}/app/v/$1/$2.mp4" [END]
RewriteCond ${{allowed:$1|no}} =yes
RewriteRule "^/app/f/(p[0-9]+)\\.jpg$" "{site}/app/f/$1.jpg" [END]
RewriteCond ${{files:${{spelled:$1}}|no}} =yes
RewriteRule "^/originals/(.+)$" "{photos}/$1" [END]
RewriteRule ^ - [R=404,END]
"""


NAMES_FOR_THE_WEB = r"""# usage: names.pl allow/ids.txt < edits.json > names.js
# What the family said about people, for the view-only page: names, who is the same person, who is hidden, turned pictures.
# Only for people and pictures visitors may see. Their favorites are not sent. Perl, because every Mac has it.
use strict; use warnings; use JSON::PP;
my $e = decode_json(do { local $/; <STDIN> });
open(my $f, "<", $ARGV[0]) or die "no allow list";
my %ok = map { /^(\S+) yes$/ ? ($1 => 1) : () } <$f>;
my %same = %{$e->{same} || {}};
# "seen": the pictures by which the viewer finds a person again when a new faces run has changed the numbers
my %seen;
for my $id (keys %{$e->{seen} || {}}) { my @p = grep { $ok{$_} } @{$e->{seen}{$id}}; $seen{$id} = \@p if @p; }
my %reach = (%ok, map { ($_ => 1) } keys %seen);  # the name can sit on a person without a public picture, when two were joined
for my $id (grep { $reach{$_} } keys %same) { my $k = 0; while (defined $same{$id} && $k++ < 50) { $id = $same{$id}; $reach{$id} = 1; } }
sub some { my ($h, $let) = @_; return { map { ($_ => $h->{$_}) } grep { $let->{$_} } keys %{$h || {}} }; }
my $out = {
  names => some($e->{names}, \%reach), same => some(\%same, \%reach), turned => some($e->{turned}, \%ok),
  hidden => [grep { $reach{$_} } @{$e->{hidden} || []}], seen => \%seen,
  apart => [grep { my @p = split / /; @p == 2 && $ok{$p[0]} && $ok{$p[1]} } @{$e->{apart} || []}],
};
my $json = JSON::PP->new->ascii->canonical->encode($out);
# a visitor's own favorites stay in that browser
print "(() => { let own = {}; try { own = JSON.parse(localStorage.getItem(\"edits\") || \"{}\"); } catch (e) {} window.FP_EDITS = Object.assign({}, own, $json); })();\n";
"""

KEEP_UP = r"""#!/bin/bash
# Run by launchd every minute, as the admin account: starts the view-only photo server when it is down, and leaves it alone when it is up.
# After a restart of this Mac the private network comes back when somebody logs in, and the server follows within a minute.
WEB="$(cd "$(dirname "$0")" && pwd)"; CONF="$WEB/httpd.conf"; ADDRESS="@ADDRESS@"; PORT="@PORT@"
mkdir -p "$WEB/logs"
ours() { local pid; pid="$(cat "$1" 2>/dev/null)"; [ -n "$pid" ] && ps -p "$pid" -o command= 2>/dev/null | grep -qF "$2" && echo "$pid"; }
if ! /sbin/ifconfig | grep -qF "inet $ADDRESS "; then echo "no private network yet"; exit 0; fi
now="$(shasum "$CONF" | cut -c1-40)"
pid="$(ours "$WEB/logs/httpd.pid" "$CONF")"
if [ -n "$pid" ]; then
  answers="$(curl -s -o /dev/null -m 8 -w '%{http_code}' "http://$ADDRESS:$PORT/")"
  if [ "$answers" != 200 ] || [ "$now" != "$(cat "$WEB/logs/conf.sum" 2>/dev/null)" ]; then
    kill "$pid"
    for _ in 1 2 3 4 5 6 7 8 9 10; do kill -0 "$pid" 2>/dev/null || break; sleep 1; done
    pid=""
  fi
fi
if [ -z "$pid" ]; then
  rm -f "$WEB/logs/httpd.pid"  # after a restart the old number can belong to any program, and httpd would then refuse to start
  /usr/sbin/httpd -t -f "$CONF" >"$WEB/logs/start.log" 2>&1 && /usr/sbin/httpd -f "$CONF" >>"$WEB/logs/start.log" 2>&1 && echo "$now" >"$WEB/logs/conf.sum"
fi
# the newest names for the page. If the file cannot be read this minute, the last good one stays.
new="$WEB/site/names.part"
# CONTRACT.md section 9: the answers are in the home folder of whoever uses the app; the newest file counts. Read, never written.
edits="$(sudo -n sh -c 'ls -t /Users/*/Library/"Application Support/Family Photos/edits.json" 2>/dev/null | head -1' 2>/dev/null)"
if [ -n "$edits" ] && sudo -n cat "$edits" 2>/dev/null | /usr/bin/perl "$WEB/names.pl" "$WEB/allow/ids.txt" >"$new" 2>/dev/null && [ -s "$new" ] && ! cmp -s "$new" "$WEB/site/names.js"; then
  mv "$new" "$WEB/site/names.js"
fi
rm -f "$new"
# somebody looked in the last ten minutes: do not fall asleep under them. No setting is changed.
if [ -n "$(find "$WEB/logs/access.log" -mmin -10 -size +0c 2>/dev/null)" ] && [ -z "$(ours "$WEB/logs/awake.pid" "caffeinate -i -t 660")" ]; then
  /usr/bin/caffeinate -i -t 660 >/dev/null 2>&1 &
  echo $! >"$WEB/logs/awake.pid"
fi
exit 0
"""


JOB = "family.photos.web"


def launchd_job(web: str = WEB, at_boot: bool = False) -> str:
    """The job that runs keep_up.sh every minute. at_boot: the one in /Library/LaunchDaemons, which still runs as the admin account, not root."""
    who = f"<key>UserName</key><string>{settings.ADMIN}</string>" if at_boot else "<key>LimitLoadToSessionType</key><string>Background</string>"
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>{JOB}{".boot" if at_boot else ""}</string>
{who}
<key>ProgramArguments</key><array><string>/bin/bash</string><string>{web}/keep_up.sh</string></array>
<key>RunAtLoad</key><true/>
<key>StartInterval</key><integer>60</integer>
<key>AbandonProcessGroup</key><true/>
</dict></plist>
"""


# One job, started by macOS itself at every start, run as the admin account. The older per-login job goes away: two would fight over the server.
START_AT_BOOT = f"""set -e
P=/Library/LaunchDaemons/{JOB}.boot.plist
sudo -n install -o root -g wheel -m 644 "{WEB}/{JOB}.boot.plist" $P
plutil -lint -s $P
launchctl bootout user/$(id -u)/{JOB} 2>/dev/null || true
rm -f "$HOME/Library/LaunchAgents/{JOB}.plist"
sudo -n launchctl bootout system/{JOB}.boot 2>/dev/null || true
sleep 1
sudo -n launchctl bootstrap system $P
sleep 4
sudo -n launchctl print system/{JOB}.boot | grep -E "state =|username|runs|last exit"
cat "{WEB}/logs/start.log"
"""


# -------- getting it there --------

def write_call(path: Path, call: str, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{call}({json.dumps(data, separators=(',', ':'))});\n", encoding="utf-8")


# FP_VIEW_ONLY: nothing said on this page is kept, so the viewer does not ask "Who is this?" here
ONLY_LOOKING = '<script>window.FP_VIEW_ONLY = true;</script>\n<script src="app/data/names.js"></script>'


def write_view(site: Path, out: Path) -> int:
    """Everything that changes with a build, into `out`. Returns how many pictures visitors may see."""
    home = sync.read_call(site / "app/data/home.js")
    c = web_catalog(sync.read_call(site / "app/data" / home["catalog"]))
    ids, files = allow_lists(c)
    (out / "allow").mkdir(parents=True, exist_ok=True)
    (out / "allow/ids.txt").write_text(ids, encoding="ascii")
    (out / "allow/originals.txt").write_text(files, encoding="ascii")
    write_call(out / "site/catalog.js", "FP.catalog", c)
    write_call(out / "site/home.js", "FP.home", web_home(home, c))
    page = (site / "Family Photos.html").read_text(encoding="utf-8")
    (out / "site/index.html").write_text(page.replace("<script", f"{ONLY_LOOKING}\n<script", 1), encoding="utf-8")
    return len(c["name"])


def publish(site: Path, host: str, web: str) -> bool:
    """Allow lists first, so a picture that has become private is refused before anything else changes."""
    with tempfile.TemporaryDirectory() as td:
        out = Path(td)
        count = write_view(site, out)
        for part in (["./allow/ids.txt", "./allow/originals.txt"], ["./site/index.html", "./site/catalog.js"], ["./site/home.js"]):
            failed, err = sync.rsync(part, out, host, web, compare="--checksum")
            stale = [] if failed else sync.not_the_same(part, out, host, web)
            if failed or stale:
                sync.say(f"view-only page NOT updated: {err or 'old on the family Mac: ' + ', '.join(stale)}")
                return False
    sync.say(f"view-only page updated: {count} pictures")
    return True


def install(site: Path, host: str) -> int:
    photos = f"{Path(sync.FAMILY_SITE).parent}/{sync.PHOTOS}"
    with tempfile.TemporaryDirectory() as td:
        out = Path(td)
        (out / "httpd.conf").write_text(httpd_conf(WEB, sync.FAMILY_SITE, photos), encoding="ascii")
        (out / "keep_up.sh").write_text(KEEP_UP.replace("@ADDRESS@", ADDRESS).replace("@PORT@", str(PORT)), encoding="ascii")
        (out / "names.pl").write_text(NAMES_FOR_THE_WEB, encoding="ascii")
        if sync.remote(f"mkdir -p {shlex.quote(WEB)}/logs", host).returncode or not publish(site, host, WEB):
            return 1
        (out / f"{JOB}.plist").write_text(launchd_job(), encoding="ascii")
        (out / f"{JOB}.boot.plist").write_text(launchd_job(at_boot=True), encoding="ascii")
        failed, err = sync.rsync(["./httpd.conf", "./names.pl", "./keep_up.sh", f"./{JOB}.plist", f"./{JOB}.boot.plist"], out, host, WEB, compare="--checksum")
        if failed:
            sync.say(f"server not sent: {err}")
            return 1
    done = sync.remote(START_AT_BOOT, host, 60)
    print(done.stdout.strip(), done.stderr.strip())
    if done.returncode:
        return 1
    print(f"http://{ADDRESS}:{PORT}/")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--install", action="store_true")
    ap.add_argument("--publish", action="store_true")
    a = ap.parse_args()
    if a.install == a.publish:
        ap.error("say --install or --publish")
    settings.need_host()
    if a.install and (not MAY_LOOK or not settings.ADMIN):
        ap.error("config.toml: [web] may_look and [family_mac] admin come first")
    return install(sync.SITE, sync.HOST) if a.install else 0 if publish(sync.SITE, sync.HOST, WEB) else 1


if __name__ == "__main__":
    sys.exit(main())
