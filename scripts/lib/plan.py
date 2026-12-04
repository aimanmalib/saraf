"""The deployment plan as data (no network): what `scripts/deploy.sh` does, in order, and what `--kering` prints.

Values in `{braces}` are filled in while the plan runs: `{deployer}` from the keystore, contract keys from the
addresses deployed (or found in deployments/) earlier in the same plan. Order (ADR 0004 §6, ADR 0006): the pool and
the registry trust exactly one reactive contract, so its Lasna address is predicted from the deployer's Lasna nonce
before either is deployed; model v1 is published only after the reactive contract subscribed, so the switch to v1
travels the same event → reactive → callback path as every later model.
"""

import re

from foundry import to_wei

SPECS = {
    "token": ("src/TestToken.sol:TestToken", "constructor(string,string,uint256,address)"),
    "pool": ("src/SarafPool.sol:SarafPool", "constructor(address,address,address,address,uint16[],uint8)"),
    "registry": ("src/ModelRegistry.sol:ModelRegistry", "constructor(address,address,uint256)"),
    "reactive": (
        "src/SarafReactive.sol:SarafReactive",
        "constructor(uint256,address,address,uint64,(uint8,uint32,uint8,uint32,uint32,uint8,uint8,uint8),"
        "uint8,uint8,uint8,uint256,bytes)",
    ),
}
PLACEHOLDER = re.compile(r"^\{([a-z0-9_]+)\}$")


def feature_params(cfg):
    """Features.Params as a Solidity tuple literal, field order of src/lib/Features.sol."""
    f = cfg["features"]
    vals = [f["price_shift"], f["return_mult"], f["ema_shift"], f["size_mult"], f["dt_cap_s"], f["streak_cap"],
            f["clamp"], cfg["model"]["frac_bits"]]
    return "(" + ",".join(str(v) for v in vals) + ")"


def tier_fees(cfg):
    return "[" + ",".join(str(t["fee_bps"]) for t in cfg["fees"]["tiers"]) + "]"


def build(cfg, react, dest, model):
    """Ordered steps for one deployment. `react`/`dest` are chain names in cfg["chains"]; `model` = the model
    document the reactive contract starts with (and that is published as version 1)."""
    d, pool, funding, fees = cfg["chains"][dest], cfg["pool"], cfg["funding"], cfg["fees"]
    t0, t1 = pool["tokens"]
    lasna_need = to_wei(funding["reactive_lreact"]) + to_wei(funding["lasna_gas_lreact"])
    return [
        {"op": "check_chains"},
        {"op": "lreact", "side": react, "pay_side": dest, "faucet": d["lreact_faucet"], "need_wei": lasna_need,
         "trial_wei": to_wei(funding["lreact_swap_trial_eth"]), "total_wei": to_wei(funding["lreact_swap_eth"]),
         "wait_s": funding["lreact_wait_s"]},
        {"op": "contract", "side": dest, "key": "token0", "kind": "token",
         "args": [t0["name"], t0["symbol"], pool["token_supply"], "{deployer}"]},
        {"op": "contract", "side": dest, "key": "token1", "kind": "token",
         "args": [t1["name"], t1["symbol"], pool["token_supply"], "{deployer}"]},
        {"op": "predict", "side": react, "key": "reactive"},
        {"op": "contract", "side": dest, "key": "pool", "kind": "pool",
         "args": [d["callback_proxy"], "{reactive}", "{token0}", "{token1}", tier_fees(cfg), fees["initial_tier"]]},
        {"op": "contract", "side": dest, "key": "registry", "kind": "registry",
         "args": [d["callback_proxy"], "{reactive}", cfg["model"]["max_params"]]},
        {"op": "approve", "side": dest, "token": "{token0}", "spender": "{pool}", "amount": pool["initial_reserve0"]},
        {"op": "approve", "side": dest, "token": "{token1}", "spender": "{pool}", "amount": pool["initial_reserve1"]},
        {"op": "liquidity", "side": dest, "pool": "{pool}",
         "amounts": [pool["initial_reserve0"], pool["initial_reserve1"]]},
        {"op": "contract", "side": react, "key": "reactive", "kind": "reactive",
         "args": [d["chain_id"], "{pool}", "{registry}", d["callback_gas_limit"], feature_params(cfg),
                  len(fees["tiers"]), fees["initial_tier"], cfg["hysteresis"]["confirm_events"],
                  cfg["model"]["max_params"], model["canonical_hex"]],
         "value_wei": to_wei(funding["reactive_lreact"])},
        {"op": "fund", "side": react, "to": "{reactive}", "wei": to_wei(funding["reactive_lreact"])},
        {"op": "fund", "side": dest, "to": "{pool}", "wei": to_wei(funding["pool_eth"])},
        {"op": "fund", "side": dest, "to": "{registry}", "wei": to_wei(funding["registry_eth"])},
        {"op": "publish", "side": dest, "registry": "{registry}", "version": model["version"],
         "weights": model["canonical_hex"], "sha256": model["sha256"]},
        {"op": "verify"},
    ]


def fill(value, known):
    """Replaces a `{name}` placeholder with known[name]; unknown names stay as `<name>` (dry run)."""
    m = PLACEHOLDER.match(str(value))
    if not m:
        return str(value)
    return known.get(m.group(1), f"<{m.group(1)}>")


def short(v, keep=24):
    """Long hex blobs (model weights) shortened for the log; addresses and numbers printed whole."""
    s = str(v)
    return f"{s[:keep]}… ({(len(s) - 2) // 2} bytes)" if s.startswith("0x") and len(s) > 66 else s


def describe(step, known):
    """One human line per step, for `--kering` and the run log."""
    f = lambda v: fill(v, known)  # noqa: E731
    op = step["op"]
    if op == "check_chains":
        return "read chain ids of every RPC; refuse any chain whose id differs from config"
    if op == "lreact":
        return (f"{step['side']}: if deployer holds < {step['need_wei']} wei lREACT, pay the faucet {step['faucet']} on "
                f"{step['pay_side']} {step['trial_wei']} wei first, then the rest up to {step['total_wei']} wei")
    if op == "contract":
        contract, sig = SPECS[step["kind"]]
        value = f" value {step['value_wei']} wei" if step.get("value_wei") else ""
        args = ", ".join(short(f(a)) for a in step["args"])
        return f"{step['side']}: forge create {contract} {sig} args [{args}]{value}"
    if op == "approve":
        return f"{step['side']}: {f(step['token'])}.approve({f(step['spender'])}, {step['amount']}) if allowance lower"
    if op == "liquidity":
        return f"{step['side']}: {f(step['pool'])}.addLiquidity({', '.join(map(str, step['amounts']))}) if reserves are 0"
    if op == "predict":
        return f"{step['side']}: predict {step['key']} address = cast compute-address <deployer> --nonce <Lasna nonce>"
    if op == "fund":
        return f"{step['side']}: top up {f(step['to'])} to {step['wei']} wei by plain transfer"
    if op == "publish":
        return (f"{step['side']}: {f(step['registry'])}.publish(model v{step['version']} {short(step['weights'])}) "
                f"if latestVersion < {step['version']}; expect sha256 {step['sha256']}")
    if op == "verify":
        return "verify sources (Blockscout on Base Sepolia, Sourcify on Lasna) unless --no-verify"
    raise ValueError(f"unknown step {op}")
