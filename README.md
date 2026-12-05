<p align="center"><img src="brand/logo.svg" width="112" height="112" alt="Saraf"></p>

<h1 align="center">Saraf</h1>

<p align="center"><a href="LICENSE"><img src="https://img.shields.io/badge/licence-MIT-3fd6a3" alt="Licence: MIT"></a> <img src="https://img.shields.io/badge/network-testnet%20only-3a4a60" alt="Testnet only"> <img src="https://img.shields.io/badge/model-on--chain-ff7a59" alt="Model runs on-chain"></p>

<p align="center"><b>A pool fee chosen by a neural network that lives inside a reactive contract.</b> · <i>Yuran kolam yang dipilih oleh rangkaian neural di dalam kontrak reaktif.</i><br>
Built in Malaysia by <a href="https://aimanmalib.com">Aiman Malib</a> · <a href="https://sasateguh.com">Sasa Teguh</a></p>

<p align="center"><a href="https://youtu.be/YMeE5X6aZBI">▶︎ Demo video, 113 s</a> · <a href="https://github.com/aimanmalib/saraf/releases/download/v1.0.0/saraf-demo.mp4">MP4 file</a> · <a href="#judges-in-2-minutes">Judges in 2 minutes</a> · <a href="#how-it-works">How it works</a> · <a href="#measured-loop">Measured loop</a> · <a href="#model-results-synthetic-data">Model results</a> · <a href="#run-it">Run it</a> · <a href="https://aimanmalib.github.io/saraf/web/">Live decisions page</a> · <a href="#limits">Limits</a> · <a href="docs/decisions/">Decisions</a> · <a href="README.ms.md">Bahasa Melayu</a> · <a href="docs/hantar/saraf-deck.pdf">Judge deck (PDF)</a></p>

<p align="center"><a href="https://youtu.be/YMeE5X6aZBI"><img src="docs/media/cards/youtube-thumbnail.jpg" width="560" alt="Saraf demo video, 113 seconds: a recorded run on Base Sepolia and Reactive Lasna"></a></p>

<p align="center"><img src="docs/media/loop.svg" width="840" alt="The two Saraf loops: swaps on Base Sepolia reach the reactive contract on Lasna, which runs the network and sets the pool fee by callback; publishing new weights swaps the model and is confirmed by a second callback"></p>

Liquidity providers in a constant-product pool are paid a fixed fee on every trade. That fee is the same whether
the trade comes from someone who simply wants the other token, or from an arbitrageur who already knows the price
has moved elsewhere and is picking off the stale quote. The second kind of flow is called toxic: the provider loses
more to it than the fee earns back. A static fee is too high for calm, harmless flow and too low for toxic bursts.

Saraf lets a small neural network decide the fee, and runs that network inside a reactive contract. Every swap on
a test pool on Base Sepolia emits an event; a reactive contract on Reactive Lasna turns it into market features,
runs an integer multilayer perceptron inside `react()`, and picks one of three fee tiers: calm, normal or toxic.
When the tier changes, a callback sets the pool fee on Base Sepolia. New model weights are published as an
on-chain event and switched in the same way. "Saraf" is Malay for "nerve".

Saraf is an entry to the Reactive Omni Buildathon, track «Reactive Meets AI». The track asks that the AI be part of
the running system, not just the tool that wrote the code. Here the model is the system: no server, no inference
API, no keeper key. Every decision is emitted as an event with its features, logits, tier and the hash of the model
that made it, so anyone can audit why the fee moved.

## Judges in 2 minutes

<!-- saraf:judges -->
No wallet, no install, nothing to fund. 66 of 66 swaps decided by the network on-chain; 11 of 11 fee changes and 1 of 1 model switch closed by callback. Median full loop 2.0 s by Base Sepolia block timestamps, 5.5 s as a user waits it (swap sent → callback seen).

