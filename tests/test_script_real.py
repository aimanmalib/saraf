"""Read-only replay of real swaps (scripts/replay_real.py, ADR 0013): log pairing, fee latency by block, markout
signs, the per-group fee, byte-identical reruns from the cache and the evidence in the repo matching its cache shape.
No network: tests/fixtures/real_logs.json holds 60 public USDC/WETH Uniswap V2 logs and the RPC is a fake."""
import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import tests.fakes  # noqa: F401  (puts scripts/ and scripts/lib on sys.path)

import realdata
import replay_real
from common import ROOT, load_config
from realreport import facts

LOGS = json.loads((ROOT / "tests" / "fixtures" / "real_logs.json").read_text())


def blocks(logs):
    return [int(x["blockNumber"], 16) for x in logs]


def small_cfg():
    cfg = load_config()
    rr = cfg["real_replay"]
    rr["from_block"], rr["to_block"] = min(blocks(LOGS)), max(blocks(LOGS))
    rr["chunk_blocks"] = (rr["to_block"] - rr["from_block"]) // 2 + 1  # two chunks
    rr["min_swaps"], rr["horizon_swaps"] = 10, 3
    return cfg


class FakeClient:
    def __init__(self, logs, stamps=True):
        self.logs, self.stamps, self.calls = logs, stamps, []

    def call(self, method, params=None):
        self.calls.append(method)
        if method == "eth_getBlockByNumber":
            return {"timestamp": hex(1_700_000_000 + int(params[0], 16))}
        q = params[0]
        lo, hi = int(q["fromBlock"], 16), int(q["toBlock"], 16)
        out = [copy.deepcopy(x) for x in self.logs if lo <= int(x["blockNumber"], 16) <= hi]
        for x in out if not self.stamps else []:
            del x["blockTimestamp"]
        return out


class Pairing(unittest.TestCase):
    def setUp(self):
        self.topics = load_config()["real_replay"]["topics"]

    def test_each_swap_takes_the_sync_just_before_it(self):
        events, skipped = realdata.swap_events(list(reversed(LOGS)), self.topics)
        swaps = sum(1 for x in LOGS if x["topics"][0] == self.topics["Swap(address,uint256,uint256,uint256,uint256,address)"])
        self.assertEqual(len(events) + sum(skipped.values()), swaps)
        self.assertEqual(blocks(LOGS)[0], events[0]["block"])
        self.assertTrue(all(e["r0"] > 0 and e["r1"] > 0 and e["amount_in"] > 0 for e in events))

    def test_swap_without_its_sync_is_skipped(self):
        swap_t = self.topics["Swap(address,uint256,uint256,uint256,uint256,address)"]
        only_swaps = [x for x in LOGS if x["topics"][0] == swap_t]
        events, skipped = realdata.swap_events(only_swaps, self.topics)
        self.assertEqual((len(events), skipped["no_sync"]), (0, len(only_swaps)))

    def test_tokens_in_on_both_sides_is_skipped(self):
        logs = copy.deepcopy(LOGS[:2])
        sync, swap = sorted(logs, key=lambda x: int(x["logIndex"], 16))
        swap["data"] = "0x" + "%064x" % 5 + "%064x" % 7 + swap["data"][2 + 128:]
        events, skipped = realdata.swap_events([sync, swap], self.topics)
        self.assertEqual((events, skipped["ambiguous"]), ([], 1))


def ev(block, zfo=True, r0=1000, r1=1000):
    return {"r0": r0, "r1": r1, "amount_in": 10, "zfo": zfo, "ts": block * 12, "block": block, "tx": "0x"}


class Decide(unittest.TestCase):
    def test_change_waits_for_confirmation_and_the_next_block(self):
        cfg = load_config()
        cfg["fees"]["initial_tier"], cfg["hysteresis"]["confirm_events"] = 1, 2
        picks = iter([2, 2, 2, 2])
        orig = realdata.infer_int
        realdata.infer_int = lambda *a: (None, next(picks))
        try:
            raw, applied = realdata.decide(cfg, {"layers": 0, "frac_bits": 0, "params": 0},
                                           [ev(1), ev(2), ev(2), ev(3)], latency_blocks=1)
        finally:
            realdata.infer_int = orig
        self.assertEqual(raw, [2, 2, 2, 2])
        # confirmed on the swap in block 2: the other swap in block 2 still pays the old fee
        self.assertEqual(applied, [1, 1, 1, 2])

    def test_markout_is_signed_in_the_traders_favour(self):
        up = [ev(1, True, 1000, 1000), ev(2, False, 1100, 1000)]
        rows = realdata.outcomes(up, 1, 0)
        self.assertAlmostEqual(rows[0][2], 1000.0)  # bought token1 before its price rose 10 %
        rows = realdata.outcomes([dict(up[0], zfo=False), up[1]], 1, 0)
        self.assertAlmostEqual(rows[0][2], -1000.0)

    def test_policy_splits_the_fee_by_informed_flow(self):
        rows = [(1.0, 50.0, 50.0), (3.0, 1.0, -1.0)]
        p = realdata.policy(rows, [100, 5], informed_bps=10)
        self.assertEqual((p["fee_informed_bps"], p["fee_other_bps"]), (100.0, 5.0))
        self.assertEqual(p["fee_bps"], 28.75)


class Script(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        (self.root / "config").mkdir()
        (self.root / "config" / "saraf.json").write_text(json.dumps(small_cfg()))
        for p in load_config()["demo"]["models"].values():
            shutil.copy(ROOT / p, self.root / p)
        self.out = []

    def run_(self, argv=(), client=None):
        return replay_real.main(list(argv), root=self.root, client=client, out=self.out.append)

    def test_rerun_from_cache_is_byte_identical_and_check_passes(self):
        client = FakeClient(LOGS)
        self.assertEqual(self.run_(client=client), 0)
        md = self.root / "docs" / "evidence" / "real.md"
        first = md.read_bytes()
        again = FakeClient(LOGS)
        self.assertEqual(self.run_(client=again), 0)
        self.assertEqual((md.read_bytes(), again.calls), (first, []))
        self.assertEqual(self.run_(["--check"]), 0)
        md.write_text(first.decode() + "edit\n")
        self.assertEqual(self.run_(["--check"]), 1)

    def test_check_without_cache_makes_no_request(self):
        self.assertEqual(self.run_(["--check"]), 2)
        self.assertIn("not cached", self.out[-1])

    def test_missing_block_time_is_read_once_per_block(self):
        client = FakeClient(LOGS, stamps=False)
        self.assertEqual(self.run_(client=client), 0)
        self.assertEqual(client.calls.count("eth_getBlockByNumber"), len(set(blocks(LOGS))))

    def test_too_few_swaps_is_an_error(self):
        cfg = json.loads((self.root / "config" / "saraf.json").read_text())
        cfg["real_replay"]["min_swaps"] = 10_000
        (self.root / "config" / "saraf.json").write_text(json.dumps(cfg))
        self.assertEqual(self.run_(client=FakeClient(LOGS)), 1)


class Repo(unittest.TestCase):
    def test_evidence_says_not_retrained_and_quotes_its_own_figures(self):
        cfg = load_config()
        real = json.loads((ROOT / cfg["real_replay"]["evidence_json"]).read_text())
        md = (ROOT / cfg["real_replay"]["evidence_md"]).read_text()
        self.assertGreaterEqual(real["swaps"], cfg["real_replay"]["min_swaps"])
        self.assertIn("NOT retrained", md)
        self.assertEqual([m["sha256"] for m in real["models"]],
                         [json.loads((ROOT / p).read_text())["sha256"] for p in cfg["demo"]["models"].values()])
        f = facts(real, cfg)
        readme = (ROOT / "README.md").read_text()
        for key in ("real_swaps", "real_fee", "real_informed_fee", "real_other_fee"):
            self.assertIn(f[key], readme)

    def test_verdict_follows_the_numbers(self):
        cfg = load_config()
        real = json.loads((ROOT / cfg["real_replay"]["evidence_json"]).read_text())
        label = "neural_" + real["models"][0]["label"]
        real["policies"][label].update(fee_informed_bps=90.0, fee_other_bps=5.0)
        self.assertEqual(facts(real, cfg)["real_separates"], "yes")
        real["policies"][label].update(fee_informed_bps=5.0, fee_other_bps=90.0)
        self.assertIn("does not carry over", facts(real, cfg)["real_verdict"])


if __name__ == "__main__":
    unittest.main()


class TestTestnetOnlyConfig(unittest.TestCase):
    """The replay reads mainnet logs by RPC only. It must not carry a mainnet chain id that a signing script could
    pick up: the repo's rule is that scripts/ and config/ name testnet chain ids only (ADR 0013)."""

    def test_no_chain_id_in_replay_config_or_evidence(self):
        self.assertNotIn("chain_id", load_config()["real_replay"])
        real = json.loads((ROOT / "docs" / "evidence" / "real.json").read_text())
        self.assertNotIn("chain_id", real["source"])
