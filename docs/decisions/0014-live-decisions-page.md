# 0014 — A static, read-only page for the recorded decisions and the live pool state

Date: 2026-12-05 · Status: accepted

## Context

The README tells a judge what happened in the recorded run; the explorers show single transactions. Neither shows the
66 decisions as one sequence next to what the pool says right now. The page must not need a server, a build step, a
key or a new domain, and it must not copy addresses or figures into a second place.

## Decision

- `web/` holds four small files: `index.html`, `style.css`, `app.js` (plain script, no dependencies) and two JSON
  files: `text.json` (every word, English and Bahasa Melayu, switched by a button and remembered in `localStorage`)
  and `reads.json` (which repo files to load and which read-only calls to make).
- The page loads `config/saraf.json`, `deployments/base-sepolia.json` and `docs/evidence/live.json` straight from the
  repo by relative path, so it is served from the repository root: `python3 -m http.server 8000`, then
  `http://localhost:8000/web/`. Fonts and logo come from `video/assets/` and `brand/` the same way. Nothing is copied.
- Live state is read with `eth_call` on Base Sepolia (config RPC, then its fallbacks): `SarafPool.tier()`,
  `feeBps()`, `lastDecision()` and `ModelRegistry.activeVersion()`, `activeHash()`. The pool and the registry are
  where callbacks land, so they show what the reactive contract last decided. Lasna is not read live: an `eth_call`
  there reaches the contract's Reactive Network copy, not the RVM state that `react()` updates. If every RPC fails
  or times out (`timeout_ms`), the page shows the last state in `live.json` and says so with the error.
- Visual: the brand's palette and type (night field, teal for the network, coral only for toxic; Instrument Sans,
  JetBrains Mono for hashes and logits only). The one memorable element is the decision strip: one bar per swap,
  height and colour both encode the tier, a ring marks a decision that moved the fee, a dashed gap marks the model
  switch. No blur filters (WebKit crashes on animated ones). The design detector flags Instrument Sans as
  overused; it stays because it is the brand face of the logo, film, cards and deck.
- `tests/test_web.py`: both languages carry the same keys; every key the page uses exists; tier and phase keys cover
  the config tiers and recorded phases; every source file resolves inside the repo; each call names a deployed
  contract and its selector equals the compiled ABI's (`out/`, built by `scripts/gerbang-ujian.sh` before the
  Python tests); no address is written into `web/`; files stay ≤ 300 lines.

## Checked

WebKit (Playwright) as iPhone 13, at 320 px and at 1280 px: 66 decision rows, 66 bars, one model-switch row, no
console errors, `scrollWidth` = `clientWidth`. With the Base Sepolia RPCs blocked the page falls back to the
recorded state and labels it.

## Alternatives

- GitHub Pages: not available while the repo is private. Revised 5 Dec: the public address is GitHub Pages served from
  the repository root, `https://aimanmalib.github.io/saraf/web/` (config `submission.pages_url`), switched on only
  after the repo is public; no new domain or server. `.nojekyll` at the root keeps Pages from running Jekyll. The
  page already loads everything relative to `web/`, so the `/saraf/` prefix needs no change; `tests/test_web.py`
  (`TestPagesReady`) fails on a root-absolute path, a `localhost` URL, a git-ignored source or a missing
  `.nojekyll`, and `scripts/buidl.py` refuses a `pages_url` that is not this repo's `web/` folder. Until Pages is
  on, the URL returns 404; the local `python3 -m http.server` route stays in the README as the fallback.
  Done 5 Dec 2026 14:31 UTC, once the repo was public: Pages source `main` at `/`; the page, `config/saraf.json` and
  `docs/evidence/live.json` all answered HTTP 200 at 14:32 UTC. A WebKit smoke on the public URL (iPhone 13, 320 px,
  1280 px) showed no console errors, no failed requests, 66 decisions plus the model switch, no sideways scroll and a
  live Base Sepolia read.
- Copying `live.json` and addresses into `web/`: a second copy that can drift; rejected.

## Undo

Delete `web/`, this ADR, `tests/test_web.py` and the README links. Nothing else reads them. To drop only the Pages
link: remove `submission.pages_url` and the `{{pages_url}}` line in `docs/hantar/buidl.template.md`, point the README
head links back to `#live-decisions-page`, and turn Pages off in the repo settings.