1. **One fee loop on the explorers** (30 s): a swap, the network's decision, and the pool fee set to toxic (100 bps): [swap on Base Sepolia](https://base-sepolia.blockscout.com/tx/0x65deb14799b2d2dadfff2f08d3b05ec38110ed61e993ec94d421a3c2b23860db) → [decision on Lasna](https://lasna.reactscan.net/tx/0x22689b1f7d38b31a4c749607bd8d0804bffe273831348243c92f8d21ce187cf1) → [fee set on Base Sepolia](https://base-sepolia.blockscout.com/tx/0x2cf50d8de8dfa18df56ed7bc45cc75edc4a67242e66457f5425c99c97cfe2470).
2. **One model switch** (30 s): weights v2 published → checked and swapped in the reactive contract → confirmed: [publish on Base Sepolia](https://base-sepolia.blockscout.com/tx/0xc34345831eb1861f6d0fae60974c7c00324fa56447f48188d85dee56ed9d9c2a) → [switch on Lasna](https://lasna.reactscan.net/tx/0x4fc62ff78347ee5bbfb19e14a1b9afef28b4bce162af6a4dca0df23af395722d) → [confirmation on Base Sepolia](https://base-sepolia.blockscout.com/tx/0x98f20e27d8bf6a6ac31028c12caad6a0297a44b0b5806e676ea7c17d004a451d).
3. **Every loop and every decision, raw** (30 s): [`docs/evidence/live.md`](docs/evidence/live.md) lists the three hashes and both clocks of each loop, and the logits, tier and model behind every swap.
4. **The code that closes the loop** (30 s): `react` in [SarafReactive.sol](src/SarafReactive.sol), the network in [Mlp.sol](src/lib/Mlp.sol), `setFee` in [SarafPool.sol](src/SarafPool.sol).
<!-- /saraf:judges -->

With more time, `bash scripts/gerbang-ujian.sh` runs every test offline, without keys or network ([Run it](#run-it)).

## How it works

<p align="center"><img src="docs/media/network.svg" width="840" alt="The network: five market features, eight hidden ReLU units, three outputs, one per fee tier"></p>

1. **Fee loop.** `SarafPool` (x·y=k, V2 style) emits `SwapObserved` with reserves, amount, direction and
   `block.timestamp`. The timestamp is in the event because reactive log records do not carry the block time, and
   Base Sepolia's 200 ms blocks make block counts a poor clock. `SarafReactive` updates five running features
   (price return, a volatility average, relative trade size, time since the last swap, direction streak), runs the
   network and emits `Decision`. A tier change confirmed on consecutive swaps (hysteresis from the config) becomes
   a callback to `SarafPool.setFee`, which accepts only the callback proxy on behalf of this reactive contract, and
   only fees from the configured list.
2. **Model loop.** New weights are published on Base Sepolia with `ModelRegistry.publish`, which emits
   `ModelPublished(version, hash, weights)`. The reactive contract checks that the weights match the hash, switches
   to the new model and confirms it with a `modelActivated` callback, so the registry records which model is live.
   Updating the model is an on-chain event, not a redeploy.
3. **Bit-exact parity.** The network is trained offline in plain Python on a seeded market simulator, then
   quantised to integer fixed point ([ADR 0003](docs/decisions/0003-model-fixed-point-spec.md)). The Python
   reference and the Solidity inference must produce the same logits, bit for bit, on every vector of
   [`test/fixtures/parity.json`](test/fixtures/parity.json); the Foundry suite checks each one, plus whole swap
   streams that exercise the running features. A test also holds the worst `react()` under the gas ceiling in
   `config/saraf.json` ([ADR 0005](docs/decisions/0005-reactive-contract-onchain-inference.md)).

### More than an anomaly switch

A network that answers "anomaly or not" and fires one action is the simplest way to put a model in the loop.
Saraf asks more of it, and shows the evidence for each part:

- **A graded action with a measured payoff.** The output is a fee tier, and the back test below compares the
  neural fee with every static fee on the same held-out episodes.
- **Model governance on-chain.** Weights are an event on the origin chain; the reactive contract verifies and
  switches them, and a second callback writes the active model hash back. The live run includes one such switch.
- **Auditable decisions.** Each `Decision` event carries the inputs, logits, tier and model hash.
- **Measured latency.** Each loop's three transactions are timed by chain clock and wall clock.

### Why this needs Reactive

The decision has to be made after every swap, by code nobody can switch off, starve of gas or front-run from a
private server. Reactive Network delivers the pool's own events to the model and the model's decisions back to
the pool, with both sides on-chain. Without it, the same design needs a bot that watches the pool, runs the model
and holds a key that can change the fee.

## Deployed contracts

<!-- saraf:contracts -->
| Contract | Chain | Address | Verified source | Role |
|---|---|---|---|---|
| [SarafPool](src/SarafPool.sol) | Base Sepolia | [`0x1c4A5c7a062B4206a022E9F7E3120f4E06a3F00E`](https://base-sepolia.blockscout.com/address/0x1c4A5c7a062B4206a022E9F7E3120f4E06a3F00E) | [verified](https://repo.sourcify.dev/84532/0x1c4A5c7a062B4206a022E9F7E3120f4E06a3F00E) | x·y=k test pool; emits `SwapObserved`, fee set only by callback |
| [ModelRegistry](src/ModelRegistry.sol) | Base Sepolia | [`0x631E429aE477973DA7caD4712379A36B617F3d31`](https://base-sepolia.blockscout.com/address/0x631E429aE477973DA7caD4712379A36B617F3d31) | [verified](https://repo.sourcify.dev/84532/0x631E429aE477973DA7caD4712379A36B617F3d31) | publishes weights as `ModelPublished`; records the live model by callback |
| [SarafReactive](src/SarafReactive.sol) | Reactive Lasna | [`0xcCddb12D20502D7a3353BbAD61e7F2C2845B251c`](https://lasna.reactscan.net/address/0xcCddb12D20502D7a3353BbAD61e7F2C2845B251c) | [verified](https://repo.sourcify.dev/5318007/0xcCddb12D20502D7a3353BbAD61e7F2C2845B251c) | features + integer MLP inside `react()`; sends the fee and model callbacks |
| [Saraf Test Alpha (SRA)](src/TestToken.sol) | Base Sepolia | [`0xaA66Ba95d98C4bbE7A28fF22BF3f86a7b36E0DFe`](https://base-sepolia.blockscout.com/address/0xaA66Ba95d98C4bbE7A28fF22BF3f86a7b36E0DFe) | [verified](https://repo.sourcify.dev/84532/0xaA66Ba95d98C4bbE7A28fF22BF3f86a7b36E0DFe) | test token |
| [Saraf Test Beta (SRB)](src/TestToken.sol) | Base Sepolia | [`0x894854dD1F6fF207E4709c7a749b82FE6e16b407`](https://base-sepolia.blockscout.com/address/0x894854dD1F6fF207E4709c7a749b82FE6e16b407) | [verified](https://base-sepolia.blockscout.com/address/0x894854dD1F6fF207E4709c7a749b82FE6e16b407?tab=contract) | test token |
<!-- /saraf:contracts -->

Addresses, deploy transactions and constructor arguments are in [`deployments/`](deployments/); the deployment and
the run are described in [ADR 0007](docs/decisions/0007-live-deployment-and-measured-run.md).

## Measured loop

The run follows the demo schedule in `config/saraf.json` (calm and toxic phases on test tokens, then model v2
published mid-run) and records every swap, decision and callback. Every figure below is rendered from
[`docs/evidence/live.json`](docs/evidence/live.json); the per-loop table with all hashes is
[`docs/evidence/live.md`](docs/evidence/live.md).

<!-- saraf:measured -->
- Swaps sent **66**, decided on Lasna by the on-chain network **66**; tiers picked: **calm, normal, toxic**.
- Fee changes requested **11**, applied on Base Sepolia by callback **11**; tiers applied: **normal, toxic**.
- Model switches published **1**, confirmed back on Base Sepolia **1**; versions that decided swaps: **v1, v2**.

By chain clock (block timestamps, whole seconds):

| Leg | n | min | p50 | p95 | max |
|---|---:|---:|---:|---:|---:|
| Base Sepolia origin tx → Lasna reactive tx | 12 | -1.0 s | 0 ms | 1.0 s | 1.0 s |
| Lasna reactive tx → Base Sepolia callback | 12 | 1.0 s | 2.0 s | 2.0 s | 2.0 s |
| Full loop: origin tx → callback | 12 | 1.0 s | 2.0 s | 3.0 s | 3.0 s |

Cross-chain rows compare two clocks: a Lasna block was stamped up to 1.0 s *before* the Base Sepolia block it reacted to, so those rows carry that much clock offset. The full-loop row starts and ends on Base Sepolia, one clock.

By wall clock (what a user waits; polling every 1 s):

| Leg | n | min | p50 | p95 | max |
|---|---:|---:|---:|---:|---:|
| Origin tx sent → receipt | 12 | 2.1 s | 2.4 s | 2.9 s | 2.9 s |
| Base Sepolia origin tx → Lasna reactive tx | 12 | 1.5 s | 2.5 s | 3.1 s | 3.1 s |
| Lasna reactive tx → Base Sepolia callback | 12 | 0 ms | 0 ms | 1.5 s | 1.5 s |
| Full loop: origin tx sent → callback seen | 12 | 4.2 s | 5.5 s | 6.6 s | 6.6 s |
<!-- /saraf:measured -->

The pool started the measured run on the calm fee (left there by an earlier demo run), so the changes it applied
are to the other tiers. Some callbacks were served by the Base Sepolia RPC before the public Lasna RPC served the reactive transaction
that caused them; `live.md` explains how those loops are timed and keeps the raw difference.

## Model results (synthetic data)

> **All model data is synthetic.** The network is trained and tested on a seeded simulator in
> [`model/`](model/) (noise traders, informed arbitrage after outside price moves, three hidden regimes). No real
> trades were used. Full results, per-tier precision and recall, and the confusion matrix:
> [`docs/evidence/model.md`](docs/evidence/model.md).

<!-- saraf:model -->
`5→8→3` integer MLP, 16 fractional bits, trained on **synthetic** data (24000 rows from 60 simulated episodes; tested on 8000 held-out rows from 20 episodes with different seeds).

| Held-out test set | Value |
|---|---|
| Accuracy of the integer model the contract runs | 0.8129 |
| Majority-class baseline | 0.4236 |
| Float vs integer model, same tier | 1.0000 |
| Solidity vs Python, bit-exact logits | 1200 of 1200 vectors, 4 swap streams |

Back test on the same held-out episodes (LP vs hold = liquidity provider position minus buy-and-hold, bps; higher is better for providers):

| Fee policy | LP vs hold (bps) | Fee paid by uninformed traders (bps) | Uninformed volume / episode |
|---|---:|---:|---:|
| `static_calm_5bps` | -26.07 | 5.0 | 37,637 |
| `static_normal_30bps` | -17.63 | 30.0 | 38,240 |
| `static_toxic_100bps` | 10.81 | 100.0 | 25,869 |
| **neural (Saraf)** | 0.62 | 44.5 | 36,245 |
| `regime_labels` | -6.27 | 47.6 | 37,273 |
<!-- /saraf:model -->

How to read the back test: the always-toxic fee protects providers best, but it charges every uninformed trader
the top fee and drives part of that flow away. The neural fee keeps providers close to break-even against holding
while charging uninformed traders far less and keeping most of their volume. The calm and normal static fees lose
to informed flow. `regime_labels` follows the simulator's hidden regime, which the contract cannot see, as a
reference. These are simulator results; they show the mechanism works, not what a real market would pay.

<!-- saraf:real -->
**Replay on real swaps (read-only; the model is not retrained).** 1,297 swaps from the USDC/WETH Uniswap V2 pool on Ethereum mainnet (47 hours) went through the same features, weights and hysteresis the contract runs. Model v1 picked `calm` on 99% of them (most-picked tier share per model: v1 99%, v2 99%), so it charged 5.1 bps on average, close to the 5 bps static fee. Swaps whose price moved in the trader's favour by more than 10 bps over the next 10 swaps paid 5.06 bps; the rest paid 5.14 bps. So on real flow the network does not separate informed swaps: the synthetic training does not carry over to this pool, and training on real swaps is the next step. Every figure, per tier and per policy: [`docs/evidence/real.md`](docs/evidence/real.md).
<!-- /saraf:real -->

## Run it

You need [Foundry](https://getfoundry.sh) and Python 3.10 or newer; Python uses the standard library only.

```bash
git clone --recurse-submodules https://github.com/aimanmalib/saraf
cd saraf
bash scripts/gerbang-ujian.sh           # format, build, Solidity tests, Python tests; no network
python3 -m model.build --check          # retrains (a few minutes); model, evidence and parity fixture must match
bash scripts/deploy.sh --kering         # print the deployment plan without touching a network
python3 scripts/readme.py --check       # every generated figure in this README matches docs/evidence/
```

Every address, RPC endpoint, fee tier, threshold and seed is in [`config/saraf.json`](config/saraf.json); model
weights are in [`config/model.json`](config/model.json). Scripts read them; contracts receive their values as
constructor arguments. A live deployment (`bash scripts/deploy.sh`) and run (`python3 scripts/measure.py`) need
test ETH on Base Sepolia and a Foundry encrypted keystore (`--account`); no raw private key is ever used.

### Live decisions page

<https://aimanmalib.github.io/saraf/web/> ([`web/`](web/), GitHub Pages served from the repository root) is a static page with all 66 recorded
decisions as one strip and one table, beside the pool's fee tier, last applied decision and active model read live from
Base Sepolia (read-only calls, no wallet). To run it locally instead, from the repository root:
`python3 -m http.server 8000`, then open <http://localhost:8000/web/>. English and Bahasa Melayu
([ADR 0014](docs/decisions/0014-live-decisions-page.md)).

## Tests and evidence

- **Offline gate** (`scripts/gerbang-ujian.sh`): `forge fmt --check`, `forge build`, the Foundry tests (pool,
  registry, reactive contract, parity, gas) and the Python unit tests (simulator, features, training,
  quantisation, deploy plan, loop collector, latency statistics, this README's generated regions).
- **CI** ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)): runs the four commands of [Run it](#run-it)
  verbatim on Python 3.10 and 3.12; a unit test fails if the README block and the workflow drift apart.
- **Model**: [`docs/evidence/model.md`](docs/evidence/model.md), rebuilt by `python3 -m model.build`.
- **Real swaps**: [`docs/evidence/real.md`](docs/evidence/real.md) and [`real.json`](docs/evidence/real.json),
  rebuilt by `python3 scripts/replay_real.py` (read-only mainnet logs, cached; `--check` re-renders from the cache).
- **Live run**: [`docs/evidence/live.md`](docs/evidence/live.md) and the raw
  [`live.json`](docs/evidence/live.json), re-rendered without network by `python3 scripts/measure.py --report`.
- **Decisions**: one short record per technical choice in [`docs/decisions/`](docs/decisions/).

## What already exists

Other entries in this buildathon also run a small network inside `react()`, and at least one also sets a pool fee
with it. What Saraf adds: the weights are published as an on-chain event, checked against their hash and switched by
the reactive contract, with a second callback that records which model is live. The Solidity network and the Python
reference agree bit for bit on every test vector ([Model results](#model-results-synthetic-data)), and the back test
is shown next to every static fee, including the one that beats it for providers.

## Limits

- **Synthetic training data.** The network was trained only on simulator data. Its accuracy and the back test
  describe the simulator, and the README says so wherever they appear. Replayed read-only on real swaps
  ([`docs/evidence/real.md`](docs/evidence/real.md)), it reads almost every swap as calm and does not separate
  informed flow, so it does not yet carry over to a real pool.
- **Testnets only.** Base Sepolia and Reactive Lasna, with test tokens. No mainnet, no real money.
- **Small model.** Fewer than a hundred integer weights, sized to fit one `react()` call. It shows the loop and the
  governance pattern; it is not a production market-making model.
- **One decision per swap, applied a swap later.** The fee changes after the callback lands, and only once a tier
  is confirmed on consecutive swaps; a single toxic trade still pays the fee in force when it arrives.
- **No on-chain training.** Training happens offline and reproducibly; only inference and model switching run
  on-chain.

## AI disclosure

The model is the product: a neural network runs inside the reactive contract on every swap. Separately, the code
and documents in this repository were written by an AI coding agent (Claude Code) under the author's rules and
are checked by the test suite and CI. The demo film is narrated by an AI clone of the author's own voice.
The training data is synthetic and generated by a seeded simulator in this repository.

## Licence

MIT, see [LICENSE](LICENSE). Patterns for the pool, the deployer and the offline test gate are adapted from the
author's Sekejap and Pelita entries (MIT). Subscription and callback shapes are inspired by
[Reactive-Network/reactive-smart-contract-demos](https://github.com/Reactive-Network/reactive-smart-contract-demos);
no code is copied from it. Dependencies (`forge-std`, `reactive-lib-omni`) are pinned submodules, used unmodified.
