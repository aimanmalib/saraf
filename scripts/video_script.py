#!/usr/bin/env python3
"""Writes the demo film's script from video/storyboard.json: video/skrip.json and video/filem.json (inputs of the
shared video pipeline) and docs/hantar/SKRIP-VIDEO.md. Figures come from docs/evidence/ like BUIDL.md; the take
scene's events come from live.json. No network. `--check` writes nothing and exits 1 when the timing does not fit
or a generated file is out of date."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import ROOT, load_config  # noqa: E402
from filmdata import film_texts  # noqa: E402
from readme import gather  # noqa: E402
from report import fmt_ms  # noqa: E402
from subvalues import values  # noqa: E402
from videotext import check, filem, fill, markdown, skrip  # noqa: E402


def _dump(data):
    return json.dumps(data, indent=1, ensure_ascii=False) + "\n"


def build(cfg, root=ROOT):
    """{path: text} for every file this script owns, plus the storyboard's timing problems."""
    vc, data = cfg["video"], gather(cfg, root)
    board = json.loads((root / vc["storyboard"]).read_text(encoding="utf-8"))
    screen = film_texts(data["live"], cfg)
    take = json.loads(screen["take"])
    vals = dict(values(data, cfg), take_block=fmt_ms(take["block_s"] * 1000))
    filled = fill(board, vals)
    probs = check(filled, vc)
    sc = {s["id"]: s for s in filled["scenes"]}
    if "take" in sc and sc["take"]["to"] - sc["take"]["from"] < take["len"]:
        probs.append(f"the take scene is shorter than the replay window ({take['len']} s)")
    files = {root / vc["skrip"]: _dump(skrip(filled)), root / vc["filem"]: _dump(filem(filled, vc, screen)),
             root / vc["doc"]: markdown(filled)}
    return files, probs


def main(argv=None, root=ROOT, out=print):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="exit 1 if the timing does not fit or a file is stale")
    args = ap.parse_args(argv)
    cfg = load_config(root / "config" / "saraf.json")
    files, probs = build(cfg, root)
    for p in probs:
        out(f"timing: {p}")
    if args.check:
        stale = [p for p, text in files.items() if not p.exists() or p.read_text(encoding="utf-8") != text]
        for p in stale:
            out(f"stale: {p.relative_to(root)}; run python3 scripts/video_script.py")
        return 1 if stale or probs else 0
    if probs:
        return 1
    for p, text in files.items():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    out(f"video_script: wrote {len(files)} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
