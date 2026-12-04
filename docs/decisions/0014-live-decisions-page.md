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

- GitHub Pages: not available while the repo is private, and a new public URL is not this builder's call.
- Copying `live.json` and addresses into `web/`: a second copy that can drift; rejected.

## Undo

Delete `web/`, this ADR, `tests/test_web.py` and the README links. Nothing else reads them.
