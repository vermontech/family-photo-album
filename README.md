# Family Photos

Turn a drive full of old folders into an album your family can open: by year, by person, by holiday, by place, by what is
in the picture. It runs on your own Mac. No account, no cloud, no upload.

![The people wall, with made-up stand-ins](docs/screenshots/people.png)

*Every picture in these screenshots is a drawn stand-in, made by `make demo`.*

- **Who is this?** The Mac finds the faces and sorts them into people. Somebody who knows the family types the names, once.
- **Search like you talk:** `ida 2012`, `lake`, `christmas videos`.
- **Old scans get their own door.** A scan of a 1970s print does not turn up in the year it was scanned.
- **Private papers stay off the walls.** Tax forms, IDs and screenshots are held back, and so is anything not checked yet.
- **Save to Desktop** puts a readable copy of a photo or video where you can find it.
- **A view-only page** for relatives on your private network, without the private pictures.

| Naming people | One person |
|---|---|
| ![Naming people](docs/screenshots/who.png) | ![One person](docs/screenshots/person.png) |

## See it first, without your own photos

You need a Mac with macOS 13 or newer, Python 3.12 or newer, [ffmpeg](https://ffmpeg.org), and Apple's command line tools
(`xcode-select --install`).

```
git clone https://github.com/vermontech/family-photo-album.git
cd family-photo-album
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
make demo
open "demo/Family Photos/Family Photos.html"
```

## Your own photos

```
cp config.example.toml config.toml      # say where your photos are
.venv/bin/python album.py basic         # years, folders, videos, dates
```

Then the part that finds people and checks for private papers. It downloads two models, about 2 GB:

```
.venv/bin/pip install -r requirements-faces.txt
.venv/bin/python ml/get_models.py       # read the two licenses it names, then run it as it says
.venv/bin/python album.py faces
make app                                # build/Family Photos.app
```

Until `faces` has run nothing has been checked, so the year and album covers are plain tiles. That is on purpose.
A big library takes hours the first time. Every step can be stopped and started again.

[docs/SETUP.md](docs/SETUP.md) walks through all of it, including putting the album on somebody else's Mac. Or open
this folder in a coding agent and say "set this up for my family": [CLAUDE.md](CLAUDE.md) tells it how.

## Privacy

- Your photos are only read. Nothing in this project changes, moves or deletes one.
- Nothing about your photos is sent anywhere. The only downloads are the software, the two models and a list of towns.
  Place names are looked up in that list on your Mac.
- Everything it learns (faces, names, places) stays in one folder that git ignores.
- A picture nobody has checked counts as private.
- The check is a computer's guess. Before you show the album to other people, look through it yourself.
- Face data is personal. Ask the people in your album, and know the rules where you live.

## Licenses

The code is MIT, see [LICENSE](LICENSE). What it uses has its own terms:

| What | Terms | In this repo? |
|---|---|---|
| buffalo_l face models (InsightFace) | **non-commercial research use only**; for anything else ask InsightFace for a license | no, you download it |
| CLIP ViT-L-14 DataComp.XL-s13B-b90K (LAION) | MIT | no, you download it |
| GeoNames town list | CC BY 4.0 | no, you download it |
| insightface (code), open_clip, ONNX Runtime | MIT | no, installed by pip |
| ONNX, huggingface_hub, OpenCV | Apache 2.0 | no, installed by pip |
| PyTorch, torchvision, NumPy, SciPy | BSD style | no, installed by pip |
| Pillow | MIT-CMU | no, installed by pip |
| ffmpeg | LGPL or GPL, depending on the build | no, you install it |

The album works without the face models: skip `album.py faces`.

## Working on it

`make test` runs every test. [CONTRACT.md](CONTRACT.md) has the rules and the files the parts hand each
other, and [agents/](agents/) ready prompts for splitting the work between coding agents.
