"""Matches the logs the demo sees to the swaps (and the model publish) that caused them. Pure: no network.

A record is opened for every origin transaction this script sends on Base Sepolia. Lasna logs carry the origin tx
hash (`originTx`), so they attach directly. Base Sepolia callbacks do not: a `FeeTierChanged` is matched by the
decision number the reactive contract put in its `FeeChangeRequested`, and a `ModelActivated` by model version.

The public Lasna RPC can serve a reactive transaction's logs later than Base Sepolia serves the callback it caused
(first live runs: 2 of 4 and 6 of 11 fee callbacks were seen first). A fee callback that matches nothing yet is
kept and attached as soon as the `FeeChangeRequested` it answers is seen. A model callback is matched by version
at once, so it can be attached before its `ModelSwitched`. A "seen" time is only an upper bound of when a
transaction was on chain, and a cause is on chain before its effect, so `settle()` lowers the Lasna points' `seen_ms`
to the callback's; `rpc_late_ms` keeps how much later the Lasna RPC really served them (raw = `seen_ms +
rpc_late_ms`). Block timestamps are kept as read.
"""

from decode import decode
from watch import to_int

RVM_EVENTS = ("decision", "requested", "refused", "switched", "rejected")


def point(log, block_ts, seen_ms):
    return {"tx": log["transactionHash"], "block": to_int(log["blockNumber"]), "block_ts": block_ts,
            "seen_ms": seen_ms}


class Collector:
    def __init__(self, kind_of):
        self.kind_of = kind_of
        self.records, self._by_tx = [], {}
        self._early = []  # callbacks seen before the Lasna log they answer: (point, decoded event)

    def open(self, record):
        """`record` has "origin" (a point) and "kind" ("swap" or "model"); returns it, now tracked."""
        self.records.append(record)
        self._by_tx[record["origin"]["tx"].lower()] = record
        return record

    def on_rvm(self, log, block_ts, seen_ms):
        ev = decode(log, self.kind_of)
        if ev is None or ev["event"] not in RVM_EVENTS:
            return None
        rec = self._by_tx.get(ev["origin_tx"])
        if rec is None:
            return None  # a swap this run did not send (or an earlier run)
        key = "rvm" if ev["event"] in ("decision", "switched", "rejected") else "request"
        if key in rec:
            return None
        rec[key] = dict(point(log, block_ts, seen_ms), **{k: v for k, v in ev.items() if k != "origin_tx"})
        settle(rec)
        self._attach_early()
        return rec

    def on_callback(self, log, block_ts, seen_ms):
        ev = decode(log, self.kind_of)
        if ev is None:
            return None
        pt = point(log, block_ts, seen_ms)
        rec = self._match(ev)
        if rec is None:
            if ev["event"] == "fee_changed":
                self._early.append((pt, ev))
            return None
        rec["callback"] = dict(pt, **{k: v for k, v in ev.items() if k != "event"})
        return rec

    def _match(self, ev):
        for rec in self.records:
            if "callback" in rec:
                continue
            if ev["event"] == "fee_changed" and rec.get("request", {}).get("event") == "requested" \
                    and rec["request"]["decision"] == ev["decision"]:
                return rec
            if ev["event"] == "activated" and rec["kind"] == "model" and rec.get("version") == ev["version"]:
                return rec
        return None

    def _attach_early(self):
        for item in list(self._early):
            pt, ev = item
            rec = self._match(ev)
            if rec is None:
                continue
            self._early.remove(item)
            rec["callback"] = dict(pt, **{k: v for k, v in ev.items() if k != "event"})
            settle(rec)

    def pending(self):
        """Records still waiting: no Lasna transaction yet, or a requested change / model switch without callback."""
        return [r for r in self.records if not done(r)]


def settle(rec):
    """Lowers the `seen_ms` of a loop's Lasna points to its callback's when the callback was seen first (see module
    doc); idempotent, so re-rendering saved evidence applies it to older records too. Returns `rec`."""
    cb = rec.get("callback")
    for k in ("rvm", "request"):
        pt = rec.get(k)
        if cb is not None and pt is not None and pt["seen_ms"] > cb["seen_ms"]:
            pt["rpc_late_ms"] = pt.get("rpc_late_ms", 0) + pt["seen_ms"] - cb["seen_ms"]
            pt["seen_ms"] = cb["seen_ms"]
    return rec


def wants_callback(rec):
    if rec["kind"] == "model":
        return rec.get("rvm", {}).get("event") == "switched"
    return rec.get("request", {}).get("event") == "requested"


def done(rec):
    if "rvm" not in rec:
        return False
    return "callback" in rec or not wants_callback(rec)


def loop_complete(rec):
    """A full loop: origin tx on Base Sepolia, reactive tx on Lasna, callback applied back on Base Sepolia."""
    return all(rec.get(k) for k in ("origin", "rvm", "callback"))
