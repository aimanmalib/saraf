"""README generated regions: rendered from evidence-shaped fixtures (not the live numbers), region filling, and the
repo's README in sync with its evidence (the same check `scripts/readme.py --check` runs)."""
import copy
import json
import unittest

import tests.fakes  # noqa: F401  (puts scripts/ and scripts/lib on sys.path)

import readme
import realdata
from common import ROOT, load_config
from readmeblocks import MissingRegion, fill, render

H = ["0x" + c * 64 for c in "abcdef"]
REAL_LOGS = json.loads((ROOT / "tests" / "fixtures" / "real_logs.json").read_text())


def real_fixture():
    """Replay evidence from the 60-log fixture with a short horizon (not the repo's real.json)."""
    cfg = load_config()
    cfg["real_replay"]["horizon_swaps"] = 3
    events, skipped = realdata.swap_events(REAL_LOGS, cfg["real_replay"]["topics"])
    models = [("v1", json.loads((ROOT / cfg["demo"]["models"]["initial"]).read_text()))]
    return realdata.evaluate(cfg, models, events, skipped)
STAT = {"n": 3, "min": 1000, "max": 9000, "p50": 4000, "p95": 9000}


def fixture():
    loops = [
        {"kind": "fee", "origin_tx": H[0], "rvm_tx": H[1], "callback_tx": H[2], "tier": 1, "fee_bps": 30},
        {"kind": "model", "origin_tx": H[3], "rvm_tx": H[4], "callback_tx": H[5], "version": 7, "sha256": "0x77"},
    ]
    summary = {
        "swaps": 9, "decisions": 8, "tiers_picked": [0, 2], "fee_loops": 3, "fee_loops_complete": 2,
        "fee_tiers_applied": [1], "model_switches": 1, "model_switches_complete": 1, "models_seen": ["0x77", "0x66"],
        "block_ms": {n: dict(STAT) for n in ("origin_to_rvm", "rvm_to_callback", "origin_to_callback")},
        "wall_ms": {n: dict(STAT) for n in ("send_to_origin", "origin_to_rvm", "rvm_to_callback", "send_to_callback")},
    }
    live = {"loops": loops, "summary": summary,
            "models": [{"version": 6, "sha256": "0x66"}, {"version": 7, "sha256": "0x77"}]}
    row = {"lp_vs_hold_bps": 1.234, "noise_fee_bps_paid": 12.0, "noise_volume_per_episode": 1234.5}
    model = {
        "accuracy_int": 0.5, "majority_class_baseline": 0.25, "float_int_argmax_agreement": 1.0,
        "dataset": {"train_rows": 10, "train_episodes": 2, "test_rows": 5, "test_episodes": 1},
        "per_class": {"calm": {}, "normal": {}, "toxic": {}},
        "backtest": {"static_x": row, "neural": dict(row, lp_vs_hold_bps=5.0)},
    }
    dep = {"address": "0x" + "1" * 40, "verified": True, "source": "https://src.example/1"}
    base = {"contracts": {k: dict(dep) for k in ("pool", "registry", "token0", "token1")}}
    return {"live": live, "model": model, "parity": {"count": 13, "streams": [1, 2]}, "real": real_fixture(),
            "deployments": {"base-sepolia": base, "lasna": {"contracts": {"reactive": dict(dep, verified=False)}}}}


class Render(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.blocks = {k: "\n".join(v) for k, v in render(fixture(), self.cfg).items()}

    def test_judges_link_the_first_fee_loop_and_model_switch(self):
        j = self.blocks["judges"]
        fee, model = j.index("One fee loop"), j.index("One model switch")
        for h in H[:3]:
            self.assertIn(h, j[fee:model])
        for h in H[3:]:
            self.assertIn(h, j[model:])
        self.assertIn(self.cfg["chains"]["lasna"]["explorer_tx"] + H[1], j)
        self.assertIn("8 of 9 swaps", j)
        self.assertIn("2 of 3 fee changes", j)
        self.assertIn("4.0 s by Base Sepolia block timestamps", j)
        self.assertIn("weights v7", j)

    def test_tiers_and_versions_are_named_from_config_and_hashes(self):
        names = [t["name"] for t in self.cfg["fees"]["tiers"]]
        m = self.blocks["measured"]
        self.assertIn(f"tiers picked: **{names[0]}, {names[2]}**", m)
        self.assertIn(f"tiers applied: **{names[1]}**", m)
        self.assertIn("**v6, v7**", m)
        self.assertIn(f"{names[1]} (30 bps)", self.blocks["judges"])

    def test_contracts_table_has_every_configured_contract(self):
        c = self.blocks["contracts"]
        for entry in self.cfg["readme"]["contracts"]:
            self.assertIn(f"[{entry['name']}]({entry['source']})", c)
        self.assertEqual(c.count("[unverified]"), 1)

    def test_model_block_says_synthetic_and_counts_parity(self):
        m = self.blocks["model"]
        self.assertIn("**synthetic**", m)
        self.assertIn("13 of 13 vectors, 2 swap streams", m)
        self.assertIn("| **neural (Saraf)** | 5.00 |", m)
        self.assertIn("| `static_x` | 1.23 | 12.0 | 1,234 |", m)

    def test_real_block_says_not_retrained_and_links_the_page(self):
        r = self.blocks["real"]
        self.assertIn("the model is not retrained", r)
        self.assertIn(f"]({self.cfg['real_replay']['evidence_md']})", r)

    def test_tier_mismatch_between_evidence_and_config_fails(self):
        data = fixture()
        data["model"]["per_class"] = {"a": {}, "b": {}}
        with self.assertRaises(AssertionError):
            render(data, self.cfg)


class Fill(unittest.TestCase):
    def test_replaces_only_named_regions(self):
        text = "a\n<!-- saraf:x -->\nold\n<!-- /saraf:x -->\nb\n<!-- saraf:y -->\nkeep\n<!-- /saraf:y -->\n"
        out = fill(text, {"x": ["new", "lines"]})
        self.assertEqual(out, text.replace("old\n", "new\nlines\n"))
        self.assertEqual(fill(out, {"x": ["new", "lines"]}), out)

    def test_missing_region_is_an_error(self):
        with self.assertRaises(MissingRegion):
            fill("no markers\n", {"x": ["y"]})


class RepoReadme(unittest.TestCase):
    def test_readme_matches_evidence(self):
        said = []
        self.assertEqual(readme.main(["--check"], root=ROOT, out=said.append), 0, said)


if __name__ == "__main__":
    unittest.main()
