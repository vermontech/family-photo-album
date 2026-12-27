"""Which pictures have no date to trust. Invented paths and devices only."""
from datetime import datetime

import dates
import library as lib
import pytest

NOW = datetime(2026, 12, 25)
CAMERA = {"taken": "2012:07:04 20:00:00", "digitized": "2012:07:04 20:00:00", "device": "PENTAX K10D"}


def door(tags: dict | None = None, paths: tuple[str, ...] = ("Pictures/Stuff/IMG_1.JPG",), looks: float = -0.05, trip: bool = False) -> str:
    return dates.door(tags or {}, list(paths), looks, trip, NOW)


def test_a_camera_date_always_wins_even_when_the_room_looks_old():
    assert door(CAMERA, looks=0.12) == ""
    assert door(CAMERA | {"device": ""}) == ""  # an editor dropped the camera's name and kept the date


@pytest.mark.parametrize("tags, path", [
    (CAMERA | {"device": "HP HP Scanjet x1"}, "a/1.jpg"), (CAMERA | {"device": "Pakon, Inc F135_PLUS"}, "a/1.jpg"),
    ({}, "Pictures/FastFoto_0012_a.jpg"), ({}, "Pictures/scan_x4.jpg"), ({}, "Pictures/Scans/4.jpg")])
def test_a_scan_is_an_old_photo_whatever_day_it_was_scanned(tags, path):
    assert door(tags, (path,)) == "old"


def test_words_that_only_contain_scan_are_not_scans():
    assert door(CAMERA, ("Pictures/Scandinavia/1.jpg",)) == "" and door(CAMERA, ("Pictures/Scandal night/1.jpg",)) == ""


def test_no_camera_date_and_it_looks_like_a_print_is_an_old_photo_even_in_a_dated_folder():
    assert door(looks=0.06) == "old"
    assert door(looks=0.06, paths=("Pictures/Christmas 2016/1.jpg",)) == "old"


def test_no_camera_date_and_modern():
    assert door() == "unknown"
    assert door(paths=("Pictures/Christmas 2016/1.jpg",)) == ""   # the folder says the year
    assert door(paths=("Pictures/2019-08-07/1.jpg",)) == ""
    assert door(paths=("Pictures/Stuff/20140704_120500.jpg",), looks=0.06) == ""  # a phone writes the day into the name
    assert door(trip=True) == ""                                  # its neighbours in the folder have real dates


def test_only_a_digitized_date_is_not_enough_either_way():
    assert door({"digitized": "2013:01:02 10:00:00"}) == "unknown"
    assert door({"digitized": "2013:01:02 10:00:00"}, looks=0.06) == "old"


def test_a_zeroed_or_impossible_camera_date_is_no_date():
    assert door({"taken": "0000:00:00 00:00:00", "device": "PENTAX K10D"}) == "unknown"


def test_added_to_a_finished_catalogue():
    c = {"id": "a" * 16 + "b" * 16 + "c" * 16, "flags": [0, 1, 2]}
    out = dates.add(c, {"a" * 16: "", "b" * 16: "old", "c" * 16: "unknown", "d" * 16: "old"})
    assert out["undated"] == {"old": ["b" * 16], "unknown": []}   # a video is left alone, a picture not in this build is not named
    assert "undated" not in c
