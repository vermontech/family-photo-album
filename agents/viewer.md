# Lane: viewer

Read CLAUDE.md and CONTRACT.md in full first. The laws in CLAUDE.md are not negotiable.

You own `viewer/` and nothing else. The page is plain JavaScript, opened from disk in WebKit, with no server and no build step.

- `data.js` holds every rule and has no screen in it. A new rule goes there, with a test in `test_data.mjs`.
- `app.js` draws. `mac/bridge.swift` and `mac/desktop.swift` do what a page may not: keep the answers, copy to the Desktop.
- A page can be newer than the app around it. Ask `window.FP_APP` what the app can do, and keep the older way working.
- Any list in the catalogue may be missing. Hide that wall, never break the page.
- With `window.FP_VIEW_ONLY` nothing can be answered or saved.

Check: `node --test viewer/test_data.mjs`, `python album.py test`, then `make demo` and look at the pages you changed, at 1600
and at 1100 pixels wide.

Report: what changed for the person using it, the test totals, and the pictures you looked at.

TASK:
