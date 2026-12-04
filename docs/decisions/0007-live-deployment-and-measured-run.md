# 0007 — Live deployment and the measured run

Status: accepted · 2026-12-04

## Context

ADR 0006 described the deploy, demo and measuring scripts, tested offline. This record covers the first live
deployment, what the live run showed that the offline tests did not, and the numbers it produced. Every number
comes from `deployments/*.json`, `docs/evidence/live.json` or the explorers it links.

## Deployment (`bash scripts/deploy.sh`, then a top-up run)

| Contract | Chain | Address |
|---|---|---|
| SarafPool | Base Sepolia (84532) | `0x1c4A5c7a062B4206a022E9F7E3120f4E06a3F00E` |
| ModelRegistry | Base Sepolia | `0x631E429aE477973DA7caD4712379A36B617F3d31` |
| Saraf Test Alpha / Beta (SRA / SRB) | Base Sepolia | `0xaA66Ba95d98C4bbE7A28fF22BF3f86a7b36E0DFe` / `0x894854dD1F6fF207E4709c7a749b82FE6e16b407` |
| SarafReactive | Reactive Lasna (5318007) | `0xcCddb12D20502D7a3353BbAD61e7F2C2845B251c` |

The first run sent 13 transactions; the reactive address predicted from the Lasna nonce matched. Sources are
verified for all five: SarafReactive on Sourcify (Lasna); on Base Sepolia token1 on Blockscout, and token0, pool and
registry on Sourcify after Blockscout's queue refused them (the fallback ADR 0006 designed). Model v1 was published by the deploy itself.

## What the live run changed

1. **Callbacks can be seen before their cause.** The public Lasna RPC served a reactive transaction's logs later
   than Base Sepolia served the callback it caused: on the first demo run the collector dropped 2 of 4 callbacks
   that had landed (pool `lastDecision` proved it). `collect.py` now keeps an unmatched `FeeTierChanged` and
   attaches it when its `FeeChangeRequested` arrives. A "seen" time is an upper bound of when a transaction was on
   chain, and a cause is on chain before its effect, so `settle()` lowers the Lasna points to the callback's seen
   time and keeps the raw difference as `rpc_late_ms`. In the measured run this happened to 7 of 12 loops (one is
   the model switch, whose `ModelActivated` is matched by version and so attached before `ModelSwitched`). The
   regression test uses a fake Lasna that serves logs four blocks late; it is red on the old collector.
2. **lREACT budget.** The first demo used about 0.45 lREACT for 19 reactions and 4 callbacks.
   `funding.reactive_lreact` went from 2.5 to 3.5 and `funding.lreact_swap_eth` from 0.03 to 0.04; the idempotent
   deploy bought the difference and topped the contract up (5 transactions). The measured run then used about
   1.49 lREACT (3.5 → 2.01) for 66 reactions and 12 callbacks.

## Measured run (`python3 scripts/measure.py`, schedule `config.demo`)

- 66 swaps, 66 decisions by the on-chain network, all three tiers picked (calm, normal, toxic).
- 11 fee changes requested, 11 applied on Base Sepolia by callback (tiers normal and toxic; the pool was already on
  calm from the demo run).
- Model v2 published after cycle 4, switched on Lasna and confirmed by `modelActivated` (registry
  `activeVersion` = 2); swaps after it were decided by v2's hash.
- Full loop (origin swap → reactive tx → callback), chain clock: p50 2.0 s, max 3.0 s. Wall clock from sending the
  swap to seeing the callback: p50 5.5 s, p95 6.6 s (n = 12, 1 s polling).
- `cast receipt … status` = 1 for the three hashes of the first loop and of the model-switch loop.

## Rollback

Redeploy with `scripts/deploy.sh` after clearing `deployments/` (new addresses recorded there and in a new ADR);
a bad model = publish a newer version. Re-rendering saved evidence (`measure.py --report`) applies `settle()` again
and is idempotent.
