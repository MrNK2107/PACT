# PACT team handbook

A local course for teammates, organised around the deck we submitted to KPIT Sparkle 2027
(`docs/slides/sparkle/out/INSP27001692_PANGnovates.pptx`):

- Part 1, Get oriented: the problem, and the distributed-systems ideas PACT is built from.
- Part 2, The deck, slide by slide: each slide, the ideas and evidence behind every claim on it,
  where it lives in the code, what to say, a self-check and the judge questions it invites.
- Part 3, Defend it: honest limits, numbers to quote, the 115-question drill (quiz mode),
  glossary, how to run it, and four deep-dive notes files written from the code.

Progress ticks are saved in your browser only.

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
| `slides/` | The six submitted slides as images |
| `media/` | The 65 s demo video and screenshots |
| `vendor/marked.min.js` | Markdown renderer (marked 4.3.0, MIT) |

Numbers follow the 30-seed results (Decision 23), as of commit 870cb0a.
