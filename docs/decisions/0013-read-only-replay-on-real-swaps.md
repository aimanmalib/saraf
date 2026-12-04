# 0013 — Read-only replay of real swaps through the published model

Date: 2026-12-05 · Status: accepted

## Context

The model is trained and back-tested on a seeded simulator, and every page says so. A reader cannot tell from that
alone whether the network does anything sensible on a real pool. Retraining or changing weights this late would
change the deployed model and its parity fixture, so the question is narrower: what do the published weights do,
unchanged, on real swaps?

## Decision

- `scripts/replay_real.py` reads `Sync` and `Swap` logs of one public Uniswap V2 pair on Ethereum mainnet
  (`config/saraf.json` `real_replay`: pair, fixed block range, RPC list, horizon, latency, threshold). It only calls
  `eth_getLogs` (and `eth_getBlockByNumber` when a node omits `blockTimestamp`). No transaction, no key.
- Each `Swap` is paired with the `Sync` emitted just before it in the same transaction: the reserves after the swap,
  the same fields `SwapObserved` carries. The events go through `model/features.py`, the two published weight files
  (`demo.models`) and `model/policy.py`; a confirmed tier is in force from the next block (the reactive round trip).
- Outcome per swap = price change over the next `horizon_swaps` swaps after the swap's own impact, signed in the
  trader's favour (markout). Fees are compared with trades held fixed, and split by informed flow
  (markout above `informed_markout_bps`).
- Raw logs are cached per block chunk under `state/real/` (ignored by git). A rerun makes no request and writes the
  same bytes; `--check` re-renders from the cache and exits 1 on any difference.
- The README paragraph (`<!-- saraf:real -->`), the BUIDL sentence and the verdict wording are computed from
  `real.json` (`scripts/lib/realreport.py` `facts`), so they say whatever the numbers say.
- The replay config names the chain in words only (`"chain": "Ethereum mainnet"`) and carries no chain id: `scripts/`
  and `config/` name testnet chain ids only, so no signing path can pick up a mainnet one
  (`tests/test_script_real.py` `TestTestnetOnlyConfig`).
- The two topics are checked against their signatures in `test/ConfigTopics.t.sol` (Python's stdlib has no keccak).

## Consequences

- First result (USDC/WETH, blocks 26516001–26530000): the synthetic-trained model reads almost every real swap as
  calm and charges close to the 5 bps static fee; informed swaps do not pay more. That is reported as measured, in
  the README Limits too. Training on real flow is the next step, not part of this entry.
- Trades held fixed overstate every high static fee: real traders would trade less. `real.md` says so.
- Rollback: delete `real_replay`, the `saraf:real` region and the BUIDL sentence; nothing deployed depends on it.
