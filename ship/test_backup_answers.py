import json
import plistlib
import subprocess

import pytest

import backup_answers as ba

FULL = {"names": {"p1": "Ida", "p2": "Ben"}, "same": {}, "hidden": ["p3"], "asked": ["p1", "p2", "p3"]}


def raw(**change) -> bytes:
    return json.dumps(FULL | change).encode()


def test_a_copy_is_byte_for_byte_and_an_equal_one_is_skipped(tmp_path):
    made, trouble = ba.keep(raw(), tmp_path)
    assert made.read_bytes() == raw() and trouble == "" and ba.keep(raw(), tmp_path) == (None, "")
    assert [f.name for f in tmp_path.iterdir()] == [made.name]


def test_a_copy_is_never_overwritten(tmp_path, monkeypatch):
    class Still(ba.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 25, 21, 0, 0)
    monkeypatch.setattr(ba, "datetime", Still)
    first, _ = ba.keep(raw(), tmp_path)
    second, trouble = ba.keep(raw(hidden=[]), tmp_path)
    assert first.read_bytes() == raw() and second.read_bytes() == raw(hidden=[]) and second != first and "lost" in trouble


@pytest.mark.parametrize("now,words", [
    (raw(names={"p1": "Ida"}), "1 people lost their answer"), (raw(names={}, hidden=[]), "3 people lost"), (raw()[:40], "cannot be read"), (b"", "cannot be read"),
    (raw(names={"p1": "Ida"}, same={"p2": "p1"}), "most likely a correction"), (raw(names={"p1": "Cy", "p2": "Ben"}), "got smaller")])
def test_a_shrunk_file_rings_without_saying_a_name(tmp_path, now, words):
    ba.keep(raw(), tmp_path)
    made, trouble = ba.keep(now, tmp_path)
    assert words in trouble and made.read_bytes() == now and "Ida" not in trouble and "Ben" not in trouble
    assert ba.keep(now, tmp_path) == (None, "")  # one ring, not one every 2 minutes


def test_more_answers_ring_nothing(tmp_path):
    ba.keep(raw(), tmp_path)
    assert ba.keep(raw(names=FULL["names"] | {"p4": "Cy"}), tmp_path)[1] == ""


def test_the_first_file_after_a_broken_one_is_compared_with_the_last_good_one(tmp_path):
    ba.keep(raw(), tmp_path)
    ba.keep(b"{", tmp_path)
    assert "lost their answer" in ba.keep(raw(names={}), tmp_path)[1]


def test_the_job_on_their_mac_copies_skips_and_never_writes_to_the_live_file(tmp_path):
    script, live, folder = tmp_path / "b.sh", tmp_path / "edits.json", tmp_path / "copies"
    script.write_text(ba.ON_THE_FAMILY_MAC)

    def run() -> None:
        subprocess.run(["bash", str(script), str(folder), str(live)], check=True, timeout=20)
    live.write_bytes(raw())
    live.chmod(0o444)
    run()
    run()
    only, = folder.glob("edits-*.json")
    assert only.read_bytes() == live.read_bytes() == raw() and not (folder / ".new").exists()
    live.chmod(0o644)
    live.write_bytes(raw()[:30])
    run()
    broken, = folder.glob("edits-*.broken")
    assert broken.read_bytes() == raw()[:30] and only.read_bytes() == raw()
    assert plistlib.loads(ba.job().encode())["StartInterval"] == 120
