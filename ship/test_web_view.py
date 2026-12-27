"""The fence around the photos, asked through the real httpd on this Mac. Made-up files in a temp folder."""
import http.client
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sync  # noqa: E402
import web_view as wv  # noqa: E402

BEACH, TAXES, UNJUDGED, FORM, BINNED, TAXES_COPY, CLIP = (f"{c}{c}" + c * 14 for c in "ab01cde")
ALL = [BEACH, TAXES, UNJUDGED, FORM, BINNED, TAXES_COPY, CLIP]
TRICKY = "Gran & Pop's 50% off #1, caf\u00e9 (2012).JPG"


def catalogue() -> dict:
    n = len(ALL)
    return {"id": "".join(ALL), "tone": "".join(f"{k}" * 6 for k in range(n)), "when": [f"2012070{k}120000" for k in range(1, n + 1)],
            "flags": [0, 0, 0, 0, 0, 0, 6], "w": [4] * n, "h": [3] * n, "folder": [0, 1, 0, 1, 0, 0, 0], "camera": [1, 2, 0, 0, 0, 0, 0],
            "name": [TRICKY, "return 2011.jpg", "new.jpg", "form.jpg", "old.jpg", "scan.jpg", "clip.mov"],
            "shelf": [0, 0, 0, 0, 1, 0, 0], "copies": [1] * n, "seconds": [0] * 6 + [9], "kb": [1] * n, "gps": [0] * n,
            "score": [90, 0, 0, 80, 70, 60, 40], "folders": ["Users/Owner/Lake 2012", "Users/Owner/Taxes"], "cameras": ["", "NIKON", "SCANNER"],
            "shelves": ["library", "bin"], "turns": {TAXES: 90, BEACH: 90}, "focus": {FORM: [1, 2]}, "twins": {TAXES_COPY: TAXES},
            "albums": [{"id": "taxes", "name": "Taxes", "rows": [1, 2]}, {"id": "lake 2012", "name": "Lake 2012", "rows": [0, 2, 4]}],
            "people": [{"id": "p0001", "name": "", "rows": [0, 1], "near": ["p0002"], "likely": ["p0002"]}, {"id": "p0002", "name": "", "rows": [3]}],
            "subjects": [{"id": "papers", "name": "Papers", "rows": [1, 2], "best": [3]}, {"id": "beach", "name": "Beach", "rows": [0, 1, 5], "best": [1, 6, 0]}],
            "places": [], "words": [{"id": "invoice", "rows": [1], "best": [1]}]}


def ids_of(c: dict) -> list[str]:
    return [wv.id_at(c, n) for n in range(len(c["name"]))]


def test_private_pictures_are_gone_from_their_catalogue():
    c = wv.web_catalog(catalogue())
    assert ids_of(c) == [BEACH, CLIP]
    text = json.dumps(c)
    for word in ("Taxes", "return 2011", "form.jpg", "new.jpg", "old.jpg", "scan.jpg", "SCANNER", "invoice", "p0002", "papers", *ALL[1:6]):
        assert word not in text, word
    assert c["tone"] == "000000666666" and c["turns"] == {BEACH: 90}
    beach = c["subjects"][0]
    assert wv.steps_off(beach["rows"]) == [0, 1] and beach["best"] == [1, 0]
    assert wv.steps_off(c["albums"][0]["rows"]) == [0, 1] and c["shelves"][0] == "library" and c["cameras"][0] == ""


def test_a_copy_nobody_has_judged_does_not_hide_the_one_that_passed():
    c = catalogue()
    c["twins"] = {BEACH: UNJUDGED}
    got = wv.web_catalog(c)
    assert BEACH in ids_of(got) and UNJUDGED not in ids_of(got) and got["twins"] == {}  # else the viewer would fold it away


@pytest.mark.parametrize("bigger,other", [(BEACH, CLIP), (CLIP, BEACH)])
def test_repeats_still_fold_when_the_best_copy_is_held_back(bigger, other):
    c = catalogue()
    c["twins"] = {BEACH: UNJUDGED, CLIP: UNJUDGED}
    for i, side in ((bigger, 900), (other, 90)):
        n = ids_of(c).index(i)
        c["w"][n] = c["h"][n] = side
        c["flags"][n] = 0
    assert wv.web_catalog(c)["twins"] == {other: bigger}


@pytest.mark.parametrize("score", [1, 14])
def test_a_copy_judged_under_the_line_hides_the_other(score):
    c = catalogue()
    c["twins"], c["score"][2] = {BEACH: UNJUDGED}, score
    assert BEACH not in ids_of(wv.web_catalog(c))


