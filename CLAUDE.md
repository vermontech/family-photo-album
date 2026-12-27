# Family Photos: for the agent working here

A photo album for one family, on their own Macs. Python reads a folder of photos and writes a static site; a page without a
server shows it; a small Swift app opens the page and keeps the names people type.

    settings.py   the only place that reads config.toml. No config = everything inside ./library, and no other Mac
    album.py      every step in order: basic, faces, all, demo, test
    pipeline/     scan -> thumbnails -> videos -> places -> dates -> build_site
    ml/           faces, subjects, the private check, "Is this ...?" questions
    viewer/       data.js (no screen in it), app.js, app.css, mac/ (the app)
    ship/         copying to the family's Mac, the view-only page, backups of the answers, the demo
    CONTRACT.md   every file one part writes and another reads. Change it in the same commit as the code

## Commands

    make demo     a made-up library in ./demo, through the real pipeline
    make test     every test. Needs node, ffmpeg and swiftc. Never touches config.toml or your library
    make app      build/Family Photos.app

## Laws

1. **Not judged = private.** A picture without a score, or under 15, never stands on a wall, a tile, a hover or the first
   page, and never reaches the view-only page. When something fails, it fails towards hidden.
2. **A person's answer always wins.** Names, "same person", "not the same", hidden, turned: no pass overrules one, and an
   answered person keeps their faces when the clustering changes.
3. **Answers live apart from computed data.** edits.json is written by the app only, outside the site folder. No copy, build
   or sync may touch it. Everything in WORK can be made again; edits.json cannot.
4. **Originals are only read.** No pass writes in the photo folder or on a drive in `never_write`.
5. **A drive that drops is not a verdict.** Could not read = no line, try again next time. Never "no face", never "private".
6. **Half a file is never seen.** Write beside the target, then rename. `home.js` goes last: it switches the page to a new build.
7. **Stand-ins must look like stand-ins.** Tests, demos and screenshots use drawn pictures with STAND-IN on the picture, and
   invented names. Never a real photo, name, folder, place or address, also not in a comment.
8. **Nothing from a library goes into git.** config.toml, library/ and demo/ are ignored. Never `git add -f` past that. Before a
   commit read `git status` and look at every picture in it.
9. **Nothing leaves the machine.** No telemetry, no hosted model, no lookup by GPS over the network.
10. **Plain words on the screen.** Sentence case, no tool names, no confidence numbers. The reader is somebody's grandparent.

## How to work

- Start from a test that fails, then fix. One command runs them all; run it before you say done.
- For anything on the screen: `make demo`, then a picture with `ship/build_snap.sh` and `snap`, and look at it.
- `ship/` acts on another person's computer. Say what will change there and get a yes before `--install`, `install.sh` or a sync.
- Do not print names, file names or paths from a real library into a chat or a log. Counts are enough.
