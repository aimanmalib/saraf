"""deploy.sh logic offline: the plan's order and arguments, idempotence, nonce prediction, lREACT purchase, model
publish. A fake Foundry keeps the chain state in memory; no network, no key."""
import io
from decimal import Decimal
import tempfile
import unittest
from contextlib import redirect_stdout

from tests.fakes import ROOT  # also puts scripts/lib on sys.path

import plan
from common import chain_pair, load_config, load_model
from deployer import Deployer, DeployError, dry_run

ME = "0x8aE100FF7a7416A673570207bF871cE46366D0BE"


class FakeFoundry:
    def __init__(self, lasna_lreact=0, faucet_rate=100, chain_ids=None):
        self.code, self.bal, self.n, self.sent = set(), {("lasna", ME): lasna_lreact}, {"lasna": 0, "base": 0}, []
        self.latest, self.hashes, self.allow, self.reserve, self.rate = 0, {}, {}, 0, faucet_rate
        self.ids = chain_ids or {"lasna": 5318007, "base": 84532}

    @staticmethod
    def side(rpc):
        return "lasna" if "lasna" in rpc else "base"

    def address(self):
        return ME

    def chain_id(self, rpc):
        return self.ids[self.side(rpc)]

    def has_code(self, rpc, a):
        return a.lower() in self.code

    def balance(self, rpc, a):
        return self.bal.get((self.side(rpc), a), 0)

    def nonce(self, rpc, a):
        return self.n[self.side(rpc)]

    def compute_address(self, d, nonce):
        return "0x" + format(0xAAAA0000 + nonce, "040x")

    def create(self, rpc, contract, args, value_wei=0):
        s = self.side(rpc)
        addr = self.compute_address(ME, self.n[s]) if s == "lasna" else "0x" + format(0xBBBB0000 + self.n[s], "040x")
        self.n[s] += 1
        self.code.add(addr.lower())
        self.sent.append(("create", contract.split(":")[1], list(args), value_wei))
        if value_wei:
            self.bal[(s, addr)] = self.bal.get((s, addr), 0) + value_wei
        return addr, "0x" + format(len(self.sent), "064x")

    def receipt_block(self, rpc, tx):
        return 1

    def call(self, rpc, to, sig, *args):
        if sig.startswith("allowance"):
            return str(self.allow.get((to, args[1]), 0))
        if sig.startswith("reserve0"):
            return str(self.reserve)
        if sig.startswith("latestVersion"):
            return str(self.latest)
        return self.hashes[int(args[0])]

    def send(self, rpc, to, sig=None, args=(), value_wei=0):
        s = self.side(rpc)
        self.n[s] += 1
        self.sent.append(("send", sig, list(args), value_wei))
        if sig == "approve(address,uint256)":
            self.allow[(to, args[0])] = int(args[1])
        elif sig == "addLiquidity(uint256,uint256)":
            self.reserve = int(args[0])
        elif sig == "publish(bytes)":
            self.latest += 1
            self.hashes[self.latest] = PUBLISHED_HASH[args[0]]
        elif sig == "request(address)":
            self.bal[("lasna", args[0])] = self.bal.get(("lasna", args[0]), 0) + value_wei * self.rate
        elif sig is None:
            self.bal[(s, to)] = self.bal.get((s, to), 0) + value_wei
        return "0x" + format(len(self.sent), "064x")


CFG = load_config()
MODEL = load_model(CFG, "initial")
PUBLISHED_HASH = {MODEL["canonical_hex"]: MODEL["sha256"]}
RPCS = {"lasna": "lasna-rpc", "base-sepolia": "base-rpc"}


def deploy(f, out, model=MODEL):
    d = Deployer(f, CFG, RPCS, out, model, verify=False, log=lambda *_: None, sleep=lambda _s: None)
    return d, d.run()


def solidity_params_order():
    """Config values in the field order of `struct Params` in src/lib/Features.sol (read from the source)."""
    src = (ROOT / "src" / "lib" / "Features.sol").read_text()
    body = src.split("struct Params {", 1)[1].split("}", 1)[0]
    fields = [line.split()[1].rstrip(";") for line in body.strip().splitlines()]
    f = CFG["features"]
    by_name = {"priceShift": f["price_shift"], "returnMult": f["return_mult"], "emaShift": f["ema_shift"],
               "sizeMult": f["size_mult"], "dtCap": f["dt_cap_s"], "streakCap": f["streak_cap"], "clamp": f["clamp"],
               "fracBits": CFG["model"]["frac_bits"]}
    return [by_name[n] for n in fields]