def test_a_catalogue_with_no_scores_or_no_papers_list_stays_on_the_private_side():
    c = catalogue()
    c["score"] = [0] * len(ALL)
    assert ids_of(wv.web_catalog(c)) == []
    c = catalogue()
    for missing in ("twins", "focus", "turns", "people", "subjects", "albums", "places", "words"):
        del c[missing]
    assert BEACH in ids_of(wv.web_catalog(c)) and TAXES not in ids_of(wv.web_catalog(c))


def test_their_first_page_counts_their_pictures():
    c = wv.web_catalog(catalogue())
    h = wv.web_home({"version": "7", "catalog": "catalog-7.js", "photos": 99, "videos": 99, "originals": ["../x", "/Volumes/y"], "note": ""}, c)
    assert (h["photos"], h["videos"], h["originals"], h["catalog"]) == (1, 1, ["originals"], "catalog.js?7")


def test_only_two_people_and_one_address():
    conf = wv.httpd_conf("/w", "/s", "/p", "192.0.2.10", 8480, ["192.0.2.10", "192.0.2.20"])
    assert [l for l in conf.splitlines() if l.startswith("Listen")] == ["Listen 192.0.2.10:8480"]
    assert "Require ip 192.0.2.10 192.0.2.20" in conf
    nobody = wv.httpd_conf("/w", "/s", "/p", may_look=[])  # nothing filled in yet: nobody gets an answer
    assert "Require ip" not in nobody and wv.MAY_LOOK == [] and nobody.count("Require all denied") == 2
    assert conf.isascii() and wv.KEEP_UP.isascii()


def test_the_start_job_is_valid_and_never_runs_as_root(tmp_path, monkeypatch):
    monkeypatch.setattr(wv.settings, "ADMIN", "keeper")
    import plistlib
    here, boot = (plistlib.loads(wv.launchd_job(at_boot=b).encode()) for b in (False, True))
    assert boot["UserName"] == "keeper" and "UserName" not in here and boot["Label"] != here["Label"]
    assert here["AbandonProcessGroup"] is boot["AbandonProcessGroup"] is True  # else launchd takes the server down with the job
    f = tmp_path / "k.sh"
    f.write_text(wv.KEEP_UP)
    assert subprocess.run(["bash", "-n", str(f)]).returncode == 0
    assert subprocess.run(["bash", "-n"], input=wv.START_AT_BOOT, text=True).returncode == 0 and wv.START_AT_BOOT.isascii()


def test_a_build_updates_the_view_only_page_too(tmp_path):
    c = catalogue()
    site, far = tmp_path / "Family Photos", tmp_path / "family mac/Family Photos"
    far.mkdir(parents=True)
    for i in ALL:
        f = site / f"app/t/{i[:2]}/{i}.jpg"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(i)
    wv.write_call(site / "app/data/catalog-7.js", "FP.catalog", c)
    wv.write_call(site / "app/data/home.js", "FP.home", {"version": "7", "catalog": "catalog-7.js", "originals": []})
    for f in ("Family Photos.html", "app/app.js"):
        (site / f).write_text("x")
    assert sync.round_trip(site, "", str(far))
    web = far.parent / "Family Photos Web"
    assert ids_of(sync.read_call(web / "site/catalog.js")) == [BEACH, CLIP]
    assert TAXES in (far / "app/data/catalog-7.js").read_text() and TAXES not in (web / "allow/ids.txt").read_text()


def test_trouble_with_the_view_only_page_never_holds_the_album_back(tmp_path, monkeypatch):
    def broken(*a):
        raise KeyError("odd catalogue")
    monkeypatch.setattr(wv, "publish", broken)
    test_site = tmp_path / "Family Photos"
    f = test_site / f"app/t/{BEACH[:2]}/{BEACH}.jpg"
    f.parent.mkdir(parents=True)
    f.write_text("x")
    wv.write_call(test_site / "app/data/catalog-1.js", "FP.catalog", {"id": BEACH})
    wv.write_call(test_site / "app/data/home.js", "FP.home", {"version": "1", "catalog": "catalog-1.js"})
    for name in ("Family Photos.html", "app/app.js"):
        (test_site / name).write_text("x")
    far = tmp_path / "far/Family Photos"
    far.mkdir(parents=True)
    assert sync.round_trip(test_site, "", str(far)) and (far / "app/data/home.js").exists()


# -------- the real server --------

