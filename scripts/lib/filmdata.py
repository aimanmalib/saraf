"""On-screen data for the demo film, drawn from docs/evidence/live.json (pure: evidence in, JSON strings out).

The take scene replays a window of the recorded run at 1x: every event appears at the second the measuring script
saw it (`sent_ms`, `seen_ms`), nothing is retimed. A reactive transaction that the public Lasna RPC served after its
own callback is shown when the script saw it, as live.md explains. The bars are the measured wall-clock legs of
every complete loop; the switch card is the model-switch loop. Values go into video/filem.json `teks`.
"""

import json

from readmeblocks import tier_names

ONE = 65536


def _j(v):
    return json.dumps(v, separators=(",", ":"), ensure_ascii=False)


def _hms(ms):
    s = (ms // 1000) % 86400
    return f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}"


def _swaps(records, first, last):
    return [r for r in records if r["kind"] == "swap" and first <= r.get("rvm", {}).get("swap", -1) <= last]


def take(live, cfg, chains, tiers):
    """The replay window: events with their second since the window opened, and the fee before and after."""
    tc = cfg["video"]["take"]
    rows = _swaps(live["records"], tc["first_swap"], tc["last_swap"])
    if not rows or "callback" not in rows[-1]:
        raise ValueError("the take window must end on a swap whose fee callback was seen")
    t0 = rows[0]["sent_ms"] - int(tc["lead_s"] * 1000)
    ev = []
    for r in rows:
        n, rv = r["rvm"]["swap"], r["rvm"]
        size = "large, one way" if r["phase"] == "toxic" else "small"
        ev.append({"t": (r["sent_ms"] - t0) / 1000, "k": "sent", "text": f"swap #{n} sent ({size})"})
        ev.append({"t": (r["origin"]["seen_ms"] - t0) / 1000, "k": "mined",
                   "text": f"swap #{n} mined, {chains['base-sepolia']['name']} block {r['origin']['block']}"})
        ev.append({"t": (rv["seen_ms"] - t0) / 1000, "k": "decided", "swap": n, "tier": rv["tier"],
                   "logits": [x / ONE for x in rv["logits"]], "features": [x / ONE for x in rv["features"]],
                   "text": f"Lasna: network read #{n} as {tiers[rv['tier']]}"})
        if "callback" in r:
            cb = r["callback"]
            ev.append({"t": (cb["seen_ms"] - t0) / 1000, "k": "fee", "tier": cb["tier"], "bps": cb["fee_bps"],
                       "text": f"callback: pool fee now {cb['fee_bps']} bps ({tiers[cb['tier']]})"})
    ev.sort(key=lambda e: (e["t"], e["k"] != "decided"))
    last = rows[-1]
    end = (last["callback"]["seen_ms"] - t0) / 1000
    return {"start": _hms(t0), "start_s": (t0 // 1000) % 86400 + (t0 % 1000) / 1000, "end_t": round(end, 1),
            "len": round(end + tc["tail_s"], 1), "events": ev,
            "block_s": last["callback"]["block_ts"] - last["origin"]["block_ts"],
            "fee_before": [t["fee_bps"] for t in cfg["fees"]["tiers"]][rows[0]["rvm"]["tier"]],
            "txs": _txs(last, "rvm", chains)}


def _txs(rec, mid, chains):
    out = []
    for leg, chain in (("origin", "base-sepolia"), (mid, "lasna"), ("callback", "base-sepolia")):
        out.append({"tx": rec[leg]["tx"], "chain": chains[chain]["name"], "block": rec[leg]["block"],
                    "time": _hms(rec[leg]["block_ts"] * 1000)})
    return out


def switch(live, chains):
    m = next(r for r in live["records"] if r["kind"] == "model")
    old = next(x for x in live["models"] if x["version"] == m["version"] - 1)
    return {"from": f"v{old['version']}", "to": f"v{m['version']}", "from_hash": old["sha256"][:18] + "…",
            "to_hash": m["sha256"][:18] + "…", "txs": _txs(m, "rvm", chains)}


def bars(live):
    keys = ("send_to_origin", "origin_to_rvm", "rvm_to_callback")
    return [[lp["wall_ms"][k] for k in keys] for lp in live["loops"]]


def film_texts(live, cfg):
    """{name: JSON string} merged into filem.json `teks`; the template parses them."""
    tiers, chains = tier_names(cfg), cfg["chains"]
    tk = take(live, cfg, chains, tiers)
    return {"take": _j(tk), "take_len": f"{tk['len']:g}", "bars": _j(bars(live)), "switch": _j(switch(live, chains)),
            "net": _j({"layers": cfg["model"]["layers"], "inputs": cfg["features"]["names"], "tiers": tiers,
                       "fees": [t["fee_bps"] for t in cfg["fees"]["tiers"]]})}
