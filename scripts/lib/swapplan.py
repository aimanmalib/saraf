"""The demo's swap schedule as data, and an offline dry run of it through the reference model (no network).

config `demo.phases` lists phases (calm, toxic, …); each phase is `swaps` trades of `size_ppm` millionths of the input
reserve, `gap_s` seconds apart, either alternating direction ("alternate": two-sided flow) or all one way ("same":
a one-sided run, whose direction flips every cycle so the price does not drift away). The phase list repeats
`demo.cycles` times. `rehearse()` pushes that schedule through the Python reference of what SarafReactive does on
chain (features → integer MLP → hysteresis), so a test can show before deploying that the live demo reaches at least
two fee tiers and enough fee callbacks.
"""

from model import mlp
from model.features import FeatureState, Spec
from model.policy import Hysteresis

PPM = 1_000_000
BPS = 10_000


def schedule(cfg, cycles=None):
    """[{"phase", "cycle", "zero_for_one", "size_ppm", "gap_s"}, …] for the whole demo."""
    d = cfg["demo"]
    out, flip = [], False
    for cycle in range(d["cycles"] if cycles is None else cycles):
        for ph in d["phases"]:
            if ph["direction"] not in ("alternate", "same"):
                raise ValueError(f"phase {ph['name']}: direction must be alternate or same")
            for _ in range(ph["swaps"]):
                if ph["direction"] == "alternate":
                    flip = not flip
                    zfo = flip
                else:
                    zfo = cycle % 2 == 0
                out.append({"phase": ph["name"], "cycle": cycle, "zero_for_one": zfo, "size_ppm": ph["size_ppm"],
                            "gap_s": ph["gap_s"]})
    return out


def amount_in(step, reserve0, reserve1):
    return (reserve0 if step["zero_for_one"] else reserve1) * step["size_ppm"] // PPM


def amount_out(reserve_in, reserve_out, amt, fee_bps):
    """SarafPool.getAmountOut (V2 formula, integer)."""
    with_fee = amt * (BPS - fee_bps)
    return with_fee * reserve_out // (reserve_in * BPS + with_fee)


def apply_swap(r0, r1, zfo, amt, fee_bps):
    """Reserves after the swap, as SarafPool stores them and SwapObserved reports them."""
    if zfo:
        return r0 + amt, r1 - amount_out(r0, r1, amt, fee_bps)
    return r0 - amount_out(r1, r0, amt, fee_bps), r1 + amt


def rehearse(cfg, model, steps, start_ts=0, switch_at=None, next_model=None):
    """Runs `steps` through the reference model from a fresh pool and a fresh reactive contract; from step index
    `switch_at` on, `next_model` decides (the live model switch keeps the feature state and the pool's tier).

    Assumes each fee callback lands before the next swap (the pool's fee only nudges reserves, not the features'
    sign). Returns one row per swap: phase, tier picked, callback tier (or None), and the feature vector."""
    pool, fees = cfg["pool"], [t["fee_bps"] for t in cfg["fees"]["tiers"]]
    r0, r1 = int(pool["initial_reserve0"]), int(pool["initial_reserve1"])
    state = FeatureState(Spec(cfg))
    hyst = Hysteresis(cfg["fees"]["initial_tier"], cfg["hysteresis"]["confirm_events"])
    ts, rows = start_ts, []
    for i, st in enumerate(steps):
        if i == switch_at and next_model:
            model = next_model
        amt = amount_in(st, r0, r1)
        r0, r1 = apply_swap(r0, r1, st["zero_for_one"], amt, fees[hyst.tier])
        ts += st["gap_s"]
        x = state.update((r0, r1, amt, st["zero_for_one"], ts))
        _, tier = mlp.infer_int(model["layers"], model["frac_bits"], model["params"], x)
        rows.append({"phase": st["phase"], "tier": tier, "callback": hyst.observe(tier), "features": x})
    return rows


def outline(rows):
    """Counts the checks care about: distinct tiers picked and fee callbacks fired."""
    return {"swaps": len(rows), "tiers": sorted({r["tier"] for r in rows}),
            "callbacks": [r["callback"] for r in rows if r["callback"] is not None]}
