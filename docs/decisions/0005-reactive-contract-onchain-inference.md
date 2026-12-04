# 0005 — Reactive contract: features, on-chain inference, hysteresis, model switching

Status: accepted · 2026-12-04

## Context

The track's rule is that the AI must be part of the running system. Saraf's network therefore runs inside
the reactive contract on Reactive Lasna, on every swap, and its output is the only thing that moves the fee.
Reactive transactions are capped at 900,000 gas (Reactive docs, «Economy → Gas Limits»), and a reverted
`react()` is still billed.

## Decision

1. **`SarafReactive`** subscribes to `SwapObserved` on `SarafPool` and `ModelPublished` on `ModelRegistry`
   (both on Base Sepolia). Anything else — other chains, emitters or topics — returns without work. The
   structure (system-contract subscription, `try` around `requestCallbackV_1_0`, owner `withdraw`) follows
   the author's earlier Sekejap entry (MIT).
2. **Features** (`src/lib/Features.sol`) implement ADR 0003's table incrementally, bit for bit with
   `model/features.py` `FeatureState.update`. The constants come from config `features` + `model.frac_bits`
   through the constructor and sit in one storage slot. Two cases Python never reaches are defined so the
   contract cannot revert: an out-of-order timestamp counts as zero seconds, and a zero previous price gives
   a zero return. Reserves of zero are ignored.
3. **Inference** (`src/lib/Mlp.sol`) reads the canonical weight bytes (ADR 0003) straight from storage — 271
   bytes, nine slots — and runs `a_j = (Σ W·x) >> fracBits + b_j`, ReLU on hidden layers, argmax with the
   lowest index winning ties. Solidity's signed `>>` floors like Python's.
4. **Every swap emits `Decision(originTx, swap, features, logits, tier, model)`**, so anyone can recompute a
   decision from the event and the published weights (`infer(x)` is also a public view).
5. **Hysteresis** is `model/policy.py`: a `setFee(0, tier, swap)` callback is requested only after
   `confirm_events` consecutive picks of one new tier; picking the current tier clears the candidate. The
   swap counter (from 1) is the pool's decision number, so a late callback cannot undo a newer one. A refused
   request keeps the streak, so the next pick of that tier retries.
6. **Model switching.** `ModelPublished(version, sha256, weights)` is accepted only if the version is newer
   than the running one, `sha256(weights)` (precompile 0x02) equals the published hash, and the network has
   5 inputs, one output per fee tier, the configured `frac_bits` and at most `model.max_params` parameters.
   Then the weights are replaced and `modelActivated(0, version, hash)` is requested. Otherwise
   `ModelRejected(version, reason)` is emitted and the current model keeps running. The constructor model is
   version 0; the deploy publishes v1 through the registry so the origin chain records it.

## Evidence

`forge test` (offline, mock system contract):

- `test_everyVectorMatchesPythonBitForBit`: all 1200 fixture vectors through the deployed contract give the
  Python logits and tier exactly.
- `test_eventStreamsMatchPython`: 4 raw event streams × 48 swaps through `react()` reproduce every feature,
  tier and hysteresis callback (payload included).
- `test_realSwapsDriveFeeCallbacksThatThePoolAccepts`: real pool logs (calm, then toxic flow) produce
  callbacks the pool accepts, ending in the top tier.
- `test_reactGasUnderConfiguredCeiling`: worst `react()` on a parity stream, storage cooled before each call,
  callbacks included = about 300,000 gas, under config `model.max_gas` (400,000) and the 900,000 cap.
- Sabotage: replacing the floor shift with truncating division in `Mlp` turns the vector test red; the same
  in the EMA turns the stream test red; firing on the first pick (no hysteresis) turns the stream test red.

## Consequences

- Changing a feature constant or the architecture means rebuilding `config/model.json` and the fixture
  together; the parity tests fail otherwise.
- Rollback: deploy a new reactive contract (new address in `deployments/`), or publish an earlier model as a
  new version.
