"""Generated regions of README.md (pure: data in, text out).

Every figure the README states about the live run or the model is rendered here from deployments/, the evidence
JSON and config, so a number in the README can always be traced to a file and recomputed. Regions are marked
`<!-- saraf:NAME -->` ... `<!-- /saraf:NAME -->`; text outside the markers is written by hand.
"""

import re

from realreport import facts
from report import fmt_ms, skew_note, stats_table
from legs import BLOCK_LEGS, WALL_LEGS

MARK = re.compile(r"(<!-- saraf:(\w+) -->\n)(.*?)(<!-- /saraf:\2 -->)", re.S)


class MissingRegion(ValueError):
    pass


def tier_names(cfg):
    return [t["name"] for t in cfg["fees"]["tiers"]]


def tx_link(cfg, chain, tx, text):
    return f"[{text}]({cfg['chains'][chain]['explorer_tx']}{tx})"


def short(h):
    return f"`{h[:10]}…`"


def first(loops, kind):
    return next((lp for lp in loops if lp["kind"] == kind), None)


def three_links(cfg, lp, what):
    return (
        tx_link(cfg, "base-sepolia", lp["origin_tx"], f"{what[0]} on Base Sepolia")
        + " → "
        + tx_link(cfg, "lasna", lp["rvm_tx"], f"{what[1]} on Lasna")
        + " → "
        + tx_link(cfg, "base-sepolia", lp["callback_tx"], f"{what[2]} on Base Sepolia")
    )


def headline(live):
    s = live["summary"]
    full, wall = s["block_ms"]["origin_to_callback"], s["wall_ms"]["send_to_callback"]
    return (
        f"{s['decisions']} of {s['swaps']} swaps decided by the network on-chain; "
        f"{s['fee_loops_complete']} of {s['fee_loops']} fee changes and {s['model_switches_complete']} of "
        f"{s['model_switches']} model switch{'es' if s['model_switches'] != 1 else ''} closed by callback. "
        f"Median full loop {fmt_ms(full['p50'])} by Base Sepolia block timestamps, "
        f"{fmt_ms(wall['p50'])} as a user waits it (swap sent → callback seen)."
    )


def judges(live, cfg):
    names = tier_names(cfg)
    fee, model = first(live["loops"], "fee"), first(live["loops"], "model")
    out = ["No wallet, no install, nothing to fund. " + headline(live), ""]
    if fee:
        out.append(
            f"1. **One fee loop on the explorers** (30 s): a swap, the network's decision, and the pool fee set to "
            f"{names[fee['tier']]} ({fee['fee_bps']} bps): " + three_links(cfg, fee, ("swap", "decision", "fee set")) + "."
        )
    if model:
        out.append(
            f"2. **One model switch** (30 s): weights v{model['version']} published → checked and swapped in the "
            f"reactive contract → confirmed: " + three_links(cfg, model, ("publish", "switch", "confirmation")) + "."
        )
    out += [
        f"3. **Every loop and every decision, raw** (30 s): [`docs/evidence/live.md`]({cfg['measure']['evidence_md']}) "
        "lists the three hashes and both clocks of each loop, and the logits, tier and model behind every swap.",
        "4. **The code that closes the loop** (30 s): `react` in [SarafReactive.sol](src/SarafReactive.sol), "
        "the network in [Mlp.sol](src/lib/Mlp.sol), `setFee` in [SarafPool.sol](src/SarafPool.sol).",
    ]
    return out


def contracts(deps, cfg):
    out = ["| Contract | Chain | Address | Verified source | Role |", "|---|---|---|---|---|"]
    for c in cfg["readme"]["contracts"]:
        chain = cfg["chains"][c["chain"]]
        d = deps[c["chain"]]["contracts"][c["key"]]
        addr = f"[`{d['address']}`]({chain['explorer_address']}{d['address']})"
        src = f"[{'verified' if d.get('verified') else 'unverified'}]({d['source']})" if d.get("source") else "—"
        out.append(f"| [{c['name']}]({c['source']}) | {chain['name']} | {addr} | {src} | {c['role']} |")
    return out


def versions_seen(live):
    by_hash = {m["sha256"]: m["version"] for m in live["models"]}
    return [f"v{v}" for v in sorted(by_hash[h] for h in live["summary"]["models_seen"])]


