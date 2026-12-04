"""Drives the live demo: swaps on the Base Sepolia pool paced by the schedule, one model publish, and watches Lasna
and Base Sepolia for what SarafReactive did about each of them.

Swaps are sent at the schedule's pace without waiting for Lasna (waiting would stretch every gap and change the very
features the model reads); both chains are polled between sends and after the last one until every swap has its
reactive transaction and every requested fee change or model switch has its callback, or the timeout passes.
Times: `*_ms` = wall-clock milliseconds when this script first saw each point; `block_ts` = the chain's own clock.
"""

import time

from collect import Collector
from decode import kinds
from swapplan import amount_in
from watch import Scanner, to_int

MAX_UINT = str(2**256 - 1)
RVM_TOPICS = ("Decision(uint256,uint64,int256[],int256[],uint8,bytes32)", "FeeChangeRequested(uint256,uint64,uint8)",
              "FeeChangeRefused(uint256,uint64,uint8)", "ModelSwitched(uint32,bytes32,uint256)",
              "ModelRejected(uint32,uint8,uint256)")


def now_ms():
    return int(time.time() * 1000)


class Runner:
    """`base`/`lasna` are watch.Chain objects; `addrs` holds token0, token1, pool, registry, reactive."""

    def __init__(self, foundry, cfg, base, lasna, base_rpc, addrs, me, clock=now_ms, sleep=time.sleep, log=print):
        self.f, self.cfg, self.base, self.lasna, self.rpc = foundry, cfg, base, lasna, base_rpc
        self.a, self.me, self.clock, self.sleep, self.log = addrs, me, clock, sleep, log
        self.col = Collector(kinds(cfg))
        tp = cfg["topics"]
        self.rvm_topics = [[tp[s].lower() for s in RVM_TOPICS]]
        self.fee_topic = [tp["FeeTierChanged(uint8,uint16,uint64)"].lower()]
        self.act_topic = [tp["ModelActivated(uint32,bytes32)"].lower()]
        self.scans = None
        self.every = float(cfg["measure"]["poll_interval_s"])

    def start(self):
        """Max allowances for both tokens (set once) and scanners from the current tips."""
        for token in (self.a["token0"], self.a["token1"]):
            have = int(self.f.call(self.rpc, token, "allowance(address,address)(uint256)", self.me, self.a["pool"]))
            if have < 2**255:
                self.f.send(self.rpc, token, "approve(address,uint256)", [self.a["pool"], MAX_UINT])
        lasna_tip, base_tip = self.lasna.tip(), self.base.tip()
        self.scans = [("rvm", self.lasna, Scanner(self.lasna, self.a["reactive"], self.rvm_topics, lasna_tip)),
                      ("cb", self.base, Scanner(self.base, self.a["pool"], [self.fee_topic], base_tip)),
                      ("cb", self.base, Scanner(self.base, self.a["registry"], [self.act_topic], base_tip))]

    def reserves(self):
        return [int(self.f.call(self.rpc, self.a["pool"], f"reserve{i}()(uint112)")) for i in (0, 1)]

    def poll(self):
        for leg, chain, scan in self.scans:
            try:
                found = scan.poll()
            except OSError as e:  # a public RPC refusing one read must not end the run
                self.log(f"  ! {chain.chain['name']} read failed: {e}")
                continue
            for lg in found:
                seen, ts = self.clock(), chain.block_ts(to_int(lg["blockNumber"]))
                rec = (self.col.on_rvm if leg == "rvm" else self.col.on_callback)(lg, ts, seen)
                if rec:
                    self.log(self._say(leg, rec))

    def _say(self, leg, rec):
        names = [t["name"] for t in self.cfg["fees"]["tiers"]]
        if leg == "cb":
            return f"  ← callback on Base Sepolia: {rec['callback']['tx']}"
        rvm = rec["rvm"]
        if rvm["event"] == "decision" and "request" not in rec:
            return f"  Lasna #{rvm['swap']}: model picked {names[rvm['tier']]} (logits {rvm['logits']}) {rvm['tx']}"
        if rvm["event"] == "decision":
            return f"  Lasna: fee change to {names[rec['request']['tier']]} requested ({rec['request']['event']})"
        return f"  Lasna: model v{rvm['version']} {rvm['event']} {rvm['tx']}"

    def _origin(self, receipt, sent_ms, **extra):
        block = to_int(receipt["blockNumber"])
        return self.col.open(dict(extra, sent_ms=sent_ms, origin={
            "tx": receipt["transactionHash"], "block": block, "block_ts": self.base.block_ts(block),
            "seen_ms": self.clock()}))

    def swap(self, step):
        r0, r1 = self.reserves()
        amt = amount_in(step, r0, r1)
        sent = self.clock()
        rc = self.f.send_receipt(self.rpc, self.a["pool"], "swap(bool,uint256,uint256,address)",
                                 [str(step["zero_for_one"]).lower(), amt, 0, self.me])
        rec = self._origin(rc, sent, kind="swap", phase=step["phase"], cycle=step["cycle"],
                           zero_for_one=step["zero_for_one"], amount_in=str(amt))
        self.log(f"{step['phase']:>6} swap {'0→1' if step['zero_for_one'] else '1→0'} {amt}: {rc['transactionHash']}")
        return rec

    def publish(self, model):
        sent = self.clock()
        rc = self.f.send_receipt(self.rpc, self.a["registry"], "publish(bytes)", [model["canonical_hex"]])
        rec = self._origin(rc, sent, kind="model", version=model["version"], sha256=model["sha256"])
        self.log(f"publish model v{model['version']} {model['sha256'][:12]}…: {rc['transactionHash']}")
        return rec

    def pace(self, end):
        """Polls both chains until wall-clock millisecond `end` (the schedule's next send time)."""
        while True:
            self.poll()
            left = end - self.clock()
            if left <= 0:
                return
            self.sleep(min(self.every, left / 1000))

    def finish(self, timeout_s):
        """Polls until nothing is pending or `timeout_s` passes; returns the records still pending."""
        end = self.clock() + timeout_s * 1000
        while self.col.pending() and self.clock() < end:
            self.poll()
            if self.col.pending():
                self.sleep(self.every)
        return self.col.pending()

    def run(self, steps, switch_at=None, next_model=None, on_step=None):
        """Sends `steps`; before step index `switch_at` publishes `next_model` and waits for its switch, so the
        swaps after it are decided by the new model."""
        m = self.cfg["measure"]
        for i, st in enumerate(steps):
            if i == switch_at and next_model:
                self.finish(m["callback_timeout_s"])
                self.publish(next_model)
                self.finish(m["model_switch_timeout_s"])
            rec = self.swap(st)
            if on_step:
                on_step(self.col.records)
            self.pace(rec["sent_ms"] + st["gap_s"] * 1000)
        return self.finish(m["callback_timeout_s"])
