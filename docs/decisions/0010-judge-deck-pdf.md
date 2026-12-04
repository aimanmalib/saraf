# 0010 — An eight-slide judge deck, rendered from the evidence by the shared deck engine

Date: 2026-12-04 · Status: accepted

## Context

Judges skim. A short PDF they can open from the README head, next to the demo film, is cheap and common on winning
entries even where the rules do not ask for one. Like the README and the BUIDL text it must not quote a number the
evidence cannot reproduce, it must say plainly that the model data is synthetic, and it must look like Saraf.

## Decision

- Content lives in `docs/hantar/deck/kandungan.json`: eight slides (what it is, the problem, the two loops, the network
  inside `react()`, the measured live run, the synthetic back test, one loop to check on the explorers, limits and why
  Reactive). Sources: `README.md`, `docs/evidence/live.md`, `docs/evidence/model.md`; the engine refuses to render a
  slide number that is not in them.
- Look comes from `brand/deck.css`: the same tokens as the film and cards (`video/assets/theme.css`: night field,
  bright ink, teal accent, mist, rule) and Instrument Sans / JetBrains Mono embedded from `video/assets/`. The engine
  owns layout; we supply tokens and words only.
- The shared pipeline that rendered the film renders the deck in a headless browser with the network blocked and
  rejects overflow, console errors and oversize files. It was run with `--kering` and the result copied into
  `docs/hantar/` (repo-root `deck/` is not used): PDF `docs/hantar/saraf-deck.pdf`; `docs/hantar/deck/` holds the
  HTML, slide metadata and `JANA.json` (engine version, sha256 of the PDF and of the content file; `pdf`/`html` paths
  rewritten to the copied locations, hashes untouched).
- `tests/test_deck.py` fails when the PDF differs from `JANA.json`, when the content changed after the last render,
  when a headline figure is no longer in its source, when the model slide stops saying "synthetic", or when either
  README head stops linking the PDF. Both README heads link it (the Malay one as English-only).
- Links to the repository report 404 until the repository is made public; that is expected.

## Consequences

Any change to the evidence that moves a headline figure, or to the slide text, needs a re-render. Rollback: drop the
two head links, delete `docs/hantar/deck/`, the PDF and the test.
