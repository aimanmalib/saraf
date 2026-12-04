# 0008 — README figures are generated from the evidence files

Status: accepted · 2026-12-04

## Context

The README is what judges read first. It quotes the live run (swaps, loops, latency, transaction hashes), the
deployed addresses and the model results. Typed by hand, those numbers drift from `docs/evidence/` the first time
the evidence is re-rendered, and a reviewer cannot tell which file a figure came from.

## Decision

- `scripts/readme.py` rewrites marked regions of `README.md` (`<!-- saraf:NAME -->` … `<!-- /saraf:NAME -->`):
  `judges` (headline numbers, the first fee loop and the model-switch loop as three explorer links each),
  `contracts` (address, chain, verified source link from `deployments/*.json`), `measured` (summary and both
  latency tables from `live.json`, rendered with the same `stats_table` as `live.md`) and `model` (accuracy,
  baseline, parity count, back test from `model.json` and `test/fixtures/parity.json`).
- Inputs, the contract list and explorer address prefixes are in `config/saraf.json` (`readme`,
  `chains.*.explorer_address`). Tier names come from `fees.tiers`, never from code.
- Prose outside the regions stays hand-written and carries no figures from the run.
- `python3 scripts/readme.py --check` exits 1 when the README differs from what the evidence renders; a unit test
  runs the same check, so the offline gate fails on a stale README. Rendering is tested on fixtures, not on the live
  numbers.

Pattern adapted from the author's Sekejap entry (MIT), rewritten for Saraf's evidence shape.

## Rollback

Delete the markers and the script; the README keeps the last rendered text.