class Plan(unittest.TestCase):
    def test_reactive_address_predicted_before_contracts_that_trust_it_and_model_published_last(self):
        steps = plan.build(CFG, *chain_pair(CFG), MODEL)
        keys = [s["op"] if s["op"] != "contract" else s["key"] for s in steps]
        self.assertLess(keys.index("predict"), keys.index("pool"))
        self.assertLess(keys.index("predict"), keys.index("registry"))
        self.assertLess(keys.index("reactive"), keys.index("publish"))
        self.assertEqual(keys[-1], "verify")
        rx = next(s for s in steps if s["op"] == "contract" and s["key"] == "reactive")
        self.assertEqual(rx["args"][4], "(" + ",".join(str(v) for v in solidity_params_order()) + ")")
        self.assertEqual(rx["args"][-1], MODEL["canonical_hex"])

    def test_dry_run_needs_no_network_and_names_every_contract(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            dry_run(CFG, MODEL)
        text = buf.getvalue()
        for name in ("TestToken", "SarafPool", "ModelRegistry", "SarafReactive", "publish(model v1", "faucet"):
            self.assertIn(name, text)
        self.assertEqual(len(text.strip().splitlines()), len(plan.build(CFG, *chain_pair(CFG), MODEL)))


class Deploy(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_second_run_sends_nothing(self):
        f = FakeFoundry()
        d, sent = deploy(f, self.tmp.name)
        self.assertGreaterEqual(sent, 12)
        self.assertEqual(f.latest, 1)
        rx = d.sides["lasna"].contracts["reactive"]["address"]
        for key in ("pool", "registry"):
            self.assertEqual(d.sides["base-sepolia"].contracts[key]["args"][1], rx)
        self.assertEqual(deploy(f, self.tmp.name)[1], 0)

    def test_lreact_trial_first_then_the_rest(self):
        f = FakeFoundry()
        deploy(f, self.tmp.name)
        paid = [v for kind, sig, _, v in f.sent if sig == "request(address)"]
        fund, rate = CFG["funding"], CFG["chains"]["base-sepolia"]["lreact_per_eth"]  # shape, not the owner's numbers: trial first, then the rest up to the cap
        trial, cap = (int(Decimal(fund[k]) * 10**18) for k in ("lreact_swap_trial_eth", "lreact_swap_eth"))
        need = int((Decimal(fund["reactive_lreact"]) + Decimal(fund["lasna_gas_lreact"])) * 10**18) // rate
        self.assertEqual(paid, [trial, min(need, cap) - trial])

    def test_enough_lreact_buys_none(self):
        f = FakeFoundry(lasna_lreact=10**19)
        deploy(f, self.tmp.name)
        self.assertFalse([s for s in f.sent if s[1] == "request(address)"])

    def test_faucet_shortfall_stops_before_any_contract(self):
        f = FakeFoundry(faucet_rate=10)
        with self.assertRaises(DeployError):
            deploy(f, self.tmp.name)
        self.assertFalse([s for s in f.sent if s[0] == "create"])

    def test_wrong_chain_id_refused(self):
        with self.assertRaises(DeployError):
            deploy(FakeFoundry(chain_ids={"lasna": 5318007, "base": 8453}), self.tmp.name)

    def test_prediction_miss_retires_pool_and_registry(self):
        f = FakeFoundry(lasna_lreact=10**19)
        real_create = f.create

        def create(rpc, contract, args, value_wei=0):
            if "Reactive" in contract:
                f.n["lasna"] += 1  # another Lasna transaction slipped in between prediction and deployment
            return real_create(rpc, contract, args, value_wei)

        f.create = create
        with self.assertRaises(DeployError):
            deploy(f, self.tmp.name)
        f.create = real_create
        d, _ = deploy(f, self.tmp.name)
        dest = d.sides["base-sepolia"]
        self.assertEqual({r["key"] for r in dest.data["retired"]}, {"pool", "registry"})
        self.assertEqual(dest.contracts["pool"]["args"][1], d.sides["lasna"].contracts["reactive"]["address"])

    def test_registry_with_other_v1_hash_is_an_error(self):
        f = FakeFoundry(lasna_lreact=10**19)
        deploy(f, self.tmp.name)
        f.hashes[1] = "0x" + "00" * 32
        with self.assertRaises(DeployError):
            deploy(f, self.tmp.name)


if __name__ == "__main__":
    unittest.main()
