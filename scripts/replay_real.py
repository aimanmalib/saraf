#!/usr/bin/env python3
"""Replays REAL swaps from a public Uniswap V2 pool (config `real_replay`) through Saraf's existing features, model
weights and hysteresis, and writes docs/evidence/real.json + real.md. Read-only: eth_getLogs (and eth_getBlockByNumber
only when a node leaves out blockTimestamp); no transaction, no key, no retraining (ADR 0013).

Raw logs are cached per block chunk under `cache_dir` (ignored by git), so a second run makes no request and writes
the same bytes. `--check` uses the cache only and exits 1 when the evidence files differ from what it renders."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))

from common import ROOT, load_config, load_json, write_json  # noqa: E402
from realdata import evaluate, swap_events  # noqa: E402
from realreport import markdown  # noqa: E402
from rpc import Client  # noqa: E402


def chunks(rr):
    lo, hi, step = rr["from_block"], rr["to_block"], rr["chunk_blocks"]
    return [(b, min(b + step - 1, hi)) for b in range(lo, hi + 1, step)]


def cache_path(root, rr, lo, hi):
    return root / rr["cache_dir"] / f"{rr['pair'].lower()}-{lo}-{hi}.json"


def fetch_chunk(client, rr, lo, hi):
    logs = client.call("eth_getLogs", [{"address": rr["pair"], "fromBlock": hex(lo), "toBlock": hex(hi),
                                        "topics": [list(rr["topics"].values())]}])
    stamps = {}
    for log in logs:
        if "blockTimestamp" not in log:
            n = log["blockNumber"]
            if n not in stamps:
                stamps[n] = client.call("eth_getBlockByNumber", [n, False])["timestamp"]
            log["blockTimestamp"] = stamps[n]
    return logs


def load_logs(cfg, root, client=None):
    """All logs in the configured range; a chunk missing from the cache is fetched (client) or reported (None)."""
    rr, logs, missing = cfg["real_replay"], [], []
    for lo, hi in chunks(rr):
        path = cache_path(root, rr, lo, hi)
        if not path.exists():
            if client is None:
                missing.append(path.name)
                continue
            write_json(path, fetch_chunk(client, rr, lo, hi))
        logs += load_json(path)
    return logs, missing


def models(cfg, root):
    out = []
    for key in ("initial", "next"):
        m = load_json(root / cfg["demo"]["models"][key])
        out.append((f"v{m['version']}", m))
    return out


def render(cfg, root, logs):
    events, skipped = swap_events(logs, cfg["real_replay"]["topics"])
    ev = evaluate(cfg, models(cfg, root), events, skipped)
    return ev, json.dumps(ev, indent=2) + "\n", markdown(ev, cfg)


def main(argv=None, root=ROOT, client=None, out=print):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="cache only; exit 1 if real.json / real.md are stale")
    args = ap.parse_args(argv)
    cfg = load_config(root / "config" / "saraf.json")
    rr = cfg["real_replay"]
    if client is None and not args.check:
        client = Client(rr["rpc"], cfg["user_agent"], timeout=60)
    logs, missing = load_logs(cfg, root, None if args.check else client)
    if missing:
        out(f"real: {len(missing)} chunk(s) not cached ({missing[0]} ...); run python3 scripts/replay_real.py once with network")
        return 2
    ev, js, md = render(cfg, root, logs)
    if ev["swaps"] < rr["min_swaps"]:
        out(f"real: only {ev['swaps']} swaps in blocks {rr['from_block']}-{rr['to_block']} (need {rr['min_swaps']}); widen the range")
        return 1
    jpath, mpath = root / rr["evidence_json"], root / rr["evidence_md"]
    if args.check:
        stale = [p.name for p, text in ((jpath, js), (mpath, md)) if not p.exists() or p.read_text(encoding="utf-8") != text]
        out(f"real: stale {', '.join(stale)}" if stale else f"real: {jpath.name} and {mpath.name} match the cached logs")
        return 1 if stale else 0
    jpath.parent.mkdir(parents=True, exist_ok=True)
    jpath.write_text(js, encoding="utf-8")
    mpath.write_text(md, encoding="utf-8")
    out(f"real: {ev['swaps']} swaps replayed -> {rr['evidence_json']}, {rr['evidence_md']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
