# Real swaps through the deployed model (read-only replay)

> **The model was trained on synthetic data and is NOT retrained here.** This page feeds real swaps from a
> public pool through the same fixed-point features, the same published weights and the same hysteresis the
> reactive contract runs, and reports what it would have charged. Nothing was sent on-chain; the numbers below
> hold the trades fixed, while real traders would react to a different fee.

Source: [USDC/WETH Uniswap V2](https://etherscan.io/address/0xB4e16d0168e52d35CaCD2c6185b44281Ec28C9Dc) on Ethereum mainnet, blocks 26516001–26530000 (swaps from block 26516028 to 26529967, 46.6 hours). 1297 swaps paired with their Sync event; skipped: 0 without a Sync, 0 with tokens in on both sides. Regenerate with `python3 scripts/replay_real.py` (raw logs are cached; `--check` re-renders from the cache and exits 1 on any difference).

## Method

- Each swap becomes the event the pool contract emits: reserves after the swap, amount in, direction, block time.
- The tier picked on a swap is confirmed after 2 matching swaps and is in force from 1 block later (the reactive round trip); the first fee is `normal`.
- *Move* = |price change| over the next 10 swaps, after the swap's own price impact. *Trader markout* = the same change signed in the trader's favour: positive means the provider lost to the trade.
- *Informed swap* = markout above 10 bps (49.3% of the 1287 swaps that have 10 later swaps). *Provider after markout* = volume-weighted fee minus volume-weighted markout, trades held fixed.
- Volume evaluated: 1,799,084.82 USDC; volume-weighted markout of all swaps: 8.01 bps.

## What each model picked, against what the price did next

### Model v1 (sha256 `0xff6194db530bc49354803d0125c820b4669b9494d4a759ec125ccc2e27bf0211`)

Tier the network picked on each swap:

| Tier | Swaps | Share | Mean move (bps) | Median move (bps) | Trader markout, volume-weighted (bps) |
|---|---:|---:|---:|---:|---:|
| calm | 1276 | 99.2% | 24.89 | 17.39 | 12.80 |
| normal | 9 | 0.7% | 36.78 | 26.30 | -31.33 |
| toxic | 2 | 0.2% | 27.21 | 54.02 | 21.05 |

Tier in force when each swap arrived (7 fee changes):

| Tier | Swaps | Share | Mean move (bps) | Median move (bps) | Trader markout, volume-weighted (bps) |
|---|---:|---:|---:|---:|---:|
| calm | 1280 | 99.5% | 25.03 | 17.47 | 8.03 |
| normal | 7 | 0.5% | 15.47 | 14.79 | 1.85 |
| toxic | 0 | 0.0% | — | — | — |

### Model v2 (sha256 `0x3e69ee310d05f8ef3ce3515c6d78e62a67346ff962a45be6620e41e52abbd3c5`)

Tier the network picked on each swap:

| Tier | Swaps | Share | Mean move (bps) | Median move (bps) | Trader markout, volume-weighted (bps) |
|---|---:|---:|---:|---:|---:|
| calm | 1279 | 99.4% | 24.98 | 17.39 | 7.58 |
| normal | 7 | 0.5% | 24.21 | 18.02 | 7.34 |
| toxic | 1 | 0.1% | 26.30 | 26.30 | 26.30 |

Tier in force when each swap arrived (5 fee changes):

| Tier | Swaps | Share | Mean move (bps) | Median move (bps) | Trader markout, volume-weighted (bps) |
|---|---:|---:|---:|---:|---:|
| calm | 1282 | 99.6% | 25.01 | 17.47 | 8.03 |
| normal | 5 | 0.4% | 16.69 | 17.23 | 1.84 |
| toxic | 0 | 0.0% | — | — | — |

## Fees: static against the network

| Fee policy | Fee charged (bps) | Provider after markout (bps) | Fee on informed swaps (bps) | Fee on other swaps (bps) |
|---|---:|---:|---:|---:|
| `static_calm_5bps` | 5.00 | -3.01 | 5.00 | 5.00 |
| `static_normal_30bps` | 30.00 | 21.99 | 30.00 | 30.00 |
| `static_toxic_100bps` | 100.00 | 91.99 | 100.00 | 100.00 |
| **neural_v1** | 5.09 | -2.92 | 5.06 | 5.14 |
| **neural_v2** | 5.09 | -2.92 | 5.06 | 5.14 |

- Model v1: informed swaps paid less than the rest (5.06 against 5.14 bps). For providers it beats `static_calm_5bps`.
- Model v2: informed swaps paid less than the rest (5.06 against 5.14 bps). For providers it beats `static_calm_5bps`.
