# 0003 — Model, features and fixed-point spec

Status: accepted · 2026-12-04

## Context

The reactive contract must run the same network the Python code trains, bit for bit, inside one
`react()` call, from nothing but the `SwapObserved` event data. Reactive's `LogRecord` carries no block
timestamp, so the pool emits `block.timestamp` itself. Base Sepolia's 200 ms blocks make block counts a
poor clock, so time features use seconds.

## Decision

**Data.** A seeded simulator (`model/sim.py`) of a constant-product pool with the same integer swap maths
as `SarafPool`. A hidden Markov regime (calm / normal / toxic) sets external price volatility and jumps,
the time between swaps and the share of informed arbitrage. The regime index is the label and equals the
fee tier index. All parameters live in `config/saraf.json` `simulator`. The data is **synthetic** and every
document that reports model quality says so. Training episodes run under a static tier drawn from the
seed, so the model sees flow under every fee it can set. Train and test seeds are disjoint.

**Features.** Event = `(reserve0, reserve1, amountIn, zeroForOne, timestamp)`, reserves read after the
swap. `ONE = 2^frac_bits`. Constants from `config/saraf.json` `features`. `L = clamp * ONE`.

| # | Feature | Integer definition |
|---|---|---|
| 0 | price return | `p = (reserve1 << price_shift) / reserve0` (unsigned). `r = clamp(tdiv((p − p_prev)·ONE·return_mult, p_prev), −L, L)`; first event `r = 0` |
| 1 | volatility EMA | `ema += (|r| − ema) >> ema_shift` (arithmetic shift, floors), starts at 0 |
| 2 | trade size | `min(amountIn·size_mult·ONE / reserveIn, L)`, `reserveIn` = reserve0 if `zeroForOne` else reserve1 |
| 3 | seconds since last | `min(dt, dt_cap_s)·ONE / dt_cap_s`; first event `dt = dt_cap_s` |
| 4 | direction streak | `s = s+1 (capped at streak_cap)` if same direction as the previous swap else 1; value `±s·ONE / streak_cap`, + for `zeroForOne` |

`tdiv` truncates toward zero (Solidity `/` on signed integers); `>>` floors in both languages.

**Network.** `layers` from config (5 → 8 → 3), ReLU on hidden layers, argmax on the output with the lowest
index winning ties. Integer inference per layer: `a_j = (Σ_i W[j][i]·x_i) >> frac_bits + b_j` — one shift per
neuron, applied to the full sum. Trained in float with plain SGD on class-balanced softmax cross-entropy
(stdlib, seeded), then each parameter is `round(w·ONE)`.

**Canonical weights and hash.** `uint8 layerCount ‖ uint8 size… ‖ uint8 frac_bits ‖ int32 big-endian params`
in the order W1 (row-major, outputs × inputs), b1, W2, b2. `sha256` of these bytes (EVM precompile 0x02) is
the model id carried by `ModelPublished` and `modelActivated`; `config/model.json` stores both the bytes
(`canonical_hex`) and the hash.

**Hysteresis.** A fee callback fires only after `confirm_events` consecutive swaps pick the same new tier;
picking the current tier clears the candidate (`model/policy.py`).

**Parity.** `test/fixtures/parity.json` holds a `vectors` array of `{logits, tier, x}` records (keys in
alphabetical order so Foundry decodes it into a struct array in one call) for at least 1000 vectors —
held-out simulator rows plus zero, ±clamp and random in-range vectors — and a few raw event streams with
their expected features, tiers and callback tiers. The Solidity tests must reproduce all of it.

**Reproducibility.** `python3 -m model.build` writes `config/model.json`, `docs/evidence/model.{json,md}` and
the fixture; `--check` rebuilds and fails on any difference. It takes minutes, so the fast test gate
checks hashes and parity of the committed files instead.

## Consequences

- Fewer than a hundred parameters keep inference to a few dozen multiplications per swap.
- Changing any feature constant or the architecture means rebuilding the model and the fixture together;
  the parity test fails otherwise.
- Rollback: publish an earlier `config/model.json` as a new version; the contract only ever runs weights
  whose hash it has checked.
