"""Placeholder values shared by the submission text, the demo film and the social cards (pure: data in, dict out).

Every value is computed from the same files the README is rendered from (readme.gather: live.json, model.json, the
parity fixture, deployments/), so the BUIDL text, the narration and the cards can never quote a number the README
does not. A value whose source is missing becomes a visible pending mark, never a guess.
"""

import re

from readmeblocks import first, tier_names, versions_seen
from realreport import facts
from report import early_callbacks, fmt_ms

PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")


def pending(cfg, what):
    return f"{cfg['submission']['pending_mark']}: {what}⟩"


def _bps(x):
    return f"{x:+.2f} bps"


def live_values(live, cfg):
    s, names = live["summary"], tier_names(cfg)
    blk, wall = s["block_ms"]["origin_to_callback"], s["wall_ms"]["send_to_callback"]
    fee, model = first(live["loops"], "fee"), first(live["loops"], "model")
    early, done = early_callbacks(live.get("records", []))
    return {
        "swaps": str(s["swaps"]), "decisions": str(s["decisions"]),
        "fee_loops": str(s["fee_loops"]), "fee_loops_complete": str(s["fee_loops_complete"]),
        "model_switches": str(s["model_switches"]), "model_switches_complete": str(s["model_switches_complete"]),
        "tier_names": "|".join(names),
        "tiers_picked": ", ".join(names[t] for t in s["tiers_picked"]),
        "tiers_applied": ", ".join(names[t] for t in s["fee_tiers_applied"]),
        "versions_seen": ", ".join(versions_seen(live)),
        "loop_block_p50": fmt_ms(blk["p50"]), "loop_block_max": fmt_ms(blk["max"]),
        "loop_wall_p50": fmt_ms(wall["p50"]), "loop_wall_max": fmt_ms(wall["max"]),
        "first_fee_tier": names[fee["tier"]] if fee else "", "first_fee_bps": str(fee["fee_bps"]) if fee else "",
        "switch_version": f"v{model['version']}" if model else "",
        "early_callbacks": str(len(early)), "callback_loops": str(len(done)),
    }


def model_values(ev, parity):
    bt = ev["backtest"]
    static = {k: v for k, v in bt.items() if k.startswith("static_")}
    best_static = max(static, key=lambda k: static[k]["lp_vs_hold_bps"])
    normal = next(k for k in static if "normal" in k)
    return {
        "accuracy": f"{ev['accuracy_int']:.2f}", "baseline": f"{ev['majority_class_baseline']:.2f}",
        "parity_count": str(parity["count"]), "parity_streams": str(len(parity["streams"])),
        "train_rows": f"{ev['dataset']['train_rows']:,}", "test_rows": f"{ev['dataset']['test_rows']:,}",
        "neural_lp": _bps(bt["neural"]["lp_vs_hold_bps"]), "static_normal_lp": _bps(bt[normal]["lp_vs_hold_bps"]),
        "static_best_lp": _bps(static[best_static]["lp_vs_hold_bps"]), "static_best": best_static,
        "neural_fee": f"{bt['neural']['noise_fee_bps_paid']:.0f} bps",
        "static_best_fee": f"{static[best_static]['noise_fee_bps_paid']:.0f} bps",
        "neural_volume": f"{bt['neural']['noise_volume_per_episode']:,.0f}",
        "static_best_volume": f"{static[best_static]['noise_volume_per_episode']:,.0f}",
    }


def values(data, cfg):
    """{placeholder: text} for every figure; data = readme.gather(cfg)."""
    sub = cfg["submission"]
    v = {"track": sub["track"], "event": sub["event"], "repo_url": sub["repo_url"],
         "repo_short": sub["repo_url"].split("://", 1)[-1],
         "video_url": sub["video_url"] or pending(cfg, "the demo video is uploaded"),
         "youtube_url": sub.get("youtube_url") or pending(cfg, "the demo video is on YouTube")}
    v.update(live_values(data["live"], cfg))
    v.update(model_values(data["model"], data["parity"]))
    v.update(facts(data["real"], cfg))
    return v


def render(template, vals):
    unknown = sorted(set(PLACEHOLDER.findall(template)) - set(vals))
    if unknown:
        raise KeyError(f"template uses unknown placeholders: {', '.join(unknown)}")
    return PLACEHOLDER.sub(lambda m: vals[m.group(1)], template)


def pending_lines(text, cfg):
    mark = cfg["submission"]["pending_mark"]
    return [ln for ln in text.splitlines() if mark in ln]
