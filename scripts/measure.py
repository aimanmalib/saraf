#!/usr/bin/env python3
"""Runs the live demo schedule (config `demo`: calm and toxic phases, `cycles` times, model v2 published after
`switch_after_cycle` cycles) and writes docs/evidence/live.json after every swap, then docs/evidence/live.md.
`--report` only re-renders the Markdown from live.json (no network)."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))

from common import ROOT, load_config, load_model, write_json  # noqa: E402
from evidence import new, refresh, verdict  # noqa: E402
from collect import settle  # noqa: E402
from report import render  # noqa: E402
from swapplan import schedule  # noqa: E402


def save(evidence, cfg, records):
    m = cfg["measure"]
    refresh(evidence, records, cfg)
    write_json(ROOT / m["evidence_json"], evidence)
    (ROOT / m["evidence_md"]).write_text(render(evidence, cfg), encoding="utf-8")


def switch_index(cfg, steps, after_cycle):
    """Index of the first swap of cycle `after_cycle` (None = no switch)."""
    if after_cycle is None or after_cycle >= cfg["demo"]["cycles"]:
        return None
    return next(i for i, st in enumerate(steps) if st["cycle"] == after_cycle)


def main(argv=None):
    cfg = load_config()
    d = cfg["demo"]
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--report", action="store_true", help="re-render live.md from live.json; no network")
    ap.add_argument("--no-switch", action="store_true", help="do not publish the next model")
    a = ap.parse_args(argv)
    json_path, md_path = ROOT / cfg["measure"]["evidence_json"], ROOT / cfg["measure"]["evidence_md"]
    if a.report:
        ev = json.loads(json_path.read_text(encoding="utf-8"))
        save(ev, cfg, [settle(r) for r in ev["records"]])
        print(f"measure: rendered {md_path.relative_to(ROOT)}")
        return 0
    from live import connect

    cfg, runner = connect()
    steps = schedule(cfg)
    at = None if a.no_switch else switch_index(cfg, steps, d["switch_after_cycle"])
    models = [load_model(cfg, "initial"), load_model(cfg, "next")]
    ev = new(cfg, runner.a, models, at)
    runner.start()
    runner.run(steps, switch_at=at, next_model=models[1], on_step=lambda recs: save(ev, cfg, recs))
    save(ev, cfg, runner.col.records)
    short = verdict(ev["summary"], cfg, at is not None)
    print(f"measure: {'OK' if not short else 'SHORT: ' + '; '.join(short)}; {md_path.relative_to(ROOT)}")
    return 1 if short else 0


if __name__ == "__main__":
    raise SystemExit(main())