class Server:
    def __init__(self, tmp: Path, may_look: list[str]):
        self.web, self.site, self.photos = tmp / "Family Photos Web", tmp / "Family Photos", tmp / "PHOTOS"
        c = catalogue()
        for n, i in enumerate(ALL):
            for f in (self.site / f"app/t/{i[:2]}/{i}.jpg", self.site / f"app/p/{i[:2]}/{i}.jpg", self.site / f"app/v/{i[:2]}/{i}.mp4",
                      self.photos / c["folders"][c["folder"][n]] / c["name"][n]):
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(f"{f.parts[-3]} {i}")
        (self.site / "app/f").mkdir()
        for p in ("p0001", "p0002"):
            (self.site / f"app/f/{p}.jpg").write_text(p)
        for f in ("app.js", "data.js", "app.css"):
            (self.site / "app" / f).write_text(f"/* {f} */")
        (self.site / "app/data").mkdir(exist_ok=True)
        (self.site / "app/data/suggest.js").write_text("FP.suggest({})")  # family names: never for visitors
        (self.site / "Family Photos.html").write_text("<title>Family Photos</title><script src=\"app/data.js\"></script>")
        wv.write_call(self.site / "app/data/catalog-7.js", "FP.catalog", c)
        wv.write_call(self.site / "app/data/home.js", "FP.home", {"version": "7", "catalog": "catalog-7.js", "originals": []})
        (self.web / "logs").mkdir(parents=True)
        wv.write_view(self.site, self.web)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.conf = self.web / "httpd.conf"
        self.conf.write_text(wv.httpd_conf(str(self.web), str(self.site), str(self.photos), "127.0.0.1", self.port, may_look, ["family-mac"]))
        self.run = subprocess.Popen(["/usr/sbin/httpd", "-f", str(self.conf), "-DFOREGROUND"], stderr=subprocess.PIPE, text=True)
        for _ in range(100):
            try:
                self.ask("/")
                return
            except OSError:
                assert self.run.poll() is None, self.run.stderr.read()
                time.sleep(0.05)
        raise AssertionError("httpd did not answer")

    def ask(self, path: str, method: str = "GET", host: str = "", body: bytes | None = None, **headers) -> tuple[int, str, dict]:
        """The path goes out exactly as written: no tidying of dots by the client."""
        k = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        k.putrequest(method, path, skip_host=True)
        for name, value in {"Host": host or f"127.0.0.1:{self.port}", **headers, **({"Content-Length": str(len(body))} if body else {})}.items():
            k.putheader(name, value)
        k.endheaders(body)
        r = k.getresponse()
        got = r.status, r.read().decode("utf-8", "replace"), dict(r.getheaders())
        k.close()
        return got

    def stop(self) -> None:
        self.run.terminate()
        self.run.wait(10)


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    s = Server(tmp_path_factory.mktemp("w"), ["127.0.0.1"])
    yield s
    s.stop()


def url(kind: str, i: str) -> str:
    return f"/app/{kind}/{i[:2]}/{i}." + ("mp4" if kind == "v" else "jpg")


def test_they_sees_the_page_and_the_family_pictures(server):
    assert "Family Photos" in server.ask("/")[1]
    for path in ("/app/app.js", "/app/data.js", "/app/app.css", "/app/data/home.js", "/app/data/home.js?123", "/app/data/catalog.js?7", "/app/f/p0001.jpg"):
        assert server.ask(path)[0] == 200, path
    for kind in "tpv":
        assert server.ask(url(kind, BEACH))[:2] == (200, f"{kind} {BEACH}")
    assert server.ask(url("p", BEACH), "HEAD")[:2] == (200, "")
    code, part, _ = server.ask(url("v", CLIP), Range="bytes=0-0")
    assert (code, part) == (206, "v")  # a video can be wound forward


@pytest.mark.parametrize("i", [TAXES, UNJUDGED, FORM, BINNED, TAXES_COPY])
def test_a_private_picture_is_refused_by_its_address(server, i):
    c = catalogue()
    n = ALL.index(i)
    original = f"/originals/{c['folders'][c['folder'][n]]}/{c['name'][n]}".replace(" ", "%20")
    for path in (url("t", i), url("p", i), url("v", i), original):
        code, text, _ = server.ask(path)
        assert code == 404 and i not in text, path


def test_their_own_catalogue_and_files_are_not_served(server):
    for path in ("/app/data/catalog-7.js", "/Family%20Photos.html", "/app/", "/app/t/", "/app/t/aa/", "/app/data/", "/originals/", "/originals/Users/Owner/",
                 "/allow/ids.txt", "/httpd.conf", "/logs/access.log", "/app/f/p0002.jpg", f"/app/t/ab/{BEACH}.jpg", "/index.html", "/server-status", "/app/data/suggest.js"):
        assert server.ask(path)[0] in (403, 404), path


