# 0006 — Deploy, demo and measuring scripts (offline-tested)

Status: accepted · 2026-12-04

## Context

The contracts (ADR 0004, 0005) are tested; the live run (next step) needs a deployment that can be repeated
without double-spending test funds, a demo flow that actually moves the fee on chain, and evidence that a reader
can recompute. All of it must be testable without a network. The structure follows the author's Sekejap entry
(MIT), rewritten for Saraf.

## Decision

1. **`scripts/deploy.sh` → `scripts/lib/deployer.py`, plan as data (`plan.py`).** Every step reads the chain
   first and does nothing when the state is already there, so a second run sends no transaction;
   `deployments/<chain>.json` is rewritten atomically after each step. `--kering` prints the plan without network
   or key. Key = Foundry keystore `saraf` + password file, never `--private-key`.
2. **Order.** Chain ids are checked first (anything other than 84532 / 5318007 is refused). lREACT is bought at the
   faucet on Base Sepolia: a trial payment first (`funding.lreact_swap_trial_eth`), then only what is still
   missing, capped at `funding.lreact_swap_eth`; if the faucet pays less than needed the run stops before any
   contract. Tokens, then the reactive contract's Lasna address is **predicted from the deployer's Lasna nonce**,
   then the pool and the registry are deployed trusting that address. If the reactive contract lands elsewhere,
   both are retired and the next run redeploys them. Liquidity, the reactive contract (funded with lREACT), top-ups
   for callback debt, then **`publish(model v1)`**: the reactive contract starts with the same weights as version 0,
   so the first switch already travels event → reactive → callback and leaves `activeVersion = 1` on Base Sepolia.
   A registry that already holds v1 with a different hash is an error, not a skip.
3. **Demo schedule (`config.demo`, `swapplan.py`).** Phases of `swaps` trades of `size_ppm` of the input reserve,
   `gap_s` apart, two-sided ("alternate") or one-way ("same", flipping each cycle so the price does not drift).
   The tiny two-sided flow reads as calm to model v1, three 1 % one-way trades read as toxic. Model v2 is published
   after `demo.switch_after_cycle` cycles. Before deploying, `rehearse()` runs the whole schedule through the Python
   reference of the contract (features → integer MLP → hysteresis): with the committed models it reaches all three
   tiers and 12 fee callbacks, also after the switch (`tests/test_script_swapplan.py`).
4. **Swaps are paced, not blocked on Lasna.** Waiting for each reactive transaction would stretch every gap and
   change the features the model reads. The runner sends at the schedule's pace and polls both chains in between,
   then waits (`measure.callback_timeout_s`) for the stragglers.
5. **Matching.** Lasna events carry the origin tx hash (`originTx`), so `Decision`, `FeeChangeRequested` and
   `ModelSwitched` attach to the swap or publish that caused them. Base Sepolia callbacks do not carry it:
   `FeeTierChanged` is matched by the decision number the reactive contract put in its request, `ModelActivated` by
   model version. Event topics live in `config.topics`; `test/ConfigTopics.t.sol` recomputes each one and ties it to
   the contracts' events (Python's stdlib has no keccak). Decoding is tested on data encoded by `cast abi-encode`.
6. **Evidence.** `scripts/measure.py` writes `docs/evidence/live.json` after every swap (records + summary) and
   renders `live.md`: counts, latency by chain clock and by wall clock (p50/p95/max over full loops), every full
   loop with its three hashes, every decision with logits, tier and model. Lost callbacks show as "incomplete",
   never dropped. Exit code 1 unless `measure.loops` fee loops completed, `measure.min_distinct_tiers` tiers were
   applied and the model switch was confirmed.
7. **Model v2 (`python3 -m model.v2`, `config/model-v2.json`).** Same architecture, features and synthetic data,
   retrained with `config.model.v2` (another seed, more epochs); its held-out accuracy is stored beside the weights.
   `test_committedModelsPublishAsV1ThenV2` pushes both committed files through the real registry and reactive
   contract and checks the hashes Python wrote.

## Rollback

Deploy again (new addresses recorded in `deployments/` + an ADR). A bad model = publish a newer version; a
malformed one is rejected on chain and the running model stays (ADR 0005).
