#!/usr/bin/env bash
# Deploys Saraf: two test tokens + SarafPool + ModelRegistry on Base Sepolia, SarafReactive on Reactive Lasna, then
# publishes model v1 so the reactive contract confirms it on chain. Idempotent: a second run sends no transaction.
# Writes deployments/<chain>.json after every step.
#
# Key: Foundry keystore `saraf` + ~/.config/saraf/keystore.pass (SARAF_ACCOUNT / SARAF_KEYSTORE /
# SARAF_PASSWORD_FILE override). RPC: SARAF_RPC_LASNA / SARAF_RPC_BASE_SEPOLIA override config.
# Options: --kering (alias --dry-run: print the plan, no network, no key)  --no-verify  --out <dir>
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
exec python3 "$here/lib/deployer.py" "$@"
