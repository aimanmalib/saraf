"""Fixed-point semantics, canonical weight encoding and the committed model's hash."""
import hashlib
import json
import random
import unittest

from model.fixed import MODEL, canonical_bytes, decode_canonical, tdiv, weights_sha256


class FixedPoint(unittest.TestCase):
    def test_tdiv_truncates_toward_zero_like_solidity(self):
        self.assertEqual(tdiv(7, 2), 3)
        self.assertEqual(tdiv(-7, 2), -3)
        self.assertEqual(tdiv(7, -2), -3)
        self.assertEqual(tdiv(-7, -2), 3)
        self.assertNotEqual(tdiv(-7, 2), -7 // 2, "Python floors; Solidity truncates")

    def test_canonical_roundtrip(self):
        rng = random.Random(1)
        layers = [5, 8, 3]
        params = [rng.randint(-(2**31), 2**31 - 1) for _ in range(5 * 8 + 8 + 8 * 3 + 3)]
        blob = canonical_bytes(layers, 16, params)
        self.assertEqual(len(blob), 1 + 3 + 1 + 4 * len(params))
        self.assertEqual(decode_canonical(blob), (layers, 16, params))

    def test_canonical_rejects_wrong_count_and_overflow(self):
        with self.assertRaises(ValueError):
            canonical_bytes([2, 1], 16, [0, 0])
        with self.assertRaises(ValueError):
            canonical_bytes([1, 1], 16, [2**31, 0])

    def test_committed_model_hash_recomputes(self):
        m = json.loads(MODEL.read_text())
        self.assertEqual(m["data"], "synthetic")
        blob = canonical_bytes(m["layers"], m["frac_bits"], m["params"])
        self.assertEqual(m["sha256"], "0x" + hashlib.sha256(blob).hexdigest())
        self.assertEqual(m["sha256"], weights_sha256(m["layers"], m["frac_bits"], m["params"]))
        self.assertEqual(m["canonical_hex"], "0x" + blob.hex())


if __name__ == "__main__":
    unittest.main()
