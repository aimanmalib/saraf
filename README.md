<p align="center"><img src="brand/logo.svg" width="112" height="112" alt="Saraf"></p>

<h1 align="center">Saraf</h1>

<p align="center"><a href="LICENSE"><img src="https://img.shields.io/badge/licence-MIT-3fd6a3" alt="Licence: MIT"></a> <img src="https://img.shields.io/badge/network-testnet%20only-3a4a60" alt="Testnet only"> <img src="https://img.shields.io/badge/model-on--chain-ff7a59" alt="Model runs on-chain"></p>

<p align="center"><b>A pool fee chosen by a neural network that lives inside a reactive contract.</b> · <i>Yuran kolam yang dipilih oleh rangkaian neural di dalam kontrak reaktif.</i><br>
Built in Malaysia by <a href="https://aimanmalib.com">Aiman Malib</a> · <a href="https://sasateguh.com">Sasa Teguh</a></p>

<p align="center"><a href="#how-it-works">How it works</a> · <a href="#run-it">Run it</a> · <a href="#tests-and-evidence">Tests and evidence</a> · <a href="#limits">Limits</a> · <a href="docs/decisions/">Decisions</a> · <a href="README.ms.md">Bahasa Melayu</a></p>

<p align="center"><img src="docs/media/loop.svg" width="840" alt="The two Saraf loops: swaps on Base Sepolia reach the reactive contract on Lasna, which runs the network and sets the pool fee by callback; publishing new weights swaps the model and is confirmed by a second callback"></p>

Liquidity providers in a constant-product pool are paid a fixed fee on every trade. That fixed fee is the same
whether the trade comes from someone who simply wants the other token, or from an arbitrageur who already knows
the price has moved elsewhere and is picking off the stale quote. The second kind of flow is called toxic: the
provider loses more to it than the fee earns back. A static fee is too high for calm, harmless flow and too low
for toxic bursts.

Saraf lets a small neural network decide the fee. Every swap on a test pool on Base Sepolia emits an event with
the new reserves, the trade size and the block timestamp. A reactive contract on Reactive Lasna subscribes to that
event, keeps running market features (price return, a volatility average, relative trade size, time since the
last swap, direction streak), and runs an integer multilayer perceptron on them inside `react()`. The network
outputs one of three tiers: calm, normal or toxic. When the chosen tier changes, the reactive contract sends a
callback that sets the pool fee on Base Sepolia. "Saraf" is Malay for "nerve".

Saraf is an entry to the Reactive Omni Buildathon, track «Reactive Meets AI». The track rule is that the AI has to be part of the running system, not just the tool that wrote the code. Here
the model is the system: there is no server, no inference API and no keeper key. The weights live on-chain, the
inference runs on-chain, and every decision is emitted as an event with its features, logits, tier and the hash
of the model that made it, so anyone can audit why the fee moved.

## How it works

<p align="center"><img src="docs/media/network.svg" width="840" alt="The network: five market features, eight hidden ReLU units, three outputs, one per fee tier"></p>

1. **Fee loop.** `SarafPool` (x·y=k, V2 style) emits `SwapObserved` with reserves, amount, direction and
   `block.timestamp`. The timestamp is in the event because reactive log records do not carry the block time, and
   Base Sepolia's fast blocks make block counts a poor clock. `SarafReactive` updates its features, runs the
   network and emits `Decision`. A tier change confirmed on consecutive swaps (hysteresis from the config) becomes
   a callback to `SarafPool.setFee`, which accepts only the callback proxy and only fees from the configured list.
2. **Model loop.** New weights are published on Base Sepolia with `ModelRegistry.publish`, which emits
   `ModelPublished(version, hash, weights)`. The reactive contract checks that the weights match the hash, switches
   to the new model and confirms it with a `modelActivated` callback, so the registry records which model is live.
   Updating the model is an on-chain event, not a redeploy.
3. **Bit-exact parity.** The network is trained offline in plain Python on a seeded market simulator, then
   quantised to integer fixed point. The Python reference inference and the Solidity inference must produce the
   same logits, bit for bit, on a fixture of at least a thousand inputs; the Foundry suite checks every one.

Why a reactive contract and not a keeper bot: the decision has to be made after every swap, by code nobody can
switch off or front-run with a private server. Reactive Network delivers the pool's own events to the model and the
model's own decisions back to the pool, with both sides on-chain and auditable.

## Run it

You need [Foundry](https://getfoundry.sh) and Python 3.10 or newer; Python uses the standard library only.

```bash
git clone --recurse-submodules https://github.com/aimanmalib/saraf
cd saraf
bash scripts/gerbang-ujian.sh   # format, build, Solidity tests, Python tests; no network
```

Every address, RPC endpoint, fee tier, threshold and seed is in [`config/saraf.json`](config/saraf.json). Scripts
read it; contracts receive its values as constructor arguments. Deployment uses a Foundry encrypted keystore
(`--account`), never a raw private key.

## Tests and evidence

The offline gate runs `forge fmt --check`, `forge build`, the Foundry tests and the Python unit tests without
touching any network. Model quality and the back test of static against neural fees are in
[`docs/evidence/model.md`](docs/evidence/model.md) (synthetic data; rebuild with `python3 -m model.build`, verify
with `python3 -m model.build --check`). The fixed-point spec the contract must match is
[ADR 0003](docs/decisions/0003-model-fixed-point-spec.md), and the parity fixture is
[`test/fixtures/parity.json`](test/fixtures/parity.json). The measured live loop will be published under
`docs/evidence/` once it runs; every figure in this README will come from those files, with the transaction
hashes needed to check it on an explorer.

## Limits

- **Synthetic data.** The network is trained on a seeded simulator of noise traders and informed arbitrage that
  follows outside price moves and jumps, under three hidden market regimes. It is not trained on real market data, and the README says so
  wherever model quality is reported.
- **Testnets only.** Base Sepolia and Reactive Lasna, with test tokens. No mainnet, no real money.
- **Small model.** Fewer than a hundred integer weights, sized to fit the gas budget of one `react()` call. It shows the
  loop and the governance pattern; it is not a production market-making model.
- **No on-chain training.** Training happens offline and reproducibly; only inference and model switching run
  on-chain.

## AI disclosure

The model is the product: a neural network runs inside the reactive contract on every swap. Separately, the code
and documents in this repository were written with AI assistance (Claude Code), reviewed and tested by the author.
The training data is synthetic and generated by a seeded simulator in this repository.

## Licence

MIT, see [LICENSE](LICENSE). Patterns for the pool, the deployer and the offline test gate are adapted from the
author's Sekejap and Pelita entries (MIT). Subscription and callback shapes are inspired by
[Reactive-Network/reactive-smart-contract-demos](https://github.com/Reactive-Network/reactive-smart-contract-demos);
no code is copied from it. Dependencies (`forge-std`, `reactive-lib-omni`) are pinned submodules, used unmodified.
