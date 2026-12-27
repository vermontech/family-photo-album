"""The nightly job against folders standing in for the family Mac: real rsync and shasum, a stand-in question maker, no network."""
import json
import plistlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nightly_questions as nq  # noqa: E402


@pytest.fixture
def place(tmp_path):
    for d in ("copies there", "site/app/data", "inbox", "here"):
        (tmp_path / d).mkdir(parents=True)
    (tmp_path / "copies there/edits-20270101-000000.json").write_text('{"names": {"p1": "Old"}}')
    (tmp_path / "copies there/edits-20270102-000000.json").write_text('{"names": {"p1": "Ida"}, "asked": ["p1"]}')
    return tmp_path


def maker(place: Path, body: str) -> list[str]:
    f = place / "maker.py"
    f.write_text(f"import json, pathlib\nout = pathlib.Path({str(place / 'suggest.json')!r})\nran = pathlib.Path({str(place / 'ran')!r})\nran.write_text(ran.read_text() + 'x' if ran.exists() else 'x')\n{body}\n")
    return [sys.executable, str(f)]


def night(place: Path, make: list[str], copies: str = "copies there", site: str = "site") -> tuple[int, str]:
    return nq.run(nq.Places(host="", copies=str(place / copies), site=str(place / site), here=place / "here", questions=place / "suggest.json",
                            inbox=place / "inbox", make=make, pause=0))


ONE = "out.write_text(json.dumps({'round': 4, 'suggest': [{'id': 'p2', 'name': 'Ida'}]}))"
sent = lambda place: place / "site/app/data/suggest.js"
alarms = lambda place: list((place / "inbox").iterdir())


def test_new_questions_are_sent_once_from_the_newest_backup(place):
    code, line = night(place, maker(place, ONE))
    assert code == 0 and "sent" in line and "\n" not in line and "Ida" not in line
    assert sent(place).read_text().startswith('FP.suggest({"round": 4')
    (copy,) = (place / "here").glob("edits-*.json")
    assert json.loads(copy.read_text())["names"] == {"p1": "Ida"}
    before = sent(place).stat().st_mtime_ns
    code, line = night(place, maker(place, ONE))
    assert code == 0 and "not sent" in line and sent(place).stat().st_mtime_ns == before
    assert len(list((place / "here").glob("edits-*.json"))) == 1 and alarms(place) == []


def test_a_failed_fetch_leaves_a_note_and_asks_nothing(place):
    code, line = night(place, maker(place, ONE), copies="gone")
    assert code == 1 and "ALARM" in line and not (place / "ran").exists() and not sent(place).exists()
    (note,) = alarms(place)
    assert "backup" in note.read_text() and note.suffix == ".md"


def test_a_half_written_backup_is_a_failed_fetch(place):
    (place / "copies there/edits-20270103-000000.json").write_text('{"names": {"p1"')
    assert night(place, maker(place, ONE))[0] == 1
    assert len(alarms(place)) == 1 and list((place / "here").iterdir()) == []


def test_a_broken_question_maker_rings_and_sends_nothing(place):
    code, line = night(place, maker(place, "raise SystemExit('Ida is broken')"))
    assert code == 1 and not sent(place).exists() and len(alarms(place)) == 1
    assert "Ida" not in line + alarms(place)[0].read_text()  # what it said may hold a name


def test_a_send_that_failed_is_tried_again_the_next_night(place):
    blocked = place / "blocked"
    blocked.write_text("not a folder")
    code, _ = night(place, maker(place, ONE), site="blocked")
    assert code == 1 and len(alarms(place)) == 1
    code, line = night(place, maker(place, ""))  # nothing new tonight, but the file there is still behind
    assert code == 0 and "not sent" not in line and sent(place).exists()


def test_the_job_file_is_valid_and_runs_every_night():
    job = plistlib.loads(nq.job().encode())
    assert job["Label"] == nq.JOB and job["StartCalendarInterval"] == {"Hour": 3, "Minute": 40}
    assert Path(job["ProgramArguments"][1]).exists() and "RunAtLoad" not in job
