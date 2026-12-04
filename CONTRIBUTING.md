# Contributing

Thanks for helping. Saraf lets a neural network set a pool fee from inside a reactive contract, so two things get
extra scrutiny: who may change the fee or the model, and whether the Solidity inference still matches the Python
reference bit for bit.

## Set up

[Foundry](https://getfoundry.sh) 1.8.7 and Python 3.10 or later (standard library only; nothing to install with pip).

```sh
git clone --recurse-submodules https://github.com/aimanmalib/saraf
cd saraf
bash scripts/gerbang-ujian.sh       # shell syntax, Solidity format, build, Solidity tests, Python tests (offline)
bash scripts/deploy.sh --kering     # print the deployment plan; no network, no key
```

If Foundry is not in your `PATH`, set `FOUNDRY_BIN` to the folder that holds `forge` and `cast`.

## Before you open a pull request

- Run `bash scripts/gerbang-ujian.sh`; it is the whole offline gate.
- A change to the features, the network or the fixed-point maths changes both sides: rebuild with
  `python3 -m model.build` and keep the parity tests green. The spec is
  [ADR 0003](docs/decisions/0003-model-fixed-point-spec.md).
- `SarafReactive.react()` should not revert on an ordinary log: the network bills a reverted reaction too.
- A change to who may call `setFee` or `modelActivated` needs a test that fails without your change.
- No proxy pattern, `delegatecall` or `selfdestruct` in the contracts.
- Addresses, RPC endpoints, fee tiers, thresholds and seeds live in `config/saraf.json`, weights in
  `config/model.json`, not in code.
- Figures in the README come from `docs/evidence/` through `scripts/readme.py`; don't edit a generated number by
  hand. `python3 scripts/readme.py --check` tells you when the README is stale.
- Never put a private key, keystore or password in a command line, a log, a test fixture or a commit. Scripts sign
  with a Foundry keystore (`--account`), never `--private-key`.
- Training data is synthetic; say so wherever you report model quality.
- One topic per pull request; describe how you tested it.

## Decisions

Each technical choice has a short record in [docs/decisions/](docs/decisions/). If your change reverses one, add a
new record that says why.
