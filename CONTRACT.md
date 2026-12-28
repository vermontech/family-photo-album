# CONTRACT: the files the parts hand each other

Three lanes: A = `viewer/`, B = `pipeline/` + `ship/`, C = `ml/`. One writer per file. Change this page in the same commit as the code.

## 0. Rules
- A picture IS its content: `sha` = sha256 of the original file, 64 hex. `id` = the first 16 hex of it.
  Copies in ten folders are one picture. Every file below is keyed by sha or id, never by path.
- WORK = `[library] work` in config.toml. Private, never in git.
- SITE = `[library] site`: the folder that ships.
- Every writer: write to a temp name beside the target, then rename. A reader never sees half a file.
- Every pass: resumable, one line per finished item in a .jsonl. A dropped drive is not a verdict on a picture.
- Originals are opened for reading only. No pass writes in the photo folder or on a drive in `never_write`.
- Not judged = private (section 6), also on the view-only page. When something fails, it fails towards hidden.
- A person's answer always wins over a pass: names, "same person", "not the same", hidden, turned (section 9).
- Tests, demos and screenshots use drawn pictures with STAND-IN on them and invented names, never anything from a real library.
- Nothing leaves the machine: no telemetry, no hosted model, no lookup by GPS over the network. config.toml, library/ and demo/ stay out of git.
- Text on the screen is plain English, sentence case. No tool names, no confidence numbers.

