#!/usr/bin/env python3
"""A short narrated run on the live deployment, for a first look and the video: one calm → toxic → calm cycle, and
with --switch the next model is published first, so the swaps are decided by it. Prints every decision the reactive
contract makes on Lasna and every callback it lands on Base Sepolia; writes no evidence (scripts/measure.py does)."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))

from common import load_model  # noqa: E402
from swapplan import schedule  # noqa: E402


def demo_steps(cfg):
    """One full cycle of the configured phases, then the first phase again (back to calm)."""
    steps = schedule(cfg, cycles=1)
    first = cfg["demo"]["phases"][0]["name"]
    return steps + [dict(st, cycle=1) for st in steps if st["phase"] == first]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--switch", action="store_true", help="publish the next model before the swaps")
    a = ap.parse_args(argv)
    from live import connect

    cfg, runner = connect()
    runner.start()
    left = runner.run(demo_steps(cfg), switch_at=0 if a.switch else None, next_model=load_model(cfg, "next"))
    fired = sum(1 for r in runner.col.records if "callback" in r)
    print(f"demo: {fired} callbacks landed; {len(left)} records still pending")
    return 0 if fired and not left else 1


if __name__ == "__main__":
    raise SystemExit(main())
