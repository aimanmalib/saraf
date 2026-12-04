"""Model version 2: the demo's on-chain model update (ModelRegistry.publish → SarafReactive hot-swaps its weights).

    python3 -m model.v2            # writes config/model-v2.json
    python3 -m model.v2 --check    # recomputes it and fails if the written file differs

Same architecture, features and SYNTHETIC data as version 1 (model.build); retrained with the overrides in config
`model.v2` (another seed, more epochs). Its held-out evaluation on the same synthetic test set is stored next to the
weights, so the switch is a measured change, not a blind one.
"""
import argparse
import copy
import json
import sys

from . import data, evidence
from .build import model_doc, train_model
from .fixed import ROOT, load_config

OUT = ROOT / "config" / "model-v2.json"


def v2_config(cfg):
    """config with `model.v2` applied: `train_seed` replaces model.train_seed, the rest overrides model.training."""
    out = copy.deepcopy(cfg)
    over = {k: v for k, v in cfg["model"]["v2"].items() if not k.startswith("_")}
    out["model"]["train_seed"] = over.pop("train_seed")
    out["model"]["training"].update(over)
    return out


def build(cfg):
    c2 = v2_config(cfg)
    xs, ys = data.dataset(c2, "train")
    tx, ty = data.dataset(c2, "test")
    net, params = train_model(c2, xs, ys)
    doc = model_doc(c2, params, version=2)
    doc["_about"] = ("Model version 2, published on chain by the demo to show a live model update. Trained on the same "
                     "SYNTHETIC data as version 1 with config model.v2; regenerate with python3 -m model.v2.")
    doc["training"] = c2["model"]["training"]
    ev = evidence.evaluate(c2, net, doc, tx, ty)
    doc["evaluation"] = {k: ev[k] for k in ("accuracy_int", "majority_class_baseline", "per_class", "confusion")}
    return json.dumps(doc, indent=1) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="fail if config/model-v2.json differs")
    a = ap.parse_args(argv)
    text = build(load_config())
    if a.check:
        if not OUT.exists() or OUT.read_text() != text:
            print(f"stale: {OUT.relative_to(ROOT)}", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
