# 0002 — Test funds: Sepolia → Base Sepolia bridge

Status: accepted · 2026-12-04

## Context

Deploying the pool, token, registry and reactive contract and running the measured loop needs roughly
0.05 ETH on Base Sepolia (the author's Sekejap entry used about that for one full deploy) plus lREACT on
Lasna, which is bought from the Base Sepolia lREACT faucet contract. All funds are testnet funds with no
monetary value. No mainnet chain is touched.

## Decision

Two throwaway Sepolia (L1) test wallets that already held faucet ETH were drained into the Saraf deployer
through the canonical OP Stack `L1StandardBridge` on Sepolia
(`0xfd0Bf71F60660E2f608ed56e1659C450eB113120`, `depositETHTo(address,uint32,bytes)`, L2 gas 200 000,
recipient = deployer `0x8aE100FF7a7416A673570207bF871cE46366D0BE`). Each wallet kept 0.001 ETH for gas.

| From (Sepolia) | Value (wei) | L1 deposit tx |
|---|---|---|
| `0x68C1F73E1E78fD8a02ec5930A32D1FAe47675dd3` | 49489828021828032 | [`0x418b54da…9518`](https://sepolia.etherscan.io/tx/0x418b54dac5decda605a96b53fab79214c485f6dad8d04f0086bbbb361fbd9518) |
| `0x55cF8909ecB9cB4f791a7396B2D4A4eD478001C7` | 49499999988556536 | [`0xa8241876…11fd`](https://sepolia.etherscan.io/tx/0xa8241876ad59f124cc6ca03e0702c34c9c8fbca682fccb87ea236f76cc0911fd) |

Private keys were read into the signing process only; they are not stored in this repository or its logs.
The deployer itself is a Foundry keystore account (`--account saraf`).

## Consequences

- Both deposits arrived on Base Sepolia within about six minutes: deployer balance 0 → 98989828010384568 wei
  (0.09899 ETH), measured with `cast balance` on 2026-12-04 03:10 UTC. Deploy and the live loop spend from it.
- If more is needed later, the fallback is another faucet drip bridged the same way.