@pytest.mark.parametrize("path", [
    "/../../etc/passwd", "/app/../../httpd.conf", "/%2e%2e/%2e%2e/etc/passwd", "/app/%2e%2e/%2e%2e/etc/passwd", "/originals/../../../../../../etc/passwd",
    "/originals/%2e%2e%2f%2e%2e%2fetc%2fpasswd", "/originals//etc/passwd", "/originals/Users/Owner/Lake%202012/../Taxes/return%202011.jpg",
    f"/app/t/aa/../bb/{TAXES}.jpg", "//etc/passwd", "/app/t/aa/..%5c..%5cx.jpg", f"/app/t/aa/{BEACH}.jpg/../../bb/{TAXES}.jpg",
    f"/app/t/bb/{TAXES}.jpg%00", f"/app/t/BB/{TAXES.upper()}.jpg", "/%252e%252e/etc/passwd"])
def test_climbing_out_gets_nothing(server, path):
    code, text, _ = server.ask(path)
    assert code in (400, 403, 404) and "root:" not in text and TAXES not in text


@pytest.mark.parametrize("method", ["PUT", "POST", "DELETE", "PATCH", "OPTIONS", "TRACE", "MKCOL", "PROPFIND", "MOVE"])
def test_nothing_can_be_written(server, method):
    before = {f: f.read_bytes() for f in server.site.rglob("*") if f.is_file()}
    for path in (url("t", BEACH), "/", "/new.jpg", "/app/data/home.js"):
        assert server.ask(path, method, body=b"x" if method in ("PUT", "POST", "PATCH") else None)[0] in (400, 403, 405, 413), (method, path)
    assert {f: f.read_bytes() for f in server.site.rglob("*") if f.is_file()} == before


def test_a_full_size_file_with_a_difficult_name_opens(server):
    from urllib.parse import quote
    path = "/originals/" + "/".join(quote(p, safe="!'()*") for p in f"Users/Owner/Lake 2012/{TRICKY}".split("/"))  # as encodeURIComponent does
    assert server.ask(path)[:2] == (200, f"Owner {BEACH}")


def test_a_full_size_file_that_is_not_there_yet_says_so(server):
    f = server.photos / "Users/Owner/Lake 2012/clip.mov"
    f.rename(f.with_suffix(".later"))
    code, text, _ = server.ask("/originals/Users/Owner/Lake%202012/clip.mov")
    f.with_suffix(".later").rename(f)
    assert code == 404 and "on its way" in text


def test_another_websites_name_is_refused(server):
    assert server.ask("/", host="evil.example")[0] == 403
    assert server.ask(url("t", BEACH), host=f"evil.example:{server.port}")[0] == 403
    assert server.ask("/", host=f"family-mac:{server.port}")[0] == 200


def test_a_picture_that_becomes_private_is_refused_at_once(server):
    ids = server.web / "allow/ids.txt"
    before, at = ids.read_text(), ids.stat().st_mtime
    assert server.ask(url("t", CLIP))[0] == 200
    part = ids.with_suffix(".new")  # rsync swaps the file the same way and keeps its time
    part.write_text(before.replace(f"{CLIP} yes\n", ""))
    os.utime(part, (at + 1, at + 1))  # httpd compares whole seconds; two builds are minutes apart
    part.replace(ids)
    try:
        assert {server.ask(url(k, CLIP))[0] for k in "tp" * 5} == {404}
        assert server.ask(url("t", BEACH))[0] == 200
    finally:
        ids.write_text(before)
        os.utime(ids, (at + 2, at + 2))


def test_the_log_never_says_which_picture(server):
    server.ask(url("t", BEACH))
    time.sleep(0.3)
    log = (server.web / "logs/access.log").read_text() if (server.web / "logs/access.log").exists() else ""
    assert BEACH not in log and "originals" not in log


def test_a_machine_that_is_not_on_the_list_gets_nothing(tmp_path):
    s = Server(tmp_path, ["192.0.2.20"])
    try:
        for path in ("/", "/app/app.js", "/app/data/home.js", url("t", BEACH), "/app/data/catalog.js"):
            code, text, _ = s.ask(path)
            assert code == 403 and "family" in text.lower() and BEACH not in text
    finally:
        s.stop()


