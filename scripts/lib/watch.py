"""Read-only chain watching for the demo: incremental log scanning, block times, polling with a deadline.

Every scan reads at most the chain's `get_logs_max_blocks` blocks per request (sepolia.base.org answers 413 to a
wider range) and remembers where it stopped, so a short poll never re-reads old blocks.
"""

import time

from rpc import RpcError, Unavailable


def to_int(v):
    return int(v, 16) if isinstance(v, str) and v.startswith("0x") else int(v or 0)


def word(value):
    """An address, a tx hash or a number as a 32-byte topic."""
    if isinstance(value, str) and value.startswith("0x"):
        return "0x" + value[2:].lower().rjust(64, "0")
    return "0x" + format(int(value), "064x")


def order(lg):
    return to_int(lg["blockNumber"]), to_int(lg["logIndex"])


class Chain:
    def __init__(self, client, chain):
        self.client, self.chain, self._ts = client, chain, {}

    def rpc(self, method, params=None):
        return self.client.call(method, params)

    def tip(self):
        return to_int(self.rpc("eth_blockNumber"))

    def block_ts(self, number):
        if number not in self._ts:
            self._ts[number] = to_int(self.rpc("eth_getBlockByNumber", [hex(number), False])["timestamp"])
        return self._ts[number]

    def logs(self, address, topics, first, last):
        size, out = int(self.chain.get("get_logs_max_blocks", 1000)), []
        for lo in range(first, last + 1, size):
            out += self.rpc("eth_getLogs", [{"address": address, "topics": topics, "fromBlock": hex(lo),
                                             "toBlock": hex(min(last, lo + size - 1))}])
        return sorted((lg for lg in out if not lg.get("removed")), key=order)


class Scanner:
    """Collects logs matching (address, topics) from block `start` on, one poll at a time."""

    def __init__(self, chain, address, topics, start):
        self.chain, self.address, self.topics, self.next = chain, address, topics, start

    def poll(self):
        """Logs found since the previous poll (possibly empty)."""
        tip = self.chain.tip()
        if tip < self.next:
            return []
        found = self.chain.logs(self.address, self.topics, self.next, tip)
        self.next = tip + 1
        return found


def wait_for(find, timeout, interval, sleep=time.sleep, clock=time.monotonic):
    """Calls `find()` every `interval` seconds until it returns something other than None or `timeout` passes.
    RPC errors count as "not yet": a public RPC that refuses one read should not end the watch."""
    end = clock() + timeout
    while True:
        try:
            got = find()
        except (RpcError, Unavailable):
            got = None
        if got is not None:
            return got
        if clock() >= end:
            return None
        sleep(interval)
