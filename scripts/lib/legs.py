"""Latency arithmetic for measured loops (pure functions, no I/O).

A full loop has three on-chain points: the origin transaction on Base Sepolia (a swap that moved the model to a new
tier, or a model publish), the reactive transaction on Lasna (`Decision` + `FeeChangeRequested`, or `ModelSwitched`,
each carrying the origin tx hash) and the callback on Base Sepolia (`FeeTierChanged` or `ModelActivated`). Each
point has a block timestamp (the chain's own clock, whole seconds) and the wall-clock millisecond at which the
measuring script first saw it.
"""

import math

from collect import loop_complete

BLOCK_LEGS = (("origin_to_rvm", "origin", "rvm"), ("rvm_to_callback", "rvm", "callback"),
              ("origin_to_callback", "origin", "callback"))
WALL_LEGS = (("send_to_origin", "sent", "origin"), ("origin_to_rvm", "origin", "rvm"),
             ("rvm_to_callback", "rvm", "callback"), ("send_to_callback", "sent", "callback"))


def legs(rec):
    """{"block_ms": {...}, "wall_ms": {...}} for one complete loop record."""
    ts = {k: rec[k]["block_ts"] for k in ("origin", "rvm", "callback")}
    seen = {"sent": rec["sent_ms"], **{k: rec[k]["seen_ms"] for k in ("origin", "rvm", "callback")}}
    return {
        "block_ms": {name: (ts[b] - ts[a]) * 1000 for name, a, b in BLOCK_LEGS},
        "wall_ms": {name: seen[b] - seen[a] for name, a, b in WALL_LEGS},
    }


def percentile(values, p):
    """Nearest-rank percentile: the smallest value with at least p % of the values at or below it."""
    if not values:
        raise ValueError("no values")
    ordered = sorted(values)
    return ordered[max(1, math.ceil(p / 100 * len(ordered))) - 1]


def summary(values, percentiles):
    out = {"n": len(values), "min": min(values), "max": max(values)}
    out.update({f"p{p}": percentile(values, p) for p in percentiles})
    return out


def fee_loops(records):
    return [r for r in records if r["kind"] == "swap" and r.get("request", {}).get("event") == "requested"]


def summarise(records, percentiles):
    """Counts over every record, and per-leg statistics over the complete fee-change and model-switch loops."""
    swaps = [r for r in records if r["kind"] == "swap"]
    decided = [r for r in swaps if r.get("rvm", {}).get("event") == "decision"]
    loops = fee_loops(records)
    switches = [r for r in records if r["kind"] == "model"]
    done = [r for r in loops + switches if loop_complete(r)]
    stats = {
        "swaps": len(swaps),
        "decisions": len(decided),
        "tiers_picked": sorted({r["rvm"]["tier"] for r in decided}),
        "fee_loops": len(loops),
        "fee_loops_complete": sum(1 for r in loops if loop_complete(r)),
        "fee_tiers_applied": sorted({r["callback"]["tier"] for r in loops if loop_complete(r)}),
        "model_switches": len(switches),
        "model_switches_complete": sum(1 for r in switches if loop_complete(r)),
        "models_seen": sorted({r["rvm"]["model"] for r in decided}),
    }
    measured = [legs(r) for r in done]
    for clock, table in (("block_ms", BLOCK_LEGS), ("wall_ms", WALL_LEGS)):
        stats[clock] = {n: summary([d[clock][n] for d in measured], percentiles) for n, *_ in table} if measured else {}
    return stats
