"""Training is deterministic, quantisation error is bounded, the committed model beats baselines."""
import copy
import json
import unittest

from model import data, mlp
from model.build import EVIDENCE_JSON, PARITY, train_model
from model.fixed import MODEL, load_config


def small_cfg():
    cfg = copy.deepcopy(load_config())
    cfg["simulator"]["train_episodes"] = 3
    cfg["simulator"]["events_per_episode"] = 120
    cfg["model"]["training"]["epochs"] = 2
    return cfg


class Training(unittest.TestCase):
    def test_same_seed_same_weights(self):
        cfg = small_cfg()
        xs, ys = data.dataset(cfg, "train")
        self.assertEqual(train_model(cfg, xs, ys)[1], train_model(cfg, xs, ys)[1])

    def test_different_seed_different_weights(self):
        cfg = small_cfg()
        xs, ys = data.dataset(cfg, "train")
        other = copy.deepcopy(cfg)
        other["model"]["train_seed"] += 1
        self.assertNotEqual(train_model(cfg, xs, ys)[1], train_model(other, xs, ys)[1])

    def test_quantisation_error_bounded(self):
        cfg = small_cfg()
        xs, ys = data.dataset(cfg, "train")
        net, params = train_model(cfg, xs, ys)
        fb = cfg["model"]["frac_bits"]
        one = 1 << fb
        for x in xs[:300]:
            logits, _ = mlp.infer_int(cfg["model"]["layers"], fb, params, x)
            zf = mlp.forward(net, [v / one for v in x])[-1]
            self.assertLess(max(abs(a / one - b) for a, b in zip(logits, zf)), 0.01)

    def test_train_and_test_seeds_disjoint(self):
        cfg = load_config()
        self.assertFalse(set(data.seeds(cfg, "train")) & set(data.seeds(cfg, "test")))


class CommittedEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ev = json.loads(EVIDENCE_JSON.read_text())
        cls.model = json.loads(MODEL.read_text())

    def test_evidence_is_for_committed_model(self):
        self.assertEqual(self.ev["model_sha256"], self.model["sha256"])
        self.assertEqual(self.ev["dataset"]["data"], "synthetic")

    def test_model_beats_majority_class(self):
        self.assertGreater(self.ev["accuracy_int"], self.ev["majority_class_baseline"] + 0.1)

    def test_neural_fee_beats_static_default_for_lps(self):
        cfg = load_config()
        default = cfg["fees"]["tiers"][cfg["fees"]["initial_tier"]]
        static = self.ev["backtest"][f"static_{default['name']}_{default['fee_bps']}bps"]
        self.assertGreater(self.ev["backtest"]["neural"]["lp_vs_hold_bps"], static["lp_vs_hold_bps"])


class Parity(unittest.TestCase):
    def test_fixture_matches_reference_inference(self):
        fx = json.loads(PARITY.read_text())
        m = json.loads(MODEL.read_text())
        self.assertEqual(fx["model_sha256"], m["sha256"])
        self.assertGreaterEqual(fx["count"], 1000)
        n, k = fx["inputs"], fx["outputs"]
        for i in range(fx["count"]):
            logits, tier = mlp.infer_int(m["layers"], m["frac_bits"], m["params"], fx["x"][i * n : (i + 1) * n])
            self.assertEqual(logits, fx["logits"][i * k : (i + 1) * k])
            self.assertEqual(tier, fx["tier"][i])
        self.assertGreaterEqual(len(set(fx["tier"])), 2)


if __name__ == "__main__":
    unittest.main()
