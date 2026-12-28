# Prompts for coding agents

The project splits into three lanes that share no files, only the formats in CONTRACT.md. Three agents can work at the same
time, one per lane. Give each its page, then the task in one or two sentences.

| Prompt | Owns |
|---|---|
| [viewer.md](viewer.md) | `viewer/` |
| [pipeline-and-ship.md](pipeline-and-ship.md) | `pipeline/`, `ship/`, `album.py`, `settings.py` |
| [faces.md](faces.md) | `ml/` |
| [set-up-for-my-family.md](set-up-for-my-family.md) | no code: sets it up and brings the photos in |

What made the split work:

- One writer per folder. Need a change next door? Write down the new format in CONTRACT.md first, then ask that lane for it.
- The format is agreed before either side codes, and both sides test against the same made-up example.
- Each lane ends on evidence: the test run, and for the screen a picture somebody looked at.
- One person decides what goes onto the family's Mac, and when.
