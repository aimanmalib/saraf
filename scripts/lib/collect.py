"""Matches the logs the demo sees to the swaps (and the model publish) that caused them. Pure: no network.

A record is opened for every origin transaction this script sends on Base Sepolia. Lasna logs carry the origin tx
hash (`originTx`), so they attach directly. Base Sepolia callbacks do not: a `FeeTierChanged` is matched by the
decision number the reactive contract put in its `FeeChangeRequested`, and a `ModelActivated` by model version.

The public Lasna RPC can serve a reactive transaction's logs later than Base Sepolia serves the callback it caused
(measured on the first live run: two of four callbacks were seen first). A callback that matches nothing yet is
kept and attached as soon as the `FeeChangeRequested` it answers is seen; its wall-clock `seen_ms` is then raised to
that moment, because the script cannot observe an effect before observing its cause (block timestamps are kept as
read). `early_ms` records how far ahead it was seen.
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
        self._attach_early(seen_ms)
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

    def _attach_early(self, now_ms):
        for item in list(self._early):
            pt, ev = item
            rec = self._match(ev)
            if rec is None:
                continue
            self._early.remove(item)
            seen = max(pt["seen_ms"], now_ms)
            rec["callback"] = dict(pt, seen_ms=seen, early_ms=seen - pt["seen_ms"],
                                   **{k: v for k, v in ev.items() if k != "event"})

    def pending(self):
        """Records still waiting: no Lasna transaction yet, or a requested change / model switch without callback."""
        return [r for r in self.records if not done(r)]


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
