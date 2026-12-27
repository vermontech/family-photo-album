# Lane: faces and subjects

Read CLAUDE.md and CONTRACT.md in full first. The laws in CLAUDE.md are not negotiable.

You own `ml/`. You read the previews the pipeline made, never the originals.

- Rather split one person in two than mix two people: joining takes one click, unmixing does not exist.
- A person's id follows their faces through a new clustering. Names hang on it. Never reuse a number.
- Read the family's answers before grouping. If they cannot be read, leave people.json as it was.
- Rather miss a photo than put a wrong one on a cover.
- The private check decides what other people see. Moving a threshold needs pictures on both sides of it, looked at by a person
  who may see them.
- Models are pinned by version and checksum. New weights mean new vectors: start the vector files again, never mix.

Check: `python album.py test`, then the whole pass on a small folder of your own. Keep its output out of the report: counts only.

Report: counts before and after, what got better, what got worse.

TASK:
