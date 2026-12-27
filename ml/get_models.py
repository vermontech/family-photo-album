"""Fetch the two models, once, at the exact versions this was built with. Nothing is sent. They are NOT part of this repo:

  buffalo_l (InsightFace)                     finds and compares faces. NON-COMMERCIAL RESEARCH USE ONLY, by its makers' terms:
                                              https://github.com/deepinsight/insightface#license
  CLIP ViT-L-14 DataComp.XL-s13B-b90K         things, words, private papers. MIT:
                                              https://huggingface.co/laion/CLIP-ViT-L-14-DataComp.XL-s13B-b90K

  python3 ml/get_models.py --i-have-read-the-licenses
"""
from __future__ import annotations

import hashlib
import sys
import urllib.request
import zipfile
from pathlib import Path

FACES = "https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip"
FACES_SHA = "80ffe37d8a5940d59a7384c201a2a38d4741f2f3c51eef46ebb28218a7b0ca2f"
FOLDER = Path.home() / ".insightface/models/buffalo_l"  # where insightface itself looks


def faces() -> None:
    if (FOLDER / "w600k_r50.onnx").exists():
        print("buffalo_l: already here")
        return
    FOLDER.mkdir(parents=True, exist_ok=True)
    part = FOLDER.with_suffix(".part")
    urllib.request.urlretrieve(FACES, part)
    if hashlib.sha256(part.read_bytes()).hexdigest() != FACES_SHA:
        part.unlink()
        sys.exit("STOP: buffalo_l is not the file this was built with. Nothing was installed.")
    with zipfile.ZipFile(part) as z:
        z.extractall(FOLDER)
    part.unlink()
    print("buffalo_l: installed")


def words() -> None:
    from embed import weights

    print(f"CLIP: {weights()}")


if __name__ == "__main__":
    if sys.argv[1:] != ["--i-have-read-the-licenses"]:
        sys.exit(__doc__)
    faces()
    words()
