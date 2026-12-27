# Setting it up, start to finish

For a person or for a coding agent. Each step ends with what you should see. Stop there if you do not see it.
Every command runs in the repo folder.

## 1. What the Mac needs

    xcode-select --install          # Apple's command line tools: Swift for the app, git
    brew install ffmpeg node        # videos; node is only for the tests
    python3 --version               # 3.12 or newer
    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt
    make test

You should see `ok` in front of every line.

Room on the disk: about a tenth of the size of your photos for the album, more if there are many old videos.

## 2. Say where the photos are

    cp config.example.toml config.toml

Open `config.toml` and fill in `photos`, `site` and `timezone`. Put `site` beside the photos on the photo drive when the
library is big. Never inside the photo folder: the thumbnail pass refuses that. Photos inside Apple's Photos app: export them first
(File, Export, Export Unmodified Originals).

Work from a copy of the only drive you have. Nothing here writes to your photos, but old drives die while being read.

    .venv/bin/python album.py scan

You should see the number of files it found.

## 3. The album by year and folder

    .venv/bin/python pipeline/get_towns.py      # optional: place names, looked up on this Mac
    .venv/bin/python album.py basic

You should see `Open this: ...` at the end. Open it. The covers are plain: nothing has been checked for private papers yet.

If it stops, read the last line, fix that, and run the same command. Finished pictures are not done again.

## 4. People, things and the private check

    .venv/bin/pip install -r requirements-faces.txt
    .venv/bin/python ml/get_models.py

The second command only prints the two licenses. The face models are for non-commercial research use only. Read them, and if
you agree:

    .venv/bin/python ml/get_models.py --i-have-read-the-licenses
    .venv/bin/python album.py faces

You should see a number of people, and `Open this: ...` again.

**Look through it yourself before anybody else does.** Walk through the years and the albums. The computer misses a letter now
and then. A folder that should not be in the album at all: move it out of `photos`, then run `album.py all`.

## 5. The app and the names

    make app
    ditto "build/Family Photos.app" "/Applications/Family Photos.app"
    ln -s "<your site folder>" "/Users/Shared/Family Photos"      # the app looks here

Open it. It asks "Who is this?" the first time. The names are kept in
`~/Library/Application Support/Family Photos/edits.json`. Back that file up: it is the only thing here that cannot be made again.

New photos later: `.venv/bin/python album.py all`. The names stay.

## 6. On another Mac (optional)

On that Mac switch on Remote Login (System Settings, General, Sharing). On this one give it a name in `~/.ssh/config`, so that
`ssh family-mac` works without a password. Fill in `[family_mac]` in `config.toml`, then:

    .venv/bin/python album.py all               # the full-size files are only sent after a whole run
    .venv/bin/python ship/sync.py --once --originals   # small pictures, then the page, then the full-size files
    bash ship/install.sh                        # the app, in Applications over there

You should see `published` with the number of pictures.

Then a copy of every answer they give, kept on both Macs (needs admin without a password prompt on that Mac, see `man sudoers`):

    .venv/bin/python ship/backup_answers.py --install

And, if you like, new "Is this ...?" questions every night, made on this Mac:

    .venv/bin/python ship/nightly_questions.py --install

Trouble leaves a small file in `work/alarms`.

## 7. The view-only page for relatives (optional)

Only on a private network, such as WireGuard. Never on the open internet: there is no login, the network is the lock.

Fill in `[web]` in `config.toml`: the family Mac's address on that network, and in `may_look` every machine that may open the page.

    .venv/bin/python ship/web_view.py --install

It prints the address. Open it from a machine on the list, and from one that is not: that one must get nothing.
