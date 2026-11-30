# PACT team handbook

A local website for teammates: how PACT works, the numbers to quote, the deck slide by slide,
115 judge questions (quiz mode) and four deep-dive notes files written from the code.

Run it (Python 3, no installs):

    cd handbook
    python serve.py          # opens http://localhost:8765

It must be served over http (opening index.html directly blocks the notes from loading).
Fonts come from Google Fonts when online; everything else is local.

| File | What it is |
|---|---|
| `index.html` | The site |
| `data.json` | Q&A bank and glossary (extracted from the notes) |
| `notes/*.md` | Deep dives: `docs` strategy & pitch, `core` sim3d protocol, `eval` results, `aero` AeroPACT |
| `vendor/marked.min.js` | Markdown renderer (marked 4.3.0, MIT) |

Numbers follow the 30-seed results (Decision 23), as of commit 870cb0a.