## 1. SITE layout (what ships)
    Family Photos.html        A   the page
    app/app.js, app/data.js, app/app.css   A   build_site copies EVERY viewer/*.js and *.css, minus tests
    app/t/<id[:2]>/<id>.jpg   B   thumbnail, long side 720, turned upright
    app/p/<id[:2]>/<id>.jpg   B   preview, long side 2560 (never enlarged), upright. Videos: the poster frame
    app/v/<id[:2]>/<id>.mp4   B   videos only: H.264 + AAC, at most 1080p, faststart, so they play without the originals
    app/f/<person>.jpg        C   square face, 480 x 480, one per person (the clearest face)
    app/data/home.js          B   totals + which catalogue to load. SHIPPED LAST: it is the switch to a new build
    app/data/catalog-<version>.js   B   every picture. Keep the previous one until the next build

## 2. WORK: what the pipeline writes
    manifest.jsonl   {"path", "bytes", "mtime", "ext", "kind"}   every file under `photos` (pipeline/scan.py)
    verify.jsonl     optional: {"path", "ok", "dst": {"sha"}}, checksums a drive-copy tool already made
    hashes.jsonl     {"path", "sha"} for every file that had no checksum yet
    results.jsonl    one line per picture that opened (B writes, C reads):
    {"sha","w","h",          upright size of the ORIGINAL in pixels
     "exif": "2012:07:04 13:22:05" | null,   "camera": "PENTAX K10D" | "",   "gps": [lat, lon] | null,
     "look": 16 hex difference hash,   "tone": 6 hex average colour,
     "seconds", "codec"      videos only}
    or {"sha", "error": "..."}. No line = not done yet.
C reads PIXELS FROM app/p, never from the originals: the drive is read once, by B.
The set of pictures that belong in the library = pipeline/library.py collapse(). C looks at every one of them that has a preview;
build_site ignores shas that are not shown.

## 3. WORK/people.json (C writes, B builds in)
    {"people": [{"id": "p0001", "shas": [...], "faces": 412}, ...]}      biggest first
- `id` is STABLE. A new clustering keeps the id of the old cluster that shares most of its faces; a new cluster gets a number
  never used before. Names hang on these ids.
- Optional "name": shown unless somebody typed another. From WORK/ml/names.json, {name: [ids]}. Those piles are already merged,
  come first in the file, and lead the wall.
- Prefer splitting one person in two over mixing two people: joining is one click, unmixing is not there.
- app/f/<id>.jpg is that person's OWN face, cropped from the best one (large, frontal, sharp). No sure face = no person.
  The viewer shows a plain head when the file is missing, never the whole photo.
- Optional "likely": ids of people who are PROBABLY the same person, best first, empty when unsure. The People wall
  stands these together with "Same person" / "Not the same". A wrong one costs somebody a click, so be strict.
- Optional "near": up to 12 ids of the most alike others, best first. Shown first under "Same person" (children split across ages).
- "walk": up to 6 picture ids of that person, shown ones only, spread over the years, oldest first, never the circle picture.
  For "Who is this?".
- The answers (section 9) are read back on every faces run: an answered pile keeps the faces it had, and is never merged or
  hidden over what somebody said.
- Leave out clusters under 5 pictures.

## 4. WORK/subjects.json (C writes, B builds in)
    {"subjects": [{"id": "beach", "name": "Beach", "shas": [...]}, ...]}  shas BEST MATCH FIRST (the cover comes from the front)
A picture may be in many. Precision over recall: a wrong album cover is worse than a missed photo.
The id "papers" is for documents, screenshots and scans of text: the viewer keeps those off covers and the slideshow.
The id "houses" (name "Houses for sale") is for real-estate listing shots: empty rooms, building sites, plats. Same treatment as
papers, and a button leaves both out of any page. A house picture with a known person in it counts as family.

## 5. WORK/words.json (C, after 3 and 4): free-text search with no model on the family's Mac
    {"words": {"sunset": [sha, ...], "bicycle": [...], "red dress": [...]}}  best first, at most 400 per word
ml/vocabulary.py runs everyday words and short phrases past every picture once. What somebody types is matched against this list
plus the folder and file words. Lower case.

## 6. WORK/scores.json (C, optional): {"<sha>": 0..100}
    PRIVACY LINE at 15. Under 15 = never on a wall, a tile, a hover or the first page: papers, forms, letters, IDs,
    checks, screenshots, logos and other graphics. 15..100 = photos, people highest. No entry = not judged = treated as 0.
How good the picture is as a picture (sharp, eyes open, faces, composed). Picks covers and the front page only.

## 6b. WORK/focus.json (C): {"<sha>": [top, bottom]}
Where the faces are, so a tile never cuts a head off: top of the highest face box and bottom of the lowest, whole percent of the
UPRIGHT height (0 = top edge). Real faces only (same bar as people); a face under a quarter of the biggest one's height does not
count. No faces = no entry. Leave a sha out when turns.json turns it.

## 7. app/data/home.js (B)
    FP.home({"version": "20270102-1810", "catalog": "catalog-20270102-1810.js", "photos": N, "videos": N,
             "originals": ["../Originals", "/Volumes/PhotoDrive/Pictures"], "note": ""});
`originals`: places to look for the full-size file, tried in order; a relative one starts at SITE.
"first": "people" puts the People wall above the years. Absent = years first.

## 8. app/data/catalog-<version>.js (B): FP.catalog({...}); columns, one entry per picture, sorted by (when, name, id)
    id        one string, 16 hex per picture           tone      one string, 6 hex per picture
    when      "YYYYMMDDHHMMSS" local time              flags     1 date is a guess, 2 video, 4 app/v file exists
    w, h      upright pixels                           name      file name
    folder    index into folders[]                     camera    index into cameras[] ([0] = "")
    shelf     index into shelves[] ("library","originals","bin","small")
    copies    files with this content                  seconds   video length, else 0
    kb        original size / 1000                     gps       [lat, lon] or 0
    score     0..100, always written; 0 = not judged (section 6: under 15 never stands for a group, videos too)
    turns     {"<id>": 90|180|270} degrees clockwise, sideways in the file with no tag; somebody's own turn wins, also 0
    focus     {"<id>": [top, bottom]} from section 6b, optional; tiles are cropped around it
    twins     {"<id>": "<id of the better copy>"}, optional. The same picture saved twice with different bytes (an export, a small
              copy). In any list that holds both, only the better one shows. Nothing is dropped from the catalogue.
              Rule: the same REAL EXIF second (never a guessed date), `look` differs in at most 3 bits, w/h ratio within 3 percent,
              both photos on the library shelf. Better = more pixels, then the higher score, then the lower id; a value is never itself
              a key. Exception, both stay: same pixel size, different file names, and both names are camera numbers
              (IMG_0001 / IMG_0004): that is a burst, two shots.
              Second rule, for old scans without a real date: at least one of the two dates is a guess, the same file name (any case,
              without " - Copy" and " (1)"), `look` differs in at most 1 bit and has 8 to 56 bits set, w/h within 3 percent, `tone`
              within 6 per channel and its average under 200 (white paper all looks alike). Better = a real date, then as above.
              It runs after the first rule on what is left; then every key points at the final best copy (no chains).
    undated   {"old": [ids], "unknown": [ids]}, optional. Pictures with no date to trust (pipeline/dates.py): scans and old prints, and
              files whose only date is the file's own. `when` is unchanged and only orders them. The viewer keeps them out of years,
              months, holidays and year searches, and gives them two doors, #/undated-old and #/undated-unknown, sorted by named
              person. Photos only, not videos.
              WORK/undated.json <- dates.py --doors <- WORK/date_tags.tsv (dates.py --tags) + WORK/ml/old_prints.json (ml/old_prints.py)
Groups, each a list of {"id", "name", "rows"}: albums (id = lower-case folder name), people (name "", plus "near" and "likely" when
given), subjects, places (id + name like "Springfield, Illinois", from an OFFLINE lookup of gps), words ({"id": word, "rows"}).
`rows` = row numbers. Ascending and stored as STEPS from the previous one (rows [5, 9, 12] -> [5, 4, 3]).
subjects and words also carry "best": up to 24 plain row numbers, best first.
Any group list may be missing or empty; the viewer hides that wall.

## 9. The family's edits (A only; nobody else writes the file, ship/ must never overwrite it)
~/Library/Application Support/Family Photos/edits.json, outside SITE so a sync cannot touch it.
    {"names": {"p0001": "Ida"}, "same": {"p0044": "p0001"}, "hidden": ["p0100"], "loved": ["<id>", ...], "turned": {"<id>": 90}, "apart": ["p0001 p0044"]}
The "Who is this?" walk adds (optional, old files work without them):
    asked    [person ids] in the order they were answered, for going back      later   [ids] "not sure", asked again at the end
    check    [ids] a name the computer swapped, still to be confirmed          walked  true = the walk was closed once; it no longer opens by itself
    seen     {"<person id>": up to 24 picture ids}: how an answer finds its person again when a faces run renumbers them.
             First net: C keeps an answered person's id. Second net: this. Anyone copying names elsewhere (the view-only page) copies seen too.
window.FP_VIEW_ONLY = true before data.js: names show, no walk, no name box, no Same person, no Hide, nothing saved.
Saved by the Mac app in viewer/mac/. In plain Safari the same page works, and keeps the edits in that browser.

## 9a. What the page asks of the Mac app (viewer/mac/bridge.swift)
The app sets window.FP_APP = {desktop: true} before the page starts. A page can be newer than the app around it until the app is
opened again: without FP_APP the page sends the older {do: "copy", paths, name} and hides "Save several".
    {do: "desktop", items: [{name, paths: [originals], ready: "<app/v mp4>"}], folder?: "<name>"}  ->  FP.saved({saved, missing, name, path, trouble?})
- Swift copies (FileManager.copyItem, desktop.swift): the untouched original when this Mac can play it, else the app/v copy, else the original.
  `ready` is for videos only; a photo puts its preview last in `paths`.
- `name` has no ending (lib.deskName: date, then who, or album, or place; never a guess of the computer). Swift adds the file's own ending.
- A name in use gets " 2". Copied into a work folder first, then moved, so half a video never shows. With `folder`, one folder holds them all.
    {do: "save", edits}   {do: "reveal", paths}

## 9b. WORK/suggest.json (C writes) -> app/data/suggest.js (B carries, alone, the moment it changes)
    FP.suggest({"round": 2, "suggest": [{"id": "p0123", "name": "Ida", "like": "p0007", "score": 0.61, "pics": ["<picture of id>", "<picture of like>"]}]})
Strongest first. "Is this Ida?": the pile `id` beside `like`, a pile that carries the name. name "" = two piles without a name: "Are these the same person?".
- Only a question. A YES writes same {id: like's top pile}; a NO writes apart "p0007 p0123" (sorted, one space) and is never asked again, for
  any pile joined to either side. Both put id in `asked`. C keeps the faces of ids in `apart` like answered ones.
- The viewer drops a row when either side is hidden, id is named, the name was changed since, or a pile does not hold its `pics` picture
  (the open page may have an older catalogue). C need not be exact about any of that.
- The open walk reads the file after an answer and every 30 seconds, never redraws the slide on the screen, never reloads. Missing file = no questions.
- It holds names: never on the view-only page.

## 9c. The nightly questions (ship/nightly_questions.py, launchd on your Mac, 03:40)
Newest backup of the answers -> ml/suggest.py -> suggest.js on the family's Mac, only when it differs from the one there. One log line
a night in ~/Library/Logs/Family Photos/questions.log; trouble puts a note in WORK/alarms/.
