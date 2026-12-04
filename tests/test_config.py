"""Shape checks for config/saraf.json: every script and contract argument comes from this file."""
import json
import pathlib
import re
import unittest

CONFIG = pathlib.Path(__file__).resolve().parent.parent / "config" / "saraf.json"
ADDRESS = re.compile(r"^0x[0-9a-fA-F]{40}$")


class ConfigShape(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = json.loads(CONFIG.read_text())

    def test_testnets_only(self):
        ids = {c["chain_id"] for c in self.cfg["chains"].values()}
        self.assertEqual(ids, {84532, 5318007}, "Saraf runs on Base Sepolia + Reactive Lasna only")

    def test_addresses_are_hex(self):
        base = self.cfg["chains"]["base-sepolia"]
        for addr in (self.cfg["deployer"]["address"], base["callback_proxy"], base["lreact_faucet"],
                     self.cfg["chains"]["lasna"]["system_contract"]):
            self.assertRegex(addr, ADDRESS)

    def test_fee_tiers_ascending_and_bounded(self):
        fees = [t["fee_bps"] for t in self.cfg["fees"]["tiers"]]
        self.assertGreaterEqual(len(fees), 2)
        self.assertEqual(fees, sorted(set(fees)), "tiers must be strictly ascending")
        self.assertTrue(all(0 < f < 10_000 for f in fees))
        self.assertLessEqual(len(fees), 8, "SarafPool.MAX_TIERS")
        self.assertIn(self.cfg["fees"]["initial_tier"], range(len(fees)))

    def test_model_output_matches_tiers(self):
        layers = self.cfg["model"]["layers"]
        self.assertEqual(layers[-1], len(self.cfg["fees"]["tiers"]), "one output class per fee tier")
        self.assertTrue(all(isinstance(n, int) and n > 0 for n in layers))
        self.assertGreater(self.cfg["model"]["max_gas"], 0)
        params = sum(o * (i + 1) for i, o in zip(layers, layers[1:]))
        self.assertGreaterEqual(self.cfg["model"]["max_params"], params, "ModelRegistry must accept the model")

    def test_hysteresis_and_measure_positive(self):
        self.assertGreaterEqual(self.cfg["hysteresis"]["confirm_events"], 1)
        self.assertGreaterEqual(self.cfg["measure"]["loops"], 6)
        self.assertGreaterEqual(self.cfg["measure"]["min_distinct_tiers"], 2)

    def test_features_and_simulator_match_model(self):
        names = self.cfg["features"]["names"]
        self.assertEqual(len(names), self.cfg["model"]["layers"][0], "one input per feature")
        sim = self.cfg["simulator"]
        regimes = len(self.cfg["fees"]["tiers"])
        self.assertEqual(len(sim["regimes"]), regimes, "one simulator regime per fee tier")
        for key in ("mean_gap_s", "ext_sigma", "jump_prob", "arb_share", "noise_size", "next_regime"):
            self.assertEqual(len(sim[key]), regimes, key)
        self.assertGreaterEqual(self.cfg["model"]["parity_vectors"], 1000)


if __name__ == "__main__":
    unittest.main()