def test_it_starts_after_a_restart_even_when_the_old_number_belongs_to_another_program(tmp_path):
    s = Server(tmp_path, ["127.0.0.1"])
    s.stop()
    pid = s.web / "logs/httpd.pid"
    for _ in range(50):
        if not pid.exists():
            break
        time.sleep(0.1)
    (s.web / "logs/access.log").unlink(missing_ok=True)  # nobody has looked: no caffeinate from a test
    other = subprocess.Popen(["sleep", "30"])
    try:
        pid.write_text(f"{other.pid}\n")
        script = s.web / "keep_up.sh"
        script.write_text(wv.KEEP_UP.replace("@ADDRESS@", "127.0.0.1").replace("@PORT@", str(s.port)))
        subprocess.run(["bash", str(script)], timeout=20, check=True)
        for _ in range(50):
            if pid.exists() and pid.read_text().strip() not in ("", str(other.pid)):
                break
            time.sleep(0.1)
        now = int(pid.read_text())
        assert now != other.pid and "httpd" in subprocess.run(["ps", "-p", str(now), "-o", "command="], capture_output=True, text=True).stdout
        assert other.poll() is None  # and the other program was left alone
        os.kill(now, 15)
    finally:
        other.kill()


def his_names(tmp_path, edits: str) -> subprocess.CompletedProcess:
    (tmp_path / "names.pl").write_text(wv.NAMES_FOR_THE_WEB)
    (tmp_path / "ids.txt").write_text(f"{BEACH} yes\np0001 yes\np0002 yes\np0003 yes\n")
    return subprocess.run(["/usr/bin/perl", str(tmp_path / "names.pl"), str(tmp_path / "ids.txt")], input=edits.encode(), capture_output=True, timeout=10)


def test_their_names_reach_them_and_nothing_else_of_theirs_does(tmp_path):
    edits = {"names": {"p0001": "Zo\u00eb </script> \"Q\"", "p0050": "Behind a joined one", "p0099": "Nobody they see"}, "same": {"p0002": "p0050", "p0098": "p0099"},
             "hidden": ["p0003", "p0099"], "loved": [BEACH, TAXES], "turned": {BEACH: 90, TAXES: 90}, "apart": ["p0001 p0003", "p0001 p0099"], "new_thing": 1,
             "seen": {"p0001": [BEACH, TAXES], "p0099": [TAXES]}}
    js = his_names(tmp_path, json.dumps(edits, ensure_ascii=False)).stdout.decode("ascii")
    got = json.loads(js[js.index("own, ") + 5:js.rindex("); })();")])
    assert got == {"names": {"p0001": "Zo\u00eb </script> \"Q\"", "p0050": "Behind a joined one"}, "same": {"p0002": "p0050"},
                   "hidden": ["p0003"], "turned": {BEACH: 90}, "apart": ["p0001 p0003"], "seen": {"p0001": [BEACH]}}
    run = "const localStorage = { getItem: () => '{\"loved\":[\"x\"],\"names\":{\"p0001\":\"their own\"}}' }, window = {};" + js + "console.log(JSON.stringify(window.FP_EDITS))"
    seen = json.loads(subprocess.run(["node", "-e", run], capture_output=True, text=True, check=True).stdout)
    assert seen["loved"] == ["x"] and seen["names"]["p0001"].startswith("Zo")


def test_a_name_whose_number_changed_still_travels_with_its_pictures(tmp_path):
    edits = {"names": {"p0777": "Ida", "p0888": "Private"}, "seen": {"p0777": [BEACH], "p0888": [TAXES]}, "hidden": ["p0888"]}
    js = his_names(tmp_path, json.dumps(edits)).stdout.decode("ascii")
    assert '"p0777":"Ida"' in js and '"p0777":["' + BEACH in js and "p0888" not in js and "Private" not in js


@pytest.mark.parametrize("edits", ["", "{\"names\": {\"p0001\"", "[]"])
def test_a_half_written_file_gives_no_names(tmp_path, edits):
    r = his_names(tmp_path, edits)
    assert r.returncode != 0 and r.stdout == b""


def test_their_page_asks_for_the_names_first(server):
    page = server.ask("/")[1]
    assert server.ask("/app/data/names.js")[0] == 404  # none yet: the page still works
    (server.web / "site/names.js").write_text("1")
    assert server.ask("/app/data/names.js")[:2] == (200, "1") and server.ask("/app/data/edits.json")[0] == 404
    real = (Path(wv.__file__).parent.parent / "viewer/index.html").read_text()
    assert "<script" in real and "window.FP_EDITS ||" in (Path(wv.__file__).parent.parent / "viewer/app.js").read_text()
    assert page.index("FP_VIEW_ONLY") < page.index("app/data.js")
    assert page.count("names.js") == ("<script" in (server.site / "Family Photos.html").read_text())


def test_a_held_back_picture_is_not_named_among_the_undated_either():
    c = catalogue() | {"undated": {"old": [TAXES, BEACH], "unknown": []}}
    assert wv.web_catalog(c)["undated"] == {"old": [BEACH], "unknown": []}
