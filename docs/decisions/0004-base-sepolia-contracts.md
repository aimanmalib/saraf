# 0004 — Base Sepolia contracts: tiered-fee pool and model registry

Status: accepted · 2026-12-04

## Context

The reactive contract (Reactive Lasna) runs the network from ADR 0003 on every swap and needs two things on
the origin chain: a pool whose fee it can switch between a fixed set of tiers, and a place where model
weights are published and the model in force is recorded. Both receive Reactive callbacks, so both must
reject anything that is not a callback from our own reactive contract.

## Decision

1. **`SarafPool`** is a constant-product pool in the Uniswap V2 style (swap maths identical to
   `model/sim.py`). The pattern (pool, `TestToken`, `IERC20Min`, mock proxy) follows the author's earlier
   Sekejap entry (MIT). The fee is one of `fees.tiers` from `config/saraf.json`, given to the constructor
   (at most `MAX_TIERS` = 8, each below 100 %), starting at `fees.initial_tier`. The model only ever sends a
   tier index, never a fee, so a model bug cannot set an arbitrary fee.
2. **`SwapObserved(reserve0, reserve1, amountIn, zeroForOne, uint64 timestamp)`** after every swap, with
   post-swap reserves and `block.timestamp`: exactly the event fields ADR 0003's features need, because
   Reactive's log record has no block time.
3. **`setFee(address rvm, uint8 tier, uint64 decision)`** is double-guarded with the official
   `AbstractCallback`: `msg.sender` must be the callback proxy (`onlyServiceProvider`) and `rvm`, which the
   proxy overwrites with the requesting reactive contract, must be `_CALLBACK_SENDER`. Tiers outside the list
   revert. `decision` is the reactive contract's swap counter and must increase, so a delayed callback cannot
   overwrite a newer decision.
4. **`ModelRegistry.publish(bytes weights)`** (owner only) checks the canonical encoding of ADR 0003 — at
   least two layers, no empty layer, `fracBits < 32`, length exactly as the header implies, at most
   `model.max_params` parameters — and emits `ModelPublished(version, sha256, weights)`. The hash is the
   SHA-256 precompile; a test checks it equals `config/model.json` `sha256` computed in Python.
5. **`modelActivated(address rvm, uint32 version, bytes32 hash)`** is the second reactive loop's callback,
   guarded like `setFee`. It accepts only a published (version, hash) pair newer than the active one, so the
   origin chain always shows which model the reactive contract runs.
6. **The callback sender is immutable.** The reactive contract's Lasna address is predicted from the
   deployer's Lasna nonce at deploy time (P5 deploy script) and checked after deploying; a mismatch means
   redeploying these contracts (new addresses in `deployments/`).
7. Both contracts expose `coverDebt()` to pay callback debt from their own balance.

## Evidence

`forge test`: 23 tests (two suites, three fuzz tests). Sabotage checks: removing `onlyServiceProvider` from
`setFee` turns `test_setFeeRejectsCallerOtherThanProxy` red; removing it from `modelActivated` turns
`test_activationRejectsCallerOtherThanProxy` red.

## Consequences

- P4's reactive contract decodes `SwapObserved` in this field order, numbers its decisions from 1 and sends
  `setFee(address(0), tier, decision)` / `modelActivated(address(0), version, hash)`.
- Rollback = redeploy; the contracts hold only test tokens and a little ETH for callback debt. A new model is
  a new `publish`, never a redeploy.