def measured(live, cfg):
    s, names = live["summary"], tier_names(cfg)
    pct = cfg["measure"]["percentiles"]
    out = [
        f"- Swaps sent **{s['swaps']}**, decided on Lasna by the on-chain network **{s['decisions']}**; tiers picked: "
        f"**{', '.join(names[t] for t in s['tiers_picked'])}**.",
        f"- Fee changes requested **{s['fee_loops']}**, applied on Base Sepolia by callback **{s['fee_loops_complete']}**; "
        f"tiers applied: **{', '.join(names[t] for t in s['fee_tiers_applied'])}**.",
        f"- Model switches published **{s['model_switches']}**, confirmed back on Base Sepolia "
        f"**{s['model_switches_complete']}**; versions that decided swaps: "
        f"**{', '.join(versions_seen(live))}**.",
        "",
        "By chain clock (block timestamps, whole seconds):",
        "",
    ]
    out += stats_table(s["block_ms"], BLOCK_LEGS, pct) + skew_note(s["block_ms"])
    out += ["", f"By wall clock (what a user waits; polling every {cfg['measure']['poll_interval_s']} s):", ""]
    out += stats_table(s["wall_ms"], WALL_LEGS, pct)
    return out


def model_block(ev, parity, cfg):
    d, names = ev["dataset"], tier_names(cfg)
    rows = [
        f"`{'→'.join(str(n) for n in cfg['model']['layers'])}` integer MLP, {cfg['model']['frac_bits']} fractional bits, "
        f"trained on **synthetic** data ({d['train_rows']} rows from {d['train_episodes']} simulated episodes; "
        f"tested on {d['test_rows']} held-out rows from {d['test_episodes']} episodes with different seeds).",
        "",
        "| Held-out test set | Value |",
        "|---|---|",
        f"| Accuracy of the integer model the contract runs | {ev['accuracy_int']:.4f} |",
        f"| Majority-class baseline | {ev['majority_class_baseline']:.4f} |",
        f"| Float vs integer model, same tier | {ev['float_int_argmax_agreement']:.4f} |",
        f"| Solidity vs Python, bit-exact logits | {parity['count']} of {parity['count']} vectors, "
        f"{len(parity['streams'])} swap streams |",
        "",
        "Back test on the same held-out episodes (LP vs hold = liquidity provider position minus buy-and-hold, bps; "
        "higher is better for providers):",
        "",
        "| Fee policy | LP vs hold (bps) | Fee paid by uninformed traders (bps) | Uninformed volume / episode |",
        "|---|---:|---:|---:|",
    ]
    for name, r in ev["backtest"].items():
        label = "**neural (Saraf)**" if name == "neural" else f"`{name}`"
        rows.append(
            f"| {label} | {r['lp_vs_hold_bps']:.2f} | {r['noise_fee_bps_paid']:.1f} | {r['noise_volume_per_episode']:,.0f} |"
        )
    assert set(names) <= set(ev["per_class"]), "evidence tiers differ from config tiers"
    return rows


def real_block(real, cfg):
    """One paragraph on the read-only replay of real swaps; every figure from real.json (realreport.facts)."""
    f = facts(real, cfg)
    if f["real_separates"] == "yes":
        verdict = "On this pool informed swaps paid more than the rest."
    else:
        verdict = ("So on real flow the network does not separate informed swaps: the synthetic training does not "
                   "carry over to this pool, and training on real swaps is the next step.")
    return [
        f"**Replay on real swaps (read-only; the model is not retrained).** {f['real_swaps']} swaps from the "
        f"{f['real_pair']} pool on {f['real_chain']} ({f['real_hours']} hours) went through the same features, "
        f"weights and hysteresis the contract runs. Model {f['real_model']} picked `{f['real_top_tier']}` on "
        f"{f['real_top_share']} of them (most-picked tier share per model: {f['real_models_top']}), so it charged "
        f"{f['real_fee']} on average, close to the {f['real_near_static']} static fee. Swaps whose price moved in the "
        f"trader's favour by more than {f['real_informed_bps']} bps over the next {f['real_horizon']} swaps paid "
        f"{f['real_informed_fee']}; the rest paid {f['real_other_fee']}. {verdict} Every figure, per tier and per "
        f"policy: [`{f['real_md']}`]({f['real_md']}).",
    ]


def render(data, cfg):
    return {
        "judges": judges(data["live"], cfg),
        "contracts": contracts(data["deployments"], cfg),
        "measured": measured(data["live"], cfg),
        "model": model_block(data["model"], data["parity"], cfg),
        "real": real_block(data["real"], cfg),
    }


def fill(text, blocks):
    """Replaces the inside of every marked region named in `blocks`; a block without a region is an error."""
    seen = set()

    def sub(m):
        name = m.group(2)
        if name not in blocks:
            return m.group(0)
        seen.add(name)
        return m.group(1) + "\n".join(blocks[name]) + "\n" + m.group(4)

    out = MARK.sub(sub, text)
    missing = sorted(set(blocks) - seen)
    if missing:
        raise MissingRegion(f"README has no region for: {', '.join(missing)}")
    return out

