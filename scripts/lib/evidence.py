"""The live evidence file: what measure.py writes after every swap and what decides its exit code (pure)."""

import time

from legs import summarise

MODEL_KEYS = ("version", "sha256", "train_seed", "data")


def model_card(model):
    return {k: model[k] for k in MODEL_KEYS if k in model}


def new(cfg, addresses, models, switch_at):
    return {"generated_at": "", "addresses": addresses, "models": [model_card(m) for m in models],
            "schedule": {"cycles": cfg["demo"]["cycles"], "phases": cfg["demo"]["phases"], "switch_at_swap": switch_at},
            "records": []}


def refresh(evidence, records, cfg, clock=time.gmtime):
    evidence["records"] = records
    evidence["generated_at"] = time.strftime("%Y-%m-%d %H:%M:%S UTC", clock())
    evidence["summary"] = summarise(records, cfg["measure"]["percentiles"])
    return evidence


def verdict(summary, cfg, want_switch):
    """[] when the run meets config `measure` (loops, distinct applied tiers, model switch); else what is missing."""
    m, short = cfg["measure"], []
    if summary["fee_loops_complete"] < int(m["loops"]):
        short.append(f"{summary['fee_loops_complete']} complete fee loops < {m['loops']}")
    if len(summary["fee_tiers_applied"]) < int(m["min_distinct_tiers"]):
        short.append(f"{len(summary['fee_tiers_applied'])} distinct tiers applied < {m['min_distinct_tiers']}")
    if want_switch and summary["model_switches_complete"] < 1:
        short.append("model switch not confirmed on Base Sepolia")
    return short
