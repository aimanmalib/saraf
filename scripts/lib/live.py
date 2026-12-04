"""Connects the demo scripts to the live deployment: config, keystore, RPC clients, addresses from deployments/."""

from common import ROOT, chain_pair, load_config, load_json, rpc_for
from foundry import Foundry, auth_from_env
from rpc import for_chain
from runner import Runner
from watch import Chain

NEEDED = {"base-sepolia": ("token0", "token1", "pool", "registry"), "lasna": ("reactive",)}


def addresses(deploy_dir):
    out = {}
    for name, keys in NEEDED.items():
        path = deploy_dir / f"{name}.json"
        if not path.exists():
            raise SystemExit(f"{path} missing: run scripts/deploy.sh first")
        data = load_json(path)
        for k in keys:
            if k not in data:
                raise SystemExit(f"{path} has no {k}: run scripts/deploy.sh again")
            out[k] = data[k]
    return out


def connect(deploy_dir=ROOT / "deployments", log=print):
    cfg = load_config()
    react, dest = chain_pair(cfg)
    rpcs = {n: rpc_for(n, c) for n, c in cfg["chains"].items()}
    ua = cfg["user_agent"]
    base = Chain(for_chain(cfg["chains"][dest], rpcs[dest], ua), cfg["chains"][dest])
    lasna = Chain(for_chain(cfg["chains"][react], rpcs[react], ua), cfg["chains"][react])
    f = Foundry(auth_from_env(cfg["deployer"]["account"]), cwd=ROOT)
    return cfg, Runner(f, cfg, base, lasna, rpcs[dest], addresses(deploy_dir), cfg["deployer"]["address"], log=log)
