"""Event decoding against data ABI-encoded by Foundry's own encoder (tests/fixtures/events.json)."""
import unittest

from tests.fakes import EVENTS, word

from common import load_config
from decode import decode, kinds


class Decode(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.k = kinds(self.cfg)
        self.t = self.cfg["topics"]

    def log(self, sig, topics, data):
        return {"topics": [self.t[sig], *topics], "data": data}

    def test_decision_arrays_signs_tier_and_model(self):
        tx = "0x" + "cd" * 32
        ev = decode(self.log("Decision(uint256,uint64,int256[],int256[],uint8,bytes32)", [tx, word(17)],
                             EVENTS["decision_data"]), self.k)
        self.assertEqual(ev, {"event": "decision", "origin_tx": tx, "swap": 17,
                              "features": [-5, 65536, 3, -262144, 0], "logits": [100, -200, 300], "tier": 2,
                              "model": "0x" + "11" * 32})

    def test_fee_request_and_callback_share_the_decision_number(self):
        req = decode(self.log("FeeChangeRequested(uint256,uint64,uint8)", [word(5), word(7)],
                              EVENTS["requested_data"]), self.k)
        cb = decode(self.log("FeeTierChanged(uint8,uint16,uint64)", [word(2)], EVENTS["fee_changed_data"]), self.k)
        self.assertEqual((req["decision"], req["tier"]), (7, 2))
        self.assertEqual(cb, {"event": "fee_changed", "tier": 2, "fee_bps": 100, "decision": 7})

    def test_model_switch_events(self):
        tx = "0x" + "0e" * 32
        sw = decode(self.log("ModelSwitched(uint32,bytes32,uint256)", [word(2), tx], EVENTS["switched_data"]), self.k)
        act = decode(self.log("ModelActivated(uint32,bytes32)", [word(2)], EVENTS["activated_data"]), self.k)
        rej = decode(self.log("ModelRejected(uint32,uint8,uint256)", [word(3), tx], EVENTS["rejected_data"]), self.k)
        self.assertEqual(sw, {"event": "switched", "version": 2, "sha256": EVENTS["hash"], "origin_tx": tx})
        self.assertEqual(act, {"event": "activated", "version": 2, "sha256": EVENTS["hash"]})
        self.assertEqual((rej["version"], rej["reason"]), (3, 3))

    def test_foreign_topic_is_ignored(self):
        self.assertIsNone(decode({"topics": ["0x" + "00" * 32], "data": "0x"}, self.k))


if __name__ == "__main__":
    unittest.main()
