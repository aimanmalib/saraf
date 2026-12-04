"""docs/evidence/real.md from real.json (pure). Every sentence that compares policies is computed, not written by
hand, so the page says the same thing whichever way the numbers fall."""


def _n(v, nd=2):
    return "—" if v is None else f"{v:,.{nd}f}"


def _tier_table(rows):
    out = ["| Tier | Swaps | Share | Mean move (bps) | Median move (bps) | Trader markout, volume-weighted (bps) |",
           "|---|---:|---:|---:|---:|---:|"]
    for r in rows:
        out.append(f"| {r['tier']} | {r['swaps']} | {r['share']:.1%} | {_n(r['mean_abs_move_bps'])} | "
                   f"{_n(r['median_abs_move_bps'])} | {_n(r['vw_markout_bps'])} |")
    return out


def _policy_table(policies):
    out = ["| Fee policy | Fee charged (bps) | Provider after markout (bps) | Fee on informed swaps (bps) | Fee on other swaps (bps) |",
           "|---|---:|---:|---:|---:|"]
    for name, p in policies.items():
        label = f"**{name}**" if name.startswith("neural") else f"`{name}`"
        out.append(f"| {label} | {_n(p['fee_bps'])} | {_n(p['lp_net_bps'])} | {_n(p['fee_informed_bps'])} | "
                   f"{_n(p['fee_other_bps'])} |")
    return out


def verdicts(ev):
    """Plain sentences, one per model: does it charge informed flow more, and where does it rank for providers."""
    pol, out = ev["policies"], []
    statics = {k: v for k, v in pol.items() if k.startswith("static_")}
    for m in ev["models"]:
        p = pol[f"neural_{m['label']}"]
        gap = p["fee_informed_bps"] - p["fee_other_bps"]
        who = "more" if gap > 0 else "less" if gap < 0 else "the same"
        beaten = sorted(k for k, s in statics.items() if p["lp_net_bps"] > s["lp_net_bps"])
        beats = ", ".join(f"`{k}`" for k in beaten) if beaten else "none of the static fees"
        out.append(f"- Model {m['label']}: informed swaps paid {who} than the rest "
                   f"({_n(p['fee_informed_bps'])} against {_n(p['fee_other_bps'])} bps). For providers it beats {beats}.")
    return out


def markdown(ev, cfg):
    rr, s = cfg["real_replay"], ev["settings"]
    src = ev["source"]
    lines = [
        "# Real swaps through the deployed model (read-only replay)",
        "",
        "> **The model was trained on synthetic data and is NOT retrained here.** This page feeds real swaps from a",
        "> public pool through the same fixed-point features, the same published weights and the same hysteresis the",
        "> reactive contract runs, and reports what it would have charged. Nothing was sent on-chain; the numbers below",
        "> hold the trades fixed, while real traders would react to a different fee.",
        "",
        f"Source: [{src['pair_name']}]({src['pair_link']}) on {src['chain']}, blocks {src['from_block']}–{src['to_block']} "
        f"(swaps from block {ev['first_block']} to {ev['last_block']}, {ev['seconds'] / 3600:.1f} hours). "
        f"{ev['swaps']} swaps paired with their Sync event; skipped: {ev['skipped']['no_sync']} without a Sync, "
        f"{ev['skipped']['ambiguous']} with tokens in on both sides. Regenerate with `python3 scripts/replay_real.py` "
        "(raw logs are cached; `--check` re-renders from the cache and exits 1 on any difference).",
        "",
        "## Method",
        "",
        "- Each swap becomes the event the pool contract emits: reserves after the swap, amount in, direction, block time.",
        f"- The tier picked on a swap is confirmed after {s['confirm_events']} matching swaps and is in force from "
        f"{s['latency_blocks']} block later (the reactive round trip); the first fee is `{s['initial_tier']}`.",
        f"- *Move* = |price change| over the next {s['horizon_swaps']} swaps, after the swap's own price impact. "
        "*Trader markout* = the same change signed in the trader's favour: positive means the provider lost to the trade.",
        f"- *Informed swap* = markout above {s['informed_markout_bps']} bps ({ev['informed_share']:.1%} of the "
        f"{ev['evaluated_swaps']} swaps that have {s['horizon_swaps']} later swaps). *Provider after markout* = "
        "volume-weighted fee minus volume-weighted markout, trades held fixed.",
        f"- Volume evaluated: {_n(ev['volume_token0'])} {rr['token0']['symbol']}; volume-weighted markout of all swaps: "
        f"{_n(ev['vw_markout_bps'])} bps.",
        "",
        "## What each model picked, against what the price did next",
    ]
    for m in ev["models"]:
        lines += ["", f"### Model {m['label']} (sha256 `{m['sha256']}`)", "",
                  "Tier the network picked on each swap:", "", *_tier_table(m["raw_tiers"]), "",
                  f"Tier in force when each swap arrived ({m['fee_changes']} fee changes):", "",
                  *_tier_table(m["applied_tiers"])]
    lines += ["", "## Fees: static against the network", "", *_policy_table(ev["policies"]), "", *verdicts(ev), ""]
    return "\n".join(lines)


def facts(ev, cfg):
    """Short strings the README block and the BUIDL text quote (both from real.json, never typed by hand)."""
    names, pol = [t["name"] for t in cfg["fees"]["tiers"]], ev["policies"]
    statics = {k: v for k, v in pol.items() if k.startswith("static_")}
    first = ev["models"][0]
    p = pol[f"neural_{first['label']}"]
    top = max(first["raw_tiers"], key=lambda r: r["swaps"])
    near = min(statics, key=lambda k: abs(statics[k]["fee_bps"] - p["fee_bps"]))
    return {
        "real_swaps": f"{ev['swaps']:,}", "real_pair": ev["source"]["pair_name"], "real_chain": ev["source"]["chain"],
        "real_hours": f"{ev['seconds'] / 3600:.0f}", "real_model": first["label"],
        "real_top_tier": top["tier"], "real_top_share": f"{top['share']:.0%}",
        "real_models_top": ", ".join(f"{m['label']} {max(m['raw_tiers'], key=lambda r: r['swaps'])['share']:.0%}"
                                     for m in ev["models"]),
        "real_fee": f"{p['fee_bps']:.1f} bps", "real_near_static": f"{statics[near]['fee_bps']:.0f} bps",
        "real_informed_fee": f"{p['fee_informed_bps']:.2f} bps", "real_other_fee": f"{p['fee_other_bps']:.2f} bps",
        "real_horizon": str(ev["settings"]["horizon_swaps"]), "real_informed_bps": str(ev["settings"]["informed_markout_bps"]),
        "real_separates": "yes" if p["fee_informed_bps"] > p["fee_other_bps"] else "no",
        "real_verdict": ("On this pool informed swaps paid more than the rest" if p["fee_informed_bps"] > p["fee_other_bps"]
                         else "The synthetic training does not carry over to a real pool yet"),
        "real_md": cfg["real_replay"]["evidence_md"],
    }
