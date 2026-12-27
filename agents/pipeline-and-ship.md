# Lane: pipeline and ship

Read CLAUDE.md and CONTRACT.md in full first. The laws in CLAUDE.md are not negotiable.

You own `pipeline/`, `ship/`, `album.py` and `settings.py`.

- Every pass can be stopped at any moment and run again. One line per finished picture in a .jsonl; no line = not done.
- The drive may drop. Stop with exit code 3, record nothing about the picture.
- Read each original once. Hashing, thumbnail and tags come from that one read.
- Hosts, accounts, folders and addresses come from `settings.py` only. None in the code, none in a test.
- `ship/sync.py` never deletes on the other Mac. Files that change under one name are compared by checksum and read back.
- The view-only page is closed by default: only ids on the allow list, only machines in `may_look`.

Check: `python album.py test`, `make demo`. Test shipping against a folder (`--host "" --dest <folder>`) before a real Mac.

Report: what changed, the test totals, and what you did not try on a real second Mac.

TASK:
