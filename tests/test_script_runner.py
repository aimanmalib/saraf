"""The live runner on fake chains: swaps paced, Lasna decisions and Base Sepolia callbacks matched, evidence summed,
live.md rendered, exit verdict. No network."""
import unittest

from tests.fakes import Clock, FakeNet

from common import load_config, load_model
from evidence import new, refresh, verdict
from report import render
from runner import Runner
from swapplan import schedule

ADDRS = {k: "0x" + c * 40 for k, c in (("token0", "1"), ("token1", "2"), ("pool", "3"), ("registry", "4"),
                                       ("reactive", "5"))}


def make(cfg, tiers, **kw):
    net, clock = FakeNet(cfg, ADDRS, tiers, **kw), Clock()
    r = Runner(net, cfg, net.base, net.lasna, "rpc", ADDRS, "0x" + "9" * 40, clock=clock, sleep=clock.sleep,
               log=lambda *_: None)
    r.start()
    return net, r


class RunnerOnFakeChains(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.cfg["measure"]["callback_timeout_s"] = 5
        self.cfg["measure"]["model_switch_timeout_s"] = 5
        self.steps = schedule(self.cfg, cycles=2)

    def test_every_swap_decided_every_change_called_back(self):
        net, r = make(self.cfg, [0, 0, 0, 2, 2, 1, 1])
        left = r.run(self.steps)
        self.assertEqual(left, [])
        s = refresh({}, r.col.records, self.cfg)["summary"]
        self.assertEqual(s["swaps"], len(self.steps))
        self.assertEqual(s["decisions"], len(self.steps))
        self.assertEqual(s["fee_loops"], s["fee_loops_complete"])
        self.assertGreaterEqual(s["fee_loops_complete"], 3)
        self.assertEqual(s["fee_tiers_applied"], [0, 1, 2])
        for rec in r.col.records:  # three hashes per full loop, each a different transaction
            if "callback" in rec:
                self.assertEqual(len({rec["origin"]["tx"], rec["rvm"]["tx"], rec["callback"]["tx"]}), 3)
                self.assertEqual(rec["callback"]["decision"], rec["request"]["decision"])

    def test_model_switch_is_one_full_loop_before_the_swaps_it_governs(self):
        net, r = make(self.cfg, [0, 0, 2, 2])
        nxt = load_model(self.cfg, "next")
        r.run(self.steps, switch_at=3, next_model=nxt)
        sent = [sig.split("(")[0] for _, sig, _ in net.sent if sig and not sig.startswith("approve")]
        self.assertEqual(sent[3], "publish")
        model = [rec for rec in r.col.records if rec["kind"] == "model"]
        self.assertEqual(len(model), 1)
        self.assertEqual((model[0]["rvm"]["event"], model[0]["callback"]["version"]), ("switched", 2))
        s = refresh({}, r.col.records, self.cfg)["summary"]
        self.assertEqual(s["model_switches_complete"], 1)
        self.assertEqual(verdict(dict(s, fee_loops_complete=99), self.cfg, True), [])

    def test_swaps_keep_the_schedule_pace(self):
        net, r = make(self.cfg, [0])
        r.run(self.steps[:4])
        sends = [rec["sent_ms"] for rec in r.col.records]
        for (a, b), st in zip(zip(sends, sends[1:]), self.steps):
            self.assertGreaterEqual(b - a, st["gap_s"] * 1000)
            self.assertLess(b - a, st["gap_s"] * 1000 + 2000)

    def test_lost_callbacks_are_reported_not_hidden(self):
        net, r = make(self.cfg, [0, 0, 2, 2], drop_callbacks=True)
        left = r.run(self.steps)
        self.assertTrue(left)
        ev = refresh(new(self.cfg, ADDRS, [load_model(self.cfg, "initial")], None), r.col.records, self.cfg)
        self.assertEqual(ev["summary"]["fee_loops_complete"], 0)
        short = verdict(ev["summary"], self.cfg, want_switch=True)
        self.assertEqual(len(short), 3)
        md = render(ev, self.cfg)
        self.assertIn("incomplete (seen: origin, rvm)", md)
        self.assertNotIn("## Full loops: latency", md)

    def test_callback_seen_before_its_lagging_lasna_log_still_closes_the_loop(self):
        # live run 4 Dec: the Lasna RPC served FeeChangeRequested after Base Sepolia served the callback
        net, r = make(self.cfg, [0, 0, 2, 2, 1, 1], lasna_lag=4)
        left = r.run(self.steps, switch_at=3, next_model=load_model(self.cfg, "next"))
        self.assertEqual(left, [])
        s = refresh({}, r.col.records, self.cfg)["summary"]
        self.assertGreaterEqual(s["fee_loops_complete"], 3)
        self.assertEqual(s["fee_loops"], s["fee_loops_complete"])
        early = [rec for rec in r.col.records if rec.get("rvm", {}).get("rpc_late_ms")]
        self.assertTrue(early)
        self.assertIn("model", {rec["kind"] for rec in early})  # ModelActivated matched before ModelSwitched
        for rec in early:  # never observed before its cause on the wall clock
            self.assertGreaterEqual(rec["callback"]["seen_ms"], rec["rvm"]["seen_ms"])
            if rec["kind"] == "swap":
                self.assertEqual(rec["callback"]["decision"], rec["request"]["decision"])
        s = refresh({}, r.col.records, self.cfg)["summary"]
        self.assertGreaterEqual(s["wall_ms"]["rvm_to_callback"]["min"], 0)

    def test_settle_fixes_saved_records_once(self):
        from collect import settle
        rec = {"rvm": {"seen_ms": 100}, "request": {"seen_ms": 120}, "callback": {"seen_ms": 90}}
        settle(settle(rec))
        self.assertEqual(rec, {"rvm": {"seen_ms": 90, "rpc_late_ms": 10}, "request": {"seen_ms": 90, "rpc_late_ms": 30},
                               "callback": {"seen_ms": 90}})

    def test_report_quotes_every_hash_of_every_loop(self):
        net, r = make(self.cfg, [0, 0, 2, 2])
        models = [load_model(self.cfg, "initial"), load_model(self.cfg, "next")]
        r.run(self.steps, switch_at=5, next_model=models[1])
        ev = refresh(new(self.cfg, ADDRS, models, 5), r.col.records, self.cfg)
        md = render(ev, self.cfg)
        for rec in r.col.records:
            if "callback" in rec:
                for leg in ("origin", "rvm", "callback"):
                    self.assertIn(rec[leg]["tx"], md)
        self.assertIn("model v2", md)
        self.assertIn("synthetic", md)
        self.assertIn("| Full loop: origin tx → callback |", md)


if __name__ == "__main__":
    unittest.main()
