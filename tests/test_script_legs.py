"""Latency statistics: nearest-rank percentiles, per-leg summaries over complete loops, and the p50/p95 rows that
live.md prints. Data is skewed on purpose (mean != p50 != p95) so an averaging or off-by-one percentile goes red."""
import unittest

import tests.fakes  # noqa: F401  (puts scripts/lib on sys.path)

from common import load_config
from evidence import refresh
from legs import percentile, summarise, summary
from report import render

FULL_S = [100, 2, 4, 1, 3]  # full-loop chain-clock seconds per loop, unsorted: p50 = 3, p95 = 100, mean = 22
SEND_MS = [1000, 20, 40, 10, 30]  # sent -> callback seen, wall-clock ms: p50 = 30, p95 = 1000, mean = 220


def loop(i, full_s, send_ms):
    base, sent = 10_000 + 1_000 * i, 5_000_000 + 10_000 * i
    hx = format(i, "x").rjust(64, "0")
    return {
        "kind": "swap", "phase": "calm", "sent_ms": sent,
        "origin": {"block": 100 + i, "block_ts": base, "seen_ms": sent + 5, "tx": "0x" + hx},
        "rvm": {"event": "decision", "tier": i % 3, "model": "ab" * 32, "logits": "[0, 0, 0]", "swap": i,
                "block_ts": base + 1, "seen_ms": sent + 8, "tx": "0x" + hx},
        "request": {"event": "requested", "tier": i % 3},
        "callback": {"tier": i % 3, "block_ts": base + full_s, "seen_ms": sent + send_ms, "tx": "0x" + hx},
    }


def records():
    recs = [loop(i, s, w) for i, (s, w) in enumerate(zip(FULL_S, SEND_MS))]
    recs.append({"kind": "swap", "phase": "calm", "sent_ms": 1, "origin": {"block": 1, "block_ts": 1, "seen_ms": 2,
                                                                           "tx": "0x" + "f" * 64},
                 "request": {"event": "requested", "tier": 1}})  # incomplete: no rvm/callback, must not count
    return recs


class Percentile(unittest.TestCase):
    def test_nearest_rank(self):
        v = [100, 2, 4, 1, 3]
        self.assertEqual(percentile(v, 50), 3)
        self.assertEqual(percentile(v, 95), 100)
        self.assertEqual(percentile(v, 0), 1)
        self.assertEqual(percentile(v, 100), 100)
        self.assertEqual(percentile(v, 40), 2)  # ceil(0.4 * 5) = rank 2, not 3
        self.assertEqual(percentile([7], 95), 7)
        with self.assertRaises(ValueError):
            percentile([], 50)

    def test_summary(self):
        self.assertEqual(summary([100, 2, 4, 1, 3], [50, 95]), {"n": 5, "min": 1, "max": 100, "p50": 3, "p95": 100})


class Summarise(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.cfg["measure"]["percentiles"] = [50, 95]

    def test_block_and_wall_legs(self):
        s = summarise(records(), [50, 95])
        self.assertEqual(s["fee_loops"], 6)
        self.assertEqual(s["fee_loops_complete"], 5)
        full = s["block_ms"]["origin_to_callback"]
        self.assertEqual(full, {"n": 5, "min": 1000, "max": 100_000, "p50": 3000, "p95": 100_000})
        self.assertEqual(s["block_ms"]["origin_to_rvm"]["p95"], 1000)
        self.assertEqual(s["block_ms"]["rvm_to_callback"], {"n": 5, "min": 0, "max": 99_000, "p50": 2000,
                                                            "p95": 99_000})
        self.assertEqual(s["wall_ms"]["send_to_callback"], {"n": 5, "min": 10, "max": 1000, "p50": 30, "p95": 1000})
        self.assertEqual(s["wall_ms"]["send_to_origin"]["p50"], 5)
        self.assertEqual(s["wall_ms"]["rvm_to_callback"]["p50"], 22)

    def test_refresh_and_render_print_p95(self):
        ev = refresh({"models": [], "records": []}, records(), self.cfg, clock=lambda: (2026, 12, 4, 0, 0, 0, 4, 338, 0))
        self.assertEqual(ev["summary"]["block_ms"]["origin_to_callback"]["p95"], 100_000)
        md = render(ev, self.cfg).splitlines()
        self.assertIn("| Leg | n | min | p50 | p95 | max |", md)
        self.assertIn("| Full loop: origin tx → callback | 5 | 1.0 s | 3.0 s | 100.0 s | 100.0 s |", md)
        self.assertIn("| Full loop: origin tx sent → callback seen | 5 | 10 ms | 30 ms | 1.0 s | 1.0 s |", md)

    def test_refresh_writes_flat_loop_index(self):
        recs = records()
        recs.append({"kind": "model", "version": 2, "sha256": "0x" + "c" * 64, "sent_ms": 1,
                     "origin": {"block": 50, "block_ts": 9, "seen_ms": 3, "tx": "0x" + "1" * 64},
                     "rvm": {"block_ts": 10, "seen_ms": 4, "tx": "0x" + "2" * 64},
                     "callback": {"block_ts": 12, "seen_ms": 6, "tx": "0x" + "3" * 64}})
        rows = refresh({"models": [], "records": []}, recs, self.cfg)["loops"]
        self.assertEqual([r["kind"] for r in rows], ["model"] + ["fee"] * 5)  # incomplete loop dropped, by block
        self.assertEqual(rows[0]["version"], 2)
        self.assertEqual(rows[0]["block_ms"]["origin_to_callback"], 3000)
        self.assertEqual(sorted(r["tier"] for r in rows[1:]), [0, 0, 1, 1, 2])
        self.assertEqual(rows[1]["wall_ms"]["send_to_callback"], 1000)
        self.assertEqual({k for k in rows[0] if k.endswith("_tx")}, {"origin_tx", "rvm_tx", "callback_tx"})


if __name__ == "__main__":
    unittest.main()
