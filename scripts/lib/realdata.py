"""Real swaps through the existing model (ADR 0013). Pure functions: Uniswap V2 logs in, evidence dict out.

A V2 pair emits Sync(reserve0, reserve1) and then Swap(...) in the same transaction, so each Swap is paired with
the Sync just before it: those are the reserves AFTER the swap, exactly what SarafPool's SwapObserved carries.
The events then go through model/features.py, the published integer weights and the same hysteresis the reactive
contract applies. Nothing is retrained and no weight changes. The network calls live in scripts/replay_real.py.
"""

from model.features import FeatureState, Spec
from model.mlp import infer_int
from model.policy import Hysteresis


def _word(data, i):
    return int(data[2 + 64 * i: 2 + 64 * (i + 1)], 16)


def _num(v):
    return int(v, 16) if isinstance(v, str) else int(v)


def swap_events(logs, topics):
    """(events, skipped). topics = config real_replay.topics; events in chain order."""
    sync_t, swap_t = (topics[k].lower() for k in sorted(topics, key=lambda k: not k.startswith("Sync")))
    order = sorted(logs, key=lambda x: (_num(x["blockNumber"]), _num(x["logIndex"])))
    events, skipped, prev = [], {"no_sync": 0, "ambiguous": 0}, None
    for log in order:
        t = log["topics"][0].lower()
        if t == sync_t:
            prev = log
            continue
        if t != swap_t:
            continue
        same_tx = prev is not None and prev["transactionHash"] == log["transactionHash"]
        if not same_tx or _num(prev["logIndex"]) != _num(log["logIndex"]) - 1:
            skipped["no_sync"] += 1
            continue
        a0_in, a1_in = _word(log["data"], 0), _word(log["data"], 1)
        r0, r1 = _word(prev["data"], 0), _word(prev["data"], 1)
        prev = None
        if (a0_in > 0) == (a1_in > 0) or not r0 or not r1:
            skipped["ambiguous"] += 1
            continue
        zfo = a0_in > 0
        events.append({"r0": r0, "r1": r1, "amount_in": a0_in if zfo else a1_in, "zfo": zfo,
                       "ts": _num(log["blockTimestamp"]), "block": _num(log["blockNumber"]),
                       "tx": log["transactionHash"]})
    return events, skipped


def decide(cfg, model, events, latency_blocks):
    """(raw, applied): the tier the network picks on each swap, and the tier in force when that swap arrives.

    A confirmed change made on a swap in block b is in force from block b + latency_blocks (the reactive round
    trip), so swaps later in the same block still pay the old fee."""
    state = FeatureState(Spec(cfg))
    hyst = Hysteresis(cfg["fees"]["initial_tier"], cfg["hysteresis"]["confirm_events"])
    raw, applied, pending, current = [], [], [], cfg["fees"]["initial_tier"]
    for e in events:
        while pending and pending[0][0] <= e["block"]:
            current = pending.pop(0)[1]
        applied.append(current)
        x = state.update((e["r0"], e["r1"], e["amount_in"], e["zfo"], e["ts"]))
        _, tier = infer_int(model["layers"], model["frac_bits"], model["params"], x)
        raw.append(tier)
        new = hyst.observe(tier)
        if new is not None:
            pending.append((e["block"] + latency_blocks, new))
    return raw, applied


def outcomes(events, horizon, token0_decimals):
    """Per swap with `horizon` later swaps: (notional in token0, |price move| bps, trader markout bps).

    Price = token1 in token0 (reserve0 / reserve1) after the swap. Markout = the move over the next `horizon`
    swaps in the trader's favour: positive means the trade was informed and the provider lost to it."""
    price = [e["r0"] / e["r1"] for e in events]
    scale = 10 ** token0_decimals
    rows = []
    for i in range(len(events) - horizon):
        e, move = events[i], (price[i + horizon] / price[i] - 1) * 10_000
        notional = (e["amount_in"] if e["zfo"] else e["amount_in"] * price[i]) / scale
        rows.append((notional, abs(move), move if e["zfo"] else -move))
    return rows


