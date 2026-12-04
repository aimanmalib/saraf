"""The demo schedule, rehearsed through the reference model before any deployment: it must reach the tiers and the
number of fee callbacks config `measure` asks of the live run, with model v1 and across the switch to v2."""
import json
import unittest

from tests.fakes import ROOT

from common import load_config, load_model
from measure import switch_index
from swapplan import amount_out, apply_swap, outline, rehearse, schedule
from demo import demo_steps


class Schedule(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.steps = schedule(self.cfg)

    def test_shape_follows_config(self):
        d = self.cfg["demo"]
        self.assertEqual(len(self.steps), d["cycles"] * sum(p["swaps"] for p in d["phases"]))
        for ph in d["phases"]:
            dirs = [s["zero_for_one"] for s in self.steps if s["phase"] == ph["name"] and s["cycle"] == 0]
            self.assertEqual(len(set(dirs)), 2 if ph["direction"] == "alternate" else 1)

    def test_one_way_runs_flip_each_cycle(self):
        same = [p["name"] for p in self.cfg["demo"]["phases"] if p["direction"] == "same"]
        firsts = [next(s["zero_for_one"] for s in self.steps if s["phase"] == same[0] and s["cycle"] == c)
                  for c in range(2)]
        self.assertNotEqual(firsts[0], firsts[1])

    def test_rehearsal_meets_the_live_targets_across_the_model_switch(self):
        m = self.cfg["measure"]
        at = switch_index(self.cfg, self.steps, self.cfg["demo"]["switch_after_cycle"])
        self.assertIsNotNone(at)
        rows = rehearse(self.cfg, load_model(self.cfg, "initial"), self.steps, switch_at=at,
                        next_model=load_model(self.cfg, "next"))
        o = outline(rows)
        self.assertGreaterEqual(len(o["callbacks"]), m["loops"])
        self.assertGreaterEqual(len(set(o["callbacks"])), m["min_distinct_tiers"])
        self.assertGreaterEqual(len(set(outline(rows[at:])["callbacks"])), 2, "model v2 must also move the fee")

    def test_short_demo_goes_calm_toxic_calm(self):
        rows = rehearse(self.cfg, load_model(self.cfg, "initial"), demo_steps(self.cfg))
        names = [t["name"] for t in self.cfg["fees"]["tiers"]]
        fired = [names[t] for t in outline(rows)["callbacks"]]
        self.assertEqual(fired[:2], ["calm", "toxic"])
        self.assertNotEqual(fired[-1], "toxic")

    def test_pool_math_matches_the_contract_formula(self):
        r0, r1, amt, fee = 10**23, 10**23, 10**21, 30
        self.assertEqual(amount_out(r0, r1, amt, fee), amt * 9970 * r1 // (r0 * 10000 + amt * 9970))
        n0, n1 = apply_swap(r0, r1, True, amt, fee)
        self.assertEqual((n0, n1), (r0 + amt, r1 - amount_out(r0, r1, amt, fee)))
        n0, n1 = apply_swap(r0, r1, False, amt, fee)
        self.assertEqual((n0, n1), (r0 - amount_out(r1, r0, amt, fee), r1 + amt))


class ModelV2(unittest.TestCase):
    """config/model-v2.json is what the demo publishes; its hash and shape are checked without retraining."""

    def test_v2_hash_shape_and_honest_label(self):
        from model.fixed import canonical_bytes, weights_sha256

        cfg, v1 = load_config(), load_model(load_config(), "initial")
        v2 = json.loads((ROOT / "config" / "model-v2.json").read_text())
        self.assertEqual(v2["version"], v1["version"] + 1)
        self.assertEqual((v2["layers"], v2["frac_bits"]), (v1["layers"], v1["frac_bits"]))
        self.assertEqual(v2["sha256"], weights_sha256(v2["layers"], v2["frac_bits"], v2["params"]))
        self.assertEqual(v2["canonical_hex"], "0x" + canonical_bytes(v2["layers"], v2["frac_bits"], v2["params"]).hex())
        self.assertNotEqual(v2["sha256"], v1["sha256"])
        self.assertEqual(v2["data"], "synthetic")
        self.assertEqual(v2["train_seed"], cfg["model"]["v2"]["train_seed"])
        self.assertIn("accuracy_int", v2["evaluation"])

    def test_v2_overrides_seed_and_training_only(self):
        from model.v2 import v2_config

        cfg = load_config()
        c2 = v2_config(cfg)
        over = cfg["model"]["v2"]
        self.assertEqual(c2["model"]["train_seed"], over["train_seed"])
        self.assertEqual(c2["model"]["training"]["epochs"], over["epochs"])
        for key in ("layers", "frac_bits", "sim_seed"):
            self.assertEqual(c2["model"][key], cfg["model"][key])
        self.assertEqual(c2["simulator"], cfg["simulator"])


if __name__ == "__main__":
    unittest.main()
