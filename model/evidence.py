"""Offline model evidence: held-out accuracy, confusion matrix, quantisation error, back-test table."""
from . import mlp


def evaluate(cfg, net, model, tx, ty):
    layers, fb = model["layers"], model["frac_bits"]
    one = 1 << fb
    k = layers[-1]
    names = model["classes"]
    cm = [[0] * k for _ in range(k)]
    agree, max_diff, float_hits = 0, 0.0, 0
    for x, y in zip(tx, ty):
        logits, tier = mlp.infer_int(layers, fb, model["params"], x)
        zf = mlp.forward(net, [v / one for v in x])[-1]
        pf = zf.index(max(zf))
        cm[y][tier] += 1
        agree += pf == tier
        float_hits += pf == y
        max_diff = max(max_diff, max(abs(a / one - b) for a, b in zip(logits, zf)))
    n = len(ty)
    per_class = {}
    for c in range(k):
        tp = cm[c][c]
        pred = sum(cm[r][c] for r in range(k))
        actual = sum(cm[c])
        per_class[names[c]] = {
            "precision": round(tp / pred, 4) if pred else 0.0,
            "recall": round(tp / actual, 4) if actual else 0.0,
            "support": actual,
        }
    majority = max(sum(row) for row in cm) / n
    return {
        "model_sha256": model["sha256"],
        "accuracy_int": round(sum(cm[c][c] for c in range(k)) / n, 4),
        "accuracy_float": round(float_hits / n, 4),
        "majority_class_baseline": round(majority, 4),
        "float_int_argmax_agreement": round(agree / n, 4),
        "max_abs_logit_quantisation_error": round(max_diff, 6),
        "per_class": per_class,
        "confusion": {"rows": "true regime", "cols": "model tier", "labels": names, "matrix": cm},
    }


def markdown(cfg, model, ev):
    names = model["classes"]
    cm = ev["confusion"]["matrix"]
    ds = ev["dataset"]
    lines = [
        "# Model evidence (offline, synthetic data)",
        "",
        "> **All data on this page is synthetic.** It comes from the seeded market simulator in `model/sim.py`",
        "> (noise traders, informed arbitrage after external price moves, three hidden regimes). No real trades",
        "> were used. Regenerate with `python3 -m model.build`; `python3 -m model.build --check` proves the files",
        "> below match the code and `config/saraf.json`.",
        "",
        f"Model: `{'→'.join(map(str, model['layers']))}` integer MLP, {model['frac_bits']} fractional bits, "
        f"{len(model['params'])} parameters, sha256 `{model['sha256']}`.",
        f"Train rows {ds['train_rows']} ({ds['train_episodes']} episodes) · held-out test rows {ds['test_rows']} "
        f"({ds['test_episodes']} episodes, different seeds).",
        "",
        "## Classification on the held-out set",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Accuracy (integer model, what the contract runs) | {ev['accuracy_int']:.4f} |",
        f"| Accuracy (float model before quantisation) | {ev['accuracy_float']:.4f} |",
        f"| Majority-class baseline | {ev['majority_class_baseline']:.4f} |",
        f"| Float vs integer argmax agreement | {ev['float_int_argmax_agreement']:.4f} |",
        f"| Max absolute logit quantisation error | {ev['max_abs_logit_quantisation_error']} |",
        "",
        "| Regime | Precision | Recall | Support |",
        "|---|---|---|---|",
    ]
    for name in names:
        pc = ev["per_class"][name]
        lines.append(f"| {name} | {pc['precision']:.4f} | {pc['recall']:.4f} | {pc['support']} |")
    lines += ["", "Confusion matrix (rows = true regime, columns = tier the model picked):", "",
              "| true \\ model | " + " | ".join(names) + " |", "|---" * (len(names) + 1) + "|"]
    for name, row in zip(names, cm):
        lines.append(f"| {name} | " + " | ".join(map(str, row)) + " |")
    lines += [
        "",
        "## Back test: static fee against the neural fee (synthetic)",
        "",
        f"Same {ds['test_episodes']} held-out episodes for every policy. A tier decision reaches the pool "
        f"{cfg['simulator']['backtest_latency_events']} swap(s) later and needs "
        f"{cfg['hysteresis']['confirm_events']} matching swaps (hysteresis), as on-chain. "
        "*LP vs hold* = LP position minus buy-and-hold at the final external price, in bps (higher is better "
        "for liquidity providers). *Noise fee paid* = average fee charged to uninformed traders; *noise volume* = "
        "their traded value in token1 units of 1e18 (it falls when the fee prices them out).",
        "",
        "| Policy | LP vs hold (bps) | Noise fee paid (bps) | Noise volume / episode | Fee changes / episode |",
        "|---|---|---|---|---|",
    ]
    for name, r in ev["backtest"].items():
        lines.append(f"| {name} | {r['lp_vs_hold_bps']} | {r['noise_fee_bps_paid']} | "
                     f"{r['noise_volume_per_episode']} | {r['fee_changes_per_episode']} |")
    lines += ["", "`regime_labels` follows the simulator's hidden regime (the labels the model learned) with the same latency "
              "and hysteresis; the contract cannot see it. It is a reference, not an upper bound on LP results.", ""]
    return "\n".join(lines)
