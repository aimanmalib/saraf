#!/usr/bin/env python3
"""Refreshes the generated regions of README.md (judges' path, contracts, measured loop, model results) from
deployments/, docs/evidence/ and config/saraf.json `readme`. No network. `--check` writes nothing and exits 1 when
README.md differs from what the evidence renders."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))

from common import ROOT, load_config, load_json  # noqa: E402
from readmeblocks import fill, render  # noqa: E402


def gather(cfg, root=ROOT):
    r = cfg["readme"]
    return {
        "live": load_json(root / r["live"]),
        "model": load_json(root / r["model"]),
        "parity": load_json(root / r["parity"]),
        "real": load_json(root / r["real"]),
        "deployments": {chain: load_json(root / p) for chain, p in r["deployments"].items()},
    }


def build(cfg, root=ROOT):
    path = root / cfg["readme"]["out"]
    return fill(path.read_text(encoding="utf-8"), render(gather(cfg, root), cfg))


def main(argv=None, root=ROOT, out=print):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="exit 1 if README.md is stale")
    args = ap.parse_args(argv)
    cfg = load_config(root / "config" / "saraf.json")
    path = root / cfg["readme"]["out"]
    text = build(cfg, root)
    if args.check:
        if path.read_text(encoding="utf-8") != text:
            out(f"stale: {cfg['readme']['out']} differs from the evidence; run python3 scripts/readme.py")
            return 1
        out(f"readme: {cfg['readme']['out']} matches the evidence")
        return 0
    path.write_text(text, encoding="utf-8")
    out(f"readme: refreshed {cfg['readme']['out']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
