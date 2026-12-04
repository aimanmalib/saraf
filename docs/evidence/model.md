# Model evidence (offline, synthetic data)

> **All data on this page is synthetic.** It comes from the seeded market simulator in `model/sim.py`
> (noise traders, informed arbitrage after external price moves, three hidden regimes). No real trades
> were used. Regenerate with `python3 -m model.build`; `python3 -m model.build --check` proves the files
> below match the code and `config/saraf.json`.

Model: `5→8→3` integer MLP, 16 fractional bits, 75 parameters, sha256 `0xff6194db530bc49354803d0125c820b4669b9494d4a759ec125ccc2e27bf0211`.
Train rows 24000 (60 episodes) · held-out test rows 8000 (20 episodes, different seeds).

## Classification on the held-out set

| Metric | Value |
|---|---|
| Accuracy (integer model, what the contract runs) | 0.8129 |
| Accuracy (float model before quantisation) | 0.8129 |
| Majority-class baseline | 0.4236 |
| Float vs integer argmax agreement | 1.0000 |
| Max absolute logit quantisation error | 0.000125 |

| Regime | Precision | Recall | Support |
|---|---|---|---|
| calm | 0.8814 | 0.8664 | 1939 |
| normal | 0.7757 | 0.8041 | 3389 |
| toxic | 0.8129 | 0.7852 | 2672 |

Confusion matrix (rows = true regime, columns = tier the model picked):

| true \ model | calm | normal | toxic |
|---|---|---|---|
| calm | 1680 | 240 | 19 |
| normal | 200 | 2725 | 464 |
| toxic | 26 | 548 | 2098 |

## Back test: static fee against the neural fee (synthetic)

Same 20 held-out episodes for every policy. A tier decision reaches the pool 1 swap(s) later and needs 2 matching swaps (hysteresis), as on-chain. *LP vs hold* = LP position minus buy-and-hold at the final external price, in bps (higher is better for liquidity providers). *Noise fee paid* = average fee charged to uninformed traders; *noise volume* = their traded value in token1 units of 1e18 (it falls when the fee prices them out).

| Policy | LP vs hold (bps) | Noise fee paid (bps) | Noise volume / episode | Fee changes / episode |
|---|---|---|---|---|
| static_calm_5bps | -26.07 | 5.0 | 37636.628 | 0.0 |
| static_normal_30bps | -17.631 | 30.0 | 38239.625 | 0.0 |
| static_toxic_100bps | 10.808 | 100.0 | 25869.187 | 0.0 |
| neural | 0.623 | 44.547 | 36244.95 | 21.65 |
| regime_labels | -6.27 | 47.581 | 37273.354 | 5.95 |

`regime_labels` follows the simulator's hidden regime (the labels the model learned) with the same latency and hysteresis; the contract cannot see it. It is a reference, not an upper bound on LP results.
