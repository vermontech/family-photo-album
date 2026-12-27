"""Contact sheets so a person can LOOK at what the computer grouped. Written to work/ml/sheets/ (private).

  .venv/bin/python sheet.py people          every person's face, numbered
  .venv/bin/python sheet.py person p0001    faces spread through one person
  .venv/bin/python sheet.py subjects        12 pictures per subject: the best 6 and the weakest 6
  .venv/bin/python sheet.py word "red dress"
"""
from __future__ import annotations

import json
import sys

from PIL import Image, ImageDraw, ImageFont

import common
import make_groups
import people as ppl

OUT = common.MLWORK / "sheets"
CELL, LABEL = 220, 26


def font(size: int):
    return ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", size)


def grid(rows: list[tuple[str, list[Image.Image]]], columns: int, name: str) -> None:
    height = sum(LABEL + CELL * -(-len(cells) // columns) for _, cells in rows)
    sheet = Image.new("RGB", (columns * CELL, max(height, CELL)), (20, 24, 30))
    draw, y = ImageDraw.Draw(sheet), 0
    for title, cells in rows:
        draw.text((6, y + 3), title, fill=(255, 255, 255), font=font(18))
        y += LABEL
        for n, im in enumerate(cells):
            im.thumbnail((CELL - 4, CELL - 4))
            sheet.paste(im, ((n % columns) * CELL + 2, y + (n // columns) * CELL + 2))
        y += CELL * -(-len(cells) // columns)
    OUT.mkdir(parents=True, exist_ok=True)
    sheet.save(OUT / f"{name}.jpg", quality=85)
    print(OUT / f"{name}.jpg", sheet.size)


def thumb(sha: str) -> Image.Image:
    return common.load_rgb(common.thumb_path(common.STAGE, common.APP, sha).read_bytes())


def main() -> int:
    what = sys.argv[1]
    work = common.WORK
    if what == "people":
        found = json.loads((work / "people.json").read_text())["people"]
        for page, start in enumerate(range(0, min(len(found), 144), 48)):
            cells = []
            for p in found[start:start + 48]:
                im = common.load_rgb((common.APP / "f" / f"{p['id']}.jpg").read_bytes())
                im.thumbnail((CELL - 4, CELL - 4))
                ImageDraw.Draw(im).text((4, 2), f"{p['id']}  {len(p['shas'])}", fill=(255, 255, 0), font=font(18))
                cells.append(im)
            grid([(f"people {start + 1}..", cells)], 8, f"people{page + 1}")
    elif what == "person":
        faces, _ = make_groups.load_faces(common.MLWORK / "faces.jsonl")
        table = json.loads((common.MLWORK / "face_ids.json").read_text())["faces"]
        rows = []
        for pid in sys.argv[2:]:
            mine = sorted((f for f in faces if table.get(f.id) == pid), key=lambda f: f.id)
            cells = []
            for f in mine[::max(1, len(mine) // 24)][:24]:
                im = common.load_rgb(common.preview_path(common.APP, f.sha).read_bytes())
                cells.append(im.crop(make_groups.crop_box(f.box, *im.size)))
            rows.append((f"{pid}: {len(mine)} faces", cells))
        grid(rows, 8, "person_" + "_".join(sys.argv[2:])[:80])
    elif what == "subjects":
        albums = json.loads((work / "subjects.json").read_text())["subjects"]
        for page, start in enumerate(range(0, len(albums), 8)):
            rows = [(f"{s['name']}: {len(s['shas'])}  (left 6 best, right 6 weakest)",
                     [thumb(x) for x in (s["shas"][:6] + s["shas"][6:][-6:])]) for s in albums[start:start + 8]]
            grid(rows, 12, f"subjects{page + 1}")
    elif what == "word":
        words = json.loads((work / "words.json").read_text())["words"]
        rows = [(f"{w}: {len(words.get(w, []))}", [thumb(x) for x in (words.get(w, [])[:6] + words.get(w, [])[6:][-6:])])
                for w in sys.argv[2:]]
        grid(rows, 12, "words_" + "_".join(sys.argv[2:])[:60].replace(" ", "-"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
