"""Fixed-point helpers that mirror Solidity integer semantics exactly (ADR 0003).

Solidity rounds signed division toward zero and signed right shift toward negative infinity.
Python's // floors, so division goes through tdiv(); >> already floors in both languages.
"""
import hashlib
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config" / "saraf.json"
MODEL = ROOT / "config" / "model.json"

INT32_MIN, INT32_MAX = -(2**31), 2**31 - 1


def load_config(path=CONFIG):
    return json.loads(pathlib.Path(path).read_text())


def tdiv(a, b):
    """Integer division truncated toward zero (Solidity `/`)."""
    if b == 0:
        raise ZeroDivisionError("tdiv by zero")
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


def clamp(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


def canonical_bytes(layers, frac_bits, params):
    """Canonical weight encoding hashed on both sides.

    uint8 layer count, one uint8 per layer size, uint8 frac_bits, then every parameter as a
    big-endian two's complement int32 in the order W1 (row-major, hidden x input), b1, W2, b2, ...
    """
    if any(not 0 < n < 256 for n in layers) or not 0 < frac_bits < 32:
        raise ValueError("layer sizes and frac_bits must fit uint8")
    expected = sum(layers[i] * layers[i + 1] + layers[i + 1] for i in range(len(layers) - 1))
    if len(params) != expected:
        raise ValueError(f"expected {expected} parameters, got {len(params)}")
    out = bytearray([len(layers), *layers, frac_bits])
    for p in params:
        if not INT32_MIN <= p <= INT32_MAX:
            raise ValueError(f"parameter {p} does not fit int32")
        out += (p & 0xFFFFFFFF).to_bytes(4, "big")
    return bytes(out)


def decode_canonical(blob):
    n = blob[0]
    layers = list(blob[1 : 1 + n])
    frac_bits = blob[1 + n]
    body = blob[2 + n :]
    if len(body) % 4:
        raise ValueError("parameter block is not a whole number of int32 words")
    params = []
    for i in range(0, len(body), 4):
        v = int.from_bytes(body[i : i + 4], "big")
        params.append(v - 2**32 if v >= 2**31 else v)
    canonical_bytes(layers, frac_bits, params)  # validates the parameter count
    return layers, frac_bits, params


def weights_sha256(layers, frac_bits, params):
    return "0x" + hashlib.sha256(canonical_bytes(layers, frac_bits, params)).hexdigest()
