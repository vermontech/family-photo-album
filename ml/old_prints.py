"""How much each picture looks like an old print, from the picture vectors already made: WORK/ml/old_prints.json {picture id: score}.

  .venv/bin/python old_prints.py      no drive, no network. pipeline/dates.py reads it, and only for pictures without a camera date.
"""
from __future__ import annotations

import json
import os
import sys

os.environ["HF_HUB_OFFLINE"] = "1"

import common  # noqa: E402
import embed  # noqa: E402
import numpy as np  # noqa: E402
import subjects  # noqa: E402

OLD = ["a scan of an old printed photograph", "an old faded family snapshot from the 1970s", "a vintage photograph from the 1960s",
       "an old black and white photograph", "a photo of an old photo print", "a 1980s film snapshot with faded colors"]
NEW = ["a modern digital photo", "a photo taken with a smartphone", "a sharp digital camera photo of people", "a digital photo of a landscape",
       "a screenshot", "a document"]


def score(images: np.ndarray, old: np.ndarray, new: np.ndarray) -> np.ndarray:
    """Closest old wording minus closest modern wording."""
    images = images / np.linalg.norm(images, axis=1, keepdims=True)
    return (images @ old.T).max(axis=1) - (images @ new.T).max(axis=1)


def main() -> int:
    shas, images = embed.load_shards(common.MLWORK / "clip")
    model, _, tokenizer, device = embed.load_model()
    found = score(images, *(subjects.text_vectors(model, tokenizer, device, words) for words in (OLD, NEW)))
    (common.MLWORK / "old_prints.json").write_text(json.dumps({s[:16]: round(float(v), 4) for s, v in zip(shas, found)}))
    print(f"{len(shas)} pictures scored")
    return 0


if __name__ == "__main__":
    sys.exit(main())
