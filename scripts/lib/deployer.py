"""Idempotent Saraf deployment (scripts/deploy.sh). Pattern from the author's Sekejap entry (MIT), rewritten for Saraf.

Every step reads the chain first and does nothing when the state is already there, so a second run sends no
transaction. deployments/<chain>.json is rewritten atomically after every step, so an interrupted run resumes where
it stopped. `--kering` (dry run) prints the plan from config and touches no network and no key.
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import plan as planmod  # noqa: E402
from common import ROOT, chain_pair, load_config, load_json, load_model, rpc_for, write_json  # noqa: E402

DEPENDENTS = ("pool", "registry")  # destination contracts that trust the reactive contract's address


class DeployError(Exception):
    pass


class Side:
    """One chain: its config, RPC and deployments file."""

    def __init__(self, name, chain, rpc, out_dir):
        self.name, self.chain, self.rpc = name, chain, rpc
        self.path = Path(out_dir) / f"{name}.json"
        self.data = load_json(self.path) if self.path.exists() else {}
        self.data.setdefault("chain_id", chain["chain_id"])
        self.data.setdefault("contracts", {})

    @property
    def contracts(self):
        return self.data["contracts"]

    def save(self):
        for key, rec in self.contracts.items():
            self.data[key] = rec["address"]
        write_json(self.path, self.data)


class Deployer:
    def __init__(self, foundry, cfg, rpcs, out_dir, model, verify=True, log=print, sleep=time.sleep):
        self.f, self.cfg, self.model, self.verify_on, self.log, self.sleep = foundry, cfg, model, verify, log, sleep
        react, dest = chain_pair(cfg)
        self.sides = {n: Side(n, cfg["chains"][n], rpcs[n], out_dir) for n in (react, dest)}
        self.react, self.dest = react, dest
        self.known, self.sent = {}, 0

    def run(self):
        self.known["deployer"] = self.f.address()
        if self.known["deployer"].lower() != self.cfg["deployer"]["address"].lower():
            raise DeployError(f"keystore address {self.known['deployer']} != config deployer address")
        for step in planmod.build(self.cfg, self.react, self.dest, self.model):
            getattr(self, "do_" + step["op"])(step)
        return self.sent

    def _fill(self, value):
        out = planmod.fill(value, self.known)
        if out.startswith("<"):
            raise DeployError(f"plan uses {value} before it is known")
        return out

    # --- steps -------------------------------------------------------------------------------------------------
    def do_check_chains(self, _step):
        """Refuse to touch any chain whose id differs from config (no mainnet by accident)."""
        for side in self.sides.values():
            got = self.f.chain_id(side.rpc)
            if got != side.chain["chain_id"]:
                raise DeployError(f"{side.name}: RPC chain id {got} != config {side.chain['chain_id']}")

    def do_lreact(self, step):
        """Buys lREACT for the Lasna deployment at the faucet on the destination chain: a small trial first (the
        faucet's rate is checked before the larger payment), then what is still missing, capped at `total_wei`."""
        side, pay = self.sides[step["side"]], self.sides[step["pay_side"]]
        me, rate = self.known["deployer"], int(pay.chain["lreact_per_eth"])
        have = self.f.balance(side.rpc, me)
        if have >= step["need_wei"]:
            self.log(f"= {side.name} deployer holds {have} wei lREACT")
            return
        missing_eth = -(-(step["need_wei"] - have) // rate)
        paid = 0
        for part in (min(step["trial_wei"], missing_eth), min(missing_eth, step["total_wei"]) - step["trial_wei"]):
            if part <= 0:
                continue
            before = self.f.balance(side.rpc, me)
            self._send(pay, step["faucet"], "request(address)", [me], f"lREACT faucet +{part} wei", value_wei=part)
            paid += part
            got = self._wait_balance(side, me, before, step["wait_s"])
            self.log(f"+ {side.name} lREACT arrived: {got - before} wei for {part} wei paid")
        have = self.f.balance(side.rpc, me)
        if have < step["need_wei"]:
            raise DeployError(f"{side.name}: deployer holds {have} wei lREACT after paying {paid} wei; "
                              f"need {step['need_wei']} (raise funding.lreact_swap_eth)")

    def _wait_balance(self, side, who, before, wait_s, every=5):
        waited = 0
        while waited <= wait_s:
            now = self.f.balance(side.rpc, who)
            if now > before:
                return now
            self.sleep(every)
            waited += every
        raise DeployError(f"{side.name}: no lREACT arrived within {wait_s} s of the faucet payment")

    def do_contract(self, step):
        side, key, kind = self.sides[step["side"]], step["key"], step["kind"]
        want = [self._fill(a) for a in step["args"]]
        rec = side.contracts.get(key)
        if rec and rec["args"] == want and self.f.has_code(side.rpc, rec["address"]):
            self.log(f"= {side.name} {key} {rec['address']}")
            self.known[key] = rec["address"]
            return
        if rec:
            self.log(f"~ {side.name} {key}: constructor args changed or code gone; deploying a new one")
            side.data.setdefault("retired", []).append(dict(rec, key=key))
        expected = self.known.get(key)
        addr, tx = self.f.create(side.rpc, planmod.SPECS[kind][0], want, step.get("value_wei", 0))
        self.sent += 1
        side.contracts[key] = {"address": addr, "tx": tx, "block": self.f.receipt_block(side.rpc, tx), "kind": kind,
                               "args": want, "verified": False}
        side.save()
        self.log(f"+ {side.name} {key} {addr} tx {tx}")
        if expected and expected.lower() != addr.lower():
            self._retire_dependents()
            raise DeployError(f"{key} landed at {addr}, predicted {expected}; the pool and registry trusting the "
                              "prediction were retired, run deploy.sh again")
        self.known[key] = addr

    def _retire_dependents(self):
        dest = self.sides[self.dest]
        for key in DEPENDENTS:
            rec = dest.contracts.pop(key, None)
            if rec:
                dest.data.setdefault("retired", []).append(dict(rec, key=key))
                dest.data.pop(key, None)
        dest.save()

    def do_predict(self, step):
        """Reuse the deployed reactive contract while it still watches this pool and registry and both still trust
        it; otherwise predict the next one from the deployer's Lasna nonce (pool and registry are then redeployed)."""
        side, key = self.sides[step["side"]], step["key"]
        rec, dest = side.contracts.get(key), self.sides[self.dest].contracts
        if rec and all(dest.get(k) for k in DEPENDENTS) and self.f.has_code(side.rpc, rec["address"]):
            me = rec["address"].lower()
            watches = [rec["args"][1].lower(), rec["args"][2].lower()] == [dest[k]["address"].lower() for k in DEPENDENTS]
            trusted = all(dest[k]["args"][1].lower() == me for k in DEPENDENTS)
            if watches and trusted:
                self.known[key] = rec["address"]
                self.log(f"= {side.name} {key} keeps {rec['address']}")
                return
        nonce = self.f.nonce(side.rpc, self.known["deployer"])
        self.known[key] = self.f.compute_address(self.known["deployer"], nonce)
        self.log(f"? {side.name} {key} predicted {self.known[key]} (nonce {nonce})")

    def do_approve(self, step):
        side = self.sides[step["side"]]
        token, spender = self._fill(step["token"]), self._fill(step["spender"])
        have = int(self.f.call(side.rpc, token, "allowance(address,address)(uint256)", self.known["deployer"], spender))
        if have >= int(step["amount"]):
            self.log(f"= {side.name} allowance {token} -> {spender}")
            return
        self._send(side, token, "approve(address,uint256)", [spender, step["amount"]], f"approve {token}")

    def do_liquidity(self, step):
        side, pool = self.sides[step["side"]], self._fill(step["pool"])
        if int(self.f.call(side.rpc, pool, "reserve0()(uint112)")) > 0:
            self.log(f"= {side.name} pool {pool} has liquidity")
            return
        self._send(side, pool, "addLiquidity(uint256,uint256)", step["amounts"], "addLiquidity")

    def do_fund(self, step):
        side, to = self.sides[step["side"]], self._fill(step["to"])
        have = self.f.balance(side.rpc, to)
        if have >= step["wei"]:
            self.log(f"= {side.name} {to} holds {have} wei")
            return
        self._send(side, to, None, [], f"fund {to} +{step['wei'] - have} wei", value_wei=step["wei"] - have)

    def do_publish(self, step):
        """Publishes the starting model as `version` unless the registry already holds it. A registry that holds
        that version with another hash is an error: the deployed files and the chain disagree."""
        side, reg, version = self.sides[step["side"]], self._fill(step["registry"]), int(step["version"])
        latest = int(self.f.call(side.rpc, reg, "latestVersion()(uint32)"))
        if latest >= version:
            h = self.f.call(side.rpc, reg, "modelHash(uint32)(bytes32)", version)
            if h.lower() != step["sha256"].lower():
                raise DeployError(f"registry holds v{version} with hash {h}, config model has {step['sha256']}")
            self.log(f"= {side.name} registry already holds model v{version}")
            return
        if latest != version - 1:
            raise DeployError(f"registry is at v{latest}; publishing v{version} would number it v{latest + 1}")
        tx = self._send(side, reg, "publish(bytes)", [step["weights"]], f"publish model v{version}")
        side.data.setdefault("published", {})[str(version)] = {"tx": tx, "sha256": step["sha256"]}
        side.save()

    def do_verify(self, _step):
        if not self.verify_on:
            return
        for side in self.sides.values():
            for key, rec in side.contracts.items():
                if rec.get("verified"):
                    continue
                link = self._verify_one(side, key, rec)
                if not link:  # an explorer outage must not undo a finished deployment
                    continue
                rec["verified"], rec["source"] = True, link
                side.save()
                self.log(f"+ {side.name} {key} verified: {link}")

    def _verify_one(self, side, key, rec):
        """The chain's verifier, then each config `fallback` in turn. Returns the first source link, else None."""
        contract, sig = planmod.SPECS[rec["kind"]]
        primary, cid = self.cfg["verifiers"][side.name], side.chain["chain_id"]
        for v in [primary, *primary.get("fallback", [])]:
            try:
                self.f.verify(rec["address"], contract, cid, sig, rec["args"], v["verifier"], v.get("verifier_url"))
            except Exception as e:
                self.log(f"! {side.name} {key} not verified by {v['verifier']}: {str(e).splitlines()[0]}")
                continue
            return v["link"].format(chain_id=cid, address=rec["address"])
        return None

    def _send(self, side, to, sig, args, label, value_wei=0):
        tx = self.f.send(side.rpc, to, sig, [str(a) for a in args], value_wei)
        self.sent += 1
        self.log(f"+ {side.name} {label} tx {tx}")
        return tx


def dry_run(cfg, model, out=print):
    """Prints the plan with what config already knows (deployer address); no RPC, no keystore."""
    react, dest = chain_pair(cfg)
    known = {"deployer": cfg["deployer"]["address"]}
    for i, step in enumerate(planmod.build(cfg, react, dest, model), 1):
        out(f"{i:2d}. {planmod.describe(step, known)}")
    return 0


def main(argv=None):
    import argparse

    from foundry import Foundry, auth_from_env

    ap = argparse.ArgumentParser(description="Deploy Saraf (idempotent). RPCs: SARAF_RPC_<CHAIN> overrides config.")
    ap.add_argument("--out", default=str(ROOT / "deployments"), help="folder for <chain>.json")
    ap.add_argument("--no-verify", action="store_true", help="skip source verification")
    ap.add_argument("--kering", "--dry-run", dest="dry", action="store_true",
                    help="print the transaction plan; no network, no key")
    a = ap.parse_args(argv)
    cfg = load_config()
    model = load_model(cfg, "initial")
    if a.dry:
        return dry_run(cfg, model)
    rpcs = {n: rpc_for(n, c) for n, c in cfg["chains"].items()}
    d = Deployer(Foundry(auth_from_env(cfg["deployer"]["account"]), cwd=ROOT), cfg, rpcs, a.out, model,
                 verify=not a.no_verify)
    try:
        sent = d.run()
    except Exception as e:
        print(f"deploy: FAILED: {e}", file=sys.stderr)
        return 1
    print(f"deploy: OK ({sent} transactions sent; files in {a.out})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
