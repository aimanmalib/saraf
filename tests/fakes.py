"""Offline stand-ins for the chains and Foundry, shared by the script tests. No network, no key."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
sys.path.insert(0, str(ROOT / "scripts"))

EVENTS = json.loads((ROOT / "tests" / "fixtures" / "events.json").read_text())


def word(v):
    return "0x" + (v[2:].rjust(64, "0") if isinstance(v, str) else format(v, "064x"))


class FakeChain:
    """watch.Chain look-alike: a block per `tip()` read, timestamps 2 s apart, logs added by the test."""

    def __init__(self, name, ts0=1000):
        self.chain = {"name": name, "get_logs_max_blocks": 5}
        self.block, self.ts0, self.logs_ = 10, ts0, []
        self.lag = 0  # blocks before an added log becomes readable (a lagging public RPC)

    def tip(self):
        self.block += 1
        return self.block

    def block_ts(self, n):
        return self.ts0 + 2 * n

    def add(self, address, topics, data, tx):
        self.logs_.append({"address": address, "topics": topics, "data": data, "transactionHash": tx,
                           "blockNumber": hex(self.block + 1 + self.lag), "logIndex": hex(len(self.logs_))})

    def logs(self, address, topics, first, last):
        def match(lg):
            if lg["address"] != address or not first <= int(lg["blockNumber"], 16) <= last:
                return False
            return all(t is None or (lg["topics"][i] in t if isinstance(t, list) else lg["topics"][i] == t)
                       for i, t in enumerate(topics))
        return [lg for lg in self.logs_ if match(lg)]


class FakeNet:
    """Foundry look-alike for the runner. Every swap is decided on Lasna (tier from `tiers`); a tier differing from
    the last applied one, picked twice in a row, requests a fee change that lands on Base Sepolia. A publish is
    switched on Lasna and activated on Base Sepolia."""

    def __init__(self, cfg, addrs, tiers, drop_callbacks=False, lasna_lag=0):
        self.cfg, self.a, self.tiers, self.drop = cfg, addrs, list(tiers), drop_callbacks
        self.base, self.lasna = FakeChain("Base Sepolia"), FakeChain("Lasna", ts0=999)
        self.lasna.lag = lasna_lag
        self.n, self.swaps, self.decision, self.applied, self.cand = 0, 0, 0, cfg["fees"]["initial_tier"], None
        self.t = {k: v.lower() for k, v in cfg["topics"].items()}
        self.sent = []

    def topic(self, prefix):
        return next(v for k, v in self.t.items() if k.startswith(prefix + "("))

    def call(self, rpc, to, sig, *args):
        return str(2**256 - 1) if sig.startswith("allowance") else str(10**23)

    def send(self, rpc, to, sig=None, args=(), value_wei=0):
        return self.send_receipt(rpc, to, sig, args, value_wei)["transactionHash"]

    def send_receipt(self, rpc, to, sig=None, args=(), value_wei=0):
        self.n += 1
        tx = "0x" + format(self.n, "064x")
        self.sent.append((to, sig, list(args)))
        if sig and sig.startswith("swap"):
            self._react_swap(tx)
        elif sig and sig.startswith("publish"):
            self._react_publish(tx)
        return {"transactionHash": tx, "blockNumber": hex(self.base.block), "status": "0x1", "logs": []}

    def _react_swap(self, tx):
        self.swaps += 1
        tier = self.tiers[(self.swaps - 1) % len(self.tiers)]
        rtx = "0x" + format(10**6 + self.n, "064x")
        data = "0x" + EVENTS["decision_data"][2:].replace("0" * 63 + "2" + "11" * 32,
                                                          "0" * 63 + str(tier) + "11" * 32, 1)
        self.lasna.add(self.a["reactive"], [self.topic("Decision"), word(tx), word(self.swaps)], data, rtx)
        if tier != self.applied and tier == self.cand:
            self.lasna.add(self.a["reactive"], [self.topic("FeeChangeRequested"), word(tx), word(self.swaps)],
                           word(tier), rtx)
            self.applied, self.cand = tier, None
            if not self.drop:
                self.base.add(self.a["pool"], [self.topic("FeeTierChanged"), word(tier)],
                              "0x" + format(30, "064x") + format(self.swaps, "064x"), "0x" + format(2 * 10**6 + self.n, "064x"))
        else:
            self.cand = tier if tier != self.applied else None

    def _react_publish(self, tx):
        rtx = "0x" + format(3 * 10**6 + self.n, "064x")
        self.lasna.add(self.a["reactive"], [self.topic("ModelSwitched"), word(2), word(tx)], EVENTS["switched_data"], rtx)
        self.base.add(self.a["registry"], [self.topic("ModelActivated"), word(2)], EVENTS["activated_data"],
                      "0x" + format(4 * 10**6 + self.n, "064x"))


class Clock:
    """Fake wall clock in ms that `sleep` advances."""

    def __init__(self):
        self.ms = 1_000_000

    def __call__(self):
        self.ms += 50
        return self.ms

    def sleep(self, s):
        self.ms += int(s * 1000)
