# Security policy

Saraf is a buildathon entry that runs on testnets only: Base Sepolia (chain 84532) and Reactive Lasna (chain
5318007). The contracts are not audited and the model is trained on synthetic data. Do not deploy them with real
money.

## Reporting a vulnerability

Please don't open a public issue. Use
[private vulnerability reporting](https://github.com/aimanmalib/saraf/security/advisories/new); it reaches only the
maintainer. Include the contract, the chain, and a transaction hash or a failing test if you have one. I aim to reply
within seven days.

## What is in scope

- `src/`: `SarafPool`, `ModelRegistry` and the test token on Base Sepolia, `SarafReactive` with its `Features` and
  `Mlp` libraries on Lasna.
- `model/`: training, quantisation and the reference inference that the contract must match bit for bit.
- `scripts/`: deployment, the demo, the loop measurer and the README generator. A path that could print, log or
  commit a private key or keystore password is a vulnerability.

## How the contracts limit what a callback can do

- `SarafPool.setFee` runs only when the Reactive callback proxy calls it on behalf of the reactive contract this
  deployment registered (`onlyServiceProvider` and `onlyCallbackSender`). It accepts only a tier index from the list
  fixed at deployment, and only a decision number newer than the last one applied, so a delayed callback cannot undo
  a newer decision.
- `ModelRegistry.publish` is limited to the registry owner and checks the weight layout. `modelActivated` has the
  same callback checks as `setFee`, and accepts only a (version, hash) pair that was published and is newer than the
  active one.
- `SarafReactive` switches models only when the published weights hash to the published sha256, have the expected
  shape and size, and carry a newer version; anything else is logged as `ModelRejected` and ignored.
- `SarafReactive.react()` acts only on `SwapObserved` from the configured pool and `ModelPublished` from the
  configured registry, on the configured origin chain, and is callable only by the Reactive system contract.
- `react()` does not revert on a log it does not handle, because the network bills a reverted reaction too.
- There is no proxy pattern, `delegatecall` or `selfdestruct` in `src/`.
