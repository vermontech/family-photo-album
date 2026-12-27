"""Videos (real ffmpeg on made-up clips) and place names (a made-up GeoNames folder)."""
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import places  # noqa: E402
import videos  # noqa: E402


def clip(path: Path, size: str, *args: str) -> Path:
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc=s={size}:d=2:r=15", "-f", "lavfi", "-i",
                    "sine=d=2", *args, "-shortest", str(path)], check=True)
    return path


CASES = {
    "old camera avi": ("640x480", "avi", ["-c:v", "mjpeg", "-c:a", "pcm_s16le"], (640, 480)),
    "4k phone clip": ("3840x2160", "mov", ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"], (3840, 2160)),
    "upright 4k clip": ("2160x3840", "mov", ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"], (2160, 3840)),
    "camcorder with wide pixels": ("1440x1080", "mpg", ["-c:v", "mpeg2video", "-r", "25", "-vf", "setsar=4/3", "-c:a", "mp2"], (1920, 1080)),
    "dvd camcorder with narrow pixels": ("720x480", "mpg", ["-c:v", "mpeg2video", "-r", "25", "-vf", "setsar=8/9", "-c:a", "mp2"], (720, 540)),
    "odd sized wmv": ("322x242", "wmv", ["-c:v", "wmv2", "-c:a", "wmav2"], (322, 242)),
}


@pytest.mark.parametrize("name", CASES)
def test_becomes_something_safari_plays(tmp_path, name):
    size, ext, args, want = CASES[name]
    src, dest = clip(tmp_path / f"a b.{ext}", size, *args), tmp_path / "app/v/aa/x.mp4"
    r = videos.convert(src, dest, tmp_path)
    assert "error" not in r and "short_by" not in r, r
    v, s = (next(x for x in videos.probe(dest)["streams"] if x["codec_type"] == t) for t in ("video", "audio"))
    assert (v["codec_name"], v["pix_fmt"], s["codec_name"]) == ("h264", "yuv420p", "aac")
    assert (v["width"], v["height"]) == want


def test_a_small_h264_clip_is_copied_not_encoded_again(tmp_path):
    src = clip(tmp_path / "a.mp4", "640x360", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac")
    assert videos.convert(src, tmp_path / "v/x.mp4", tmp_path)["how"] == "copied"


def pictures(path):
    """A fingerprint of the stored picture data: equal means nothing was lost."""
    return subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v", "-c", "copy", "-bsf:v", "h264_mp4toannexb", "-f", "md5", "-"],
                          check=True, capture_output=True, text=True).stdout


def test_a_big_h264_video_keeps_every_bit_of_its_picture(tmp_path):
    src = clip(tmp_path / "a.mov", "1920x1440", "-vf", "noise=alls=40:allf=t", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le")
    assert int(videos.probe(src)["format"]["bit_rate"]) > 6_000_000
    r = videos.convert(src, tmp_path / "v/x.mp4", tmp_path)
    assert r["how"] == "copied" and pictures(src) == pictures(tmp_path / "v/x.mp4")


def test_an_old_format_loses_nothing_the_eye_can_see(tmp_path):
    src = clip(tmp_path / "a.avi", "640x480", "-c:v", "mjpeg", "-q:v", "2", "-c:a", "pcm_s16le")
    videos.convert(src, tmp_path / "v/x.mp4", tmp_path)
    said = subprocess.run(["ffmpeg", "-i", str(tmp_path / "v/x.mp4"), "-i", str(src), "-lavfi", "[0:v]format=yuv420p[a];[1:v]scale=out_range=tv,format=yuv420p[b];[a][b]ssim",
                           "-f", "null", "-"], check=True, capture_output=True, text=True).stderr
    assert float(said.split("All:")[1].split()[0]) > 0.98


def test_shrunk_ones_are_made_again_and_full_ones_are_not():
    rows = [{"sha": "a", "how": "encoded"}, {"sha": "b", "how": "copied", "full": True}, {"sha": "c", "how": "encoded"}, {"sha": "c", "error": "x", "full": True}]
    assert videos.finished(rows) == {"b", "c"}


def test_a_damaged_video_is_a_result_not_a_crash(tmp_path):
    bad = tmp_path / "a.mov"
    bad.write_bytes(b"not a video" * 50)
    assert "error" in videos.convert(bad, tmp_path / "v/x.mp4", tmp_path)
    assert not (tmp_path / "v/x.mp4").exists()


def town(n: int, name: str, lat: float, lon: float, kind: str, country: str, state: str) -> str:
    c = [""] * 19
    c[0], c[1], c[4], c[5], c[7], c[8], c[10] = str(n), name, str(lat), str(lon), kind, country, state
    return "\t".join(c)


def test_places(tmp_path):
    (tmp_path / "admin1CodesASCII.txt").write_text("US.IL\tIllinois\tIllinois\t1\n")
    (tmp_path / "countryInfo.txt").write_text("# head\nFR\tFRA\t250\tFR\tFrance\tParis\nFJ\tFJI\t242\tFJ\tFiji\tSuva\n")
    with zipfile.ZipFile(tmp_path / "cities500.zip", "w") as z:
        z.writestr("cities500.txt", "\n".join([
            town(1, "Springfield", 39.80, -89.64, "PPLA", "US", "IL"), town(2, "Old Town", 39.81, -89.64, "PPLX", "US", "IL"),
            town(3, "Paris", 48.85, 2.35, "PPLC", "FR", "11"), town(4, "Taveuni", -16.8, 179.99, "PPL", "FJ", "")]) + "\n")
    names, towns = places.load_towns(tmp_path)
    got = places.name_points([[39.81, -89.64], [48.8, 2.3], [-16.8, -179.99], [30.0, -45.0]], names, towns)
    assert got == ["Springfield, Illinois", "Paris, France", "Taveuni, Fiji", None]
    assert places.name_points([], names, np.zeros((0, 2))) == []


@pytest.mark.parametrize("size, how", [("3840x2160", "copied"), ("640x360", "copied")])
def test_a_phone_clip_stored_sideways_plays_upright(tmp_path, size, how):
    flat = clip(tmp_path / "flat.mp4", size, "-c:v", "libx264", "-preset", "ultrafast", "-crf", "40", "-pix_fmt", "yuv420p", "-c:a", "aac")
    src, dest = tmp_path / "a.mov", tmp_path / "v/x.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-display_rotation", "90", "-i", str(flat), "-c", "copy", str(src)], check=True)
    assert videos.convert(src, dest, tmp_path)["how"] == how
    frame = tmp_path / "f.png"  # what a player shows: ffmpeg applies the stored turn just as Safari does
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(dest), "-frames:v", "1", str(frame)], check=True)
    from PIL import Image
    w, h = Image.open(frame).size
    assert h > w


def test_a_clip_named_jpg_is_a_video_and_a_cut_off_jpg_still_shows(tmp_path):
    import io
    import make_thumbs as mt
    from PIL import Image
    src = clip(tmp_path / "a.mov", "320x240", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac")
    assert mt.is_film(src.read_bytes()[:12])
    assert not mt.is_film(b"\x00\x00\x00\x18ftypheic") and not mt.is_film(b"\xff\xd8\xff\xe1") and not mt.is_film(b"")
    whole = io.BytesIO()
    Image.effect_noise((300, 200), 60).convert("RGB").save(whole, "JPEG")
    assert mt.open_any(whole.getvalue()[:-53], "jpg").size == (300, 200)
    with pytest.raises(Exception):
        mt.open_any(b"%PDF-1.6 not a picture", "jpg")
