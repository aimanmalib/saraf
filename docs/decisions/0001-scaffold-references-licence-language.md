# 0001 — Scaffold, references, licences and README language

Status: accepted · 2026-12-04

## Context

Saraf is a test DEX pool on Base Sepolia whose swap fee is chosen by a small integer neural network that runs
inside a reactive contract on Reactive Lasna. It is built for the Reactive Omni Buildathon track «Reactive Meets
AI», whose one rule is that the AI must be part of the running system. The rules ask for work built during the
event; prior work may come in as a dependency only.

## Decisions

1. **Toolchain.** Foundry (`solc 0.8.29`, `evm_version = cancun`), the same settings as the author's earlier
   Sekejap and Pelita entries. Dependencies are git submodules pinned to exact commits:
   - `lib/forge-std` — foundry-rs/forge-std `620536f` (v1.16.1), MIT/Apache-2.0.
   - `lib/reactive-lib-omni` — Reactive-Network/reactive-lib-omni `3ade0dc` (v0.1.0, 2026-05-21). The repository
     has no licence file and its sources carry `SPDX-License-Identifier: UNLICENSED`; it is the official base
     library every Reactive contract inherits from, so it is used as an unmodified dependency, never copied
     into `src/`.
2. **Reference design, not code.** Reactive-Network/reactive-smart-contract-demos (no licence file, files
   carry `GPL-2.0-or-later` headers) is read as a blueprint only — which events to subscribe to and the shape of
   a callback. Every contract here is written for this project under MIT; the README says «inspired by» with a
   link. Public translators from PyTorch to Solidity were looked at for ideas only (unclear licences, floating
   point); the fixed-point network, its quantisation and the Solidity inference are written from scratch.
3. **Borrowed patterns from the author's Sekejap and Pelita entries (MIT, built during this buildathon).** They
   supply the shape of the offline test gate (`scripts/gerbang-ujian.sh`), the V2-style pool, the idempotent
   deployer, the loop-latency measurer and the submission pipeline, plus the chain facts they confirmed on-chain:
   Lasna system contract, Base Sepolia callback proxy, lREACT faucet. They are copied and adapted here, never
   imported by path.
4. **Two config files.** `config/saraf.json` holds every address, RPC endpoint, fee tier, hysteresis threshold,
   seed and measurement count; `config/model.json` (from the training step) holds the network weights. Scripts
   read them; contracts take these values as constructor arguments or on-chain model publications.
   `tests/test_config.py` pins the shape (testnets only, ascending fee tiers, one output class per tier).
5. **Keys.** The deployer is a Foundry encrypted keystore named `saraf`; scripts pass
   `--account saraf --password-file <file outside the repo>`. No private key is passed on a command line or
   stored in the repository. The public deployer address is in the config.
6. **Python.** Standard library only for the model, scripts and tests, so anyone can reproduce training and the
   parity fixture without installing anything. Tests never touch the network (JSON fixtures).
7. **README language.** The buildathon is international and judged in English, so the README and docs are
   English only. A short Malay summary (`README.ms.md`) may be added if the publishing check asks for it.
8. **Provisional values.** Fee tiers (5 / 30 / 100 bps), `confirm_events`, network size and `max_gas` in the
   config are first choices; they are revisited with measurements once the model and contracts exist, and any
   change is recorded in a later decision.
9. **Honesty about data.** The model is trained on a seeded market simulator. Every document that reports model
   quality says the data is synthetic.

## Rollback

Everything here is a file in git; contracts are redeployable test contracts (new addresses are recorded in
`deployments/` and a new decision record); a new model is a new on-chain publication, not a redeploy.
