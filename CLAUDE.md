# Family Photos

Somebody wants their family's photos in this album. Set it up on this Mac and get the photos in, all of them, from wherever they
are. Do the work yourself with your tools, and keep going until the album opens with their pictures in it.
1. **Find them:** SD cards, cameras and old drives in `/Volumes`, folders of scans, Pictures, Downloads. A phone is not a drive: bring
it in with Image Capture. The Photos app: export the unmodified originals. Ask only what you cannot find out.
2. **Bring them together:** the album reads one folder. Copy each source into its own folder there, named as the family would say
it, because the folder that holds the files becomes the album's name:
`d="library/originals/Lake trip"; mkdir -p "$d" && rsync -a --ignore-existing "/Volumes/CARD/DCIM/100CANON/" "$d/"`
3. **Build it.** Install what is missing: Python 3.12+, ffmpeg, Apple's command line tools. Hours for a big library;
every step resumes. Photos that come later: copy them in, then `album.py all`.
```
python3 -m venv .venv && .venv/bin/pip install -r requirements-faces.txt
cp config.example.toml config.toml            # then set photos and timezone in it
.venv/bin/python pipeline/get_towns.py && .venv/bin/python album.py basic     # years, folders, videos, places
.venv/bin/python ml/get_models.py --i-have-read-the-licenses && .venv/bin/python album.py faces
bash viewer/mac/build_app.sh "library/Family Photos"     # the app. Open it: it asks who is who
```
The face models are for non-commercial research use, and that yes is the person's: ask while `basic` runs.
Another Mac: [docs/SETUP.md](docs/SETUP.md). Changing the code: [CONTRACT.md](CONTRACT.md), [agents/](agents/README.md).
## What would hurt the family
- Originals are only read. Never move, rename or delete one.
- `~/Library/Application Support/Family Photos/edits.json` holds the names people typed. Never overwrite it.
- A picture that has not been judged stays private. Leave that check on.
- Nothing from their library goes into git or off this Mac. A picture you open goes to your model, so let them do the looking.