def _vw(rows, values):
    vol = sum(r[0] for r in rows)
    return sum(r[0] * v for r, v in zip(rows, values)) / vol if vol else 0.0


def by_tier(rows, tiers, names):
    out = []
    for t, name in enumerate(names):
        sel = [r for r, k in zip(rows, tiers) if k == t]
        moves = sorted(r[1] for r in sel)
        out.append({"tier": name, "swaps": len(sel), "share": round(len(sel) / len(rows), 4) if rows else 0.0,
                    "mean_abs_move_bps": round(sum(moves) / len(sel), 3) if sel else None,
                    "median_abs_move_bps": round(moves[len(moves) // 2], 3) if sel else None,
                    "vw_markout_bps": round(_vw(sel, [r[2] for r in sel]), 3) if sel else None})
    return out


def policy(rows, fees_bps, informed_bps):
    """Volume-weighted fee, provider result after informed flow (fee minus markout), and the fee each group paid."""
    informed = [(r, f) for r, f in zip(rows, fees_bps) if r[2] > informed_bps]
    other = [(r, f) for r, f in zip(rows, fees_bps) if r[2] <= informed_bps]
    fee = _vw(rows, fees_bps)

    def grp(pairs):
        return round(_vw([p[0] for p in pairs], [p[1] for p in pairs]), 3)

    return {"fee_bps": round(fee, 3), "lp_net_bps": round(fee - _vw(rows, [r[2] for r in rows]), 3),
            "fee_informed_bps": grp(informed), "fee_other_bps": grp(other)}


def evaluate(cfg, models, events, skipped):
    """models = [(label, model dict)]. Every figure real.md prints, rounded so reruns are byte-identical."""
    rr = cfg["real_replay"]
    names = [t["name"] for t in cfg["fees"]["tiers"]]
    fees = [t["fee_bps"] for t in cfg["fees"]["tiers"]]
    h, rows = rr["horizon_swaps"], outcomes(events, rr["horizon_swaps"], rr["token0"]["decimals"])
    n = len(rows)
    result = {
        "source": {k: rr[k] for k in ("chain", "chain_id", "pair", "pair_name", "pair_link", "from_block", "to_block")},
        "swaps": len(events), "evaluated_swaps": n, "skipped": skipped,
        "first_block": events[0]["block"] if events else None, "last_block": events[-1]["block"] if events else None,
        "seconds": events[-1]["ts"] - events[0]["ts"] if events else 0,
        "volume_token0": round(sum(r[0] for r in rows), 2),
        "vw_markout_bps": round(_vw(rows, [r[2] for r in rows]), 3),
        "settings": {"horizon_swaps": h, "latency_blocks": rr["latency_blocks"],
                     "informed_markout_bps": rr["informed_markout_bps"],
                     "confirm_events": cfg["hysteresis"]["confirm_events"], "initial_tier": names[cfg["fees"]["initial_tier"]]},
        "informed_share": round(sum(1 for r in rows if r[2] > rr["informed_markout_bps"]) / n, 4) if n else 0.0,
        "policies": {f"static_{nm}_{f}bps": policy(rows, [f] * n, rr["informed_markout_bps"]) for nm, f in zip(names, fees)},
        "models": [],
    }
    for label, model in models:
        raw, applied = decide(cfg, model, events, rr["latency_blocks"])
        changes = sum(1 for a, b in zip(applied, applied[1:]) if a != b)
        result["models"].append({"label": label, "version": model.get("version"), "sha256": model.get("sha256"),
                                 "raw_tiers": by_tier(rows, raw[:n], names),
                                 "applied_tiers": by_tier(rows, applied[:n], names), "fee_changes": changes})
        result["policies"][f"neural_{label}"] = policy(rows, [fees[t] for t in applied[:n]], rr["informed_markout_bps"])
    return result
