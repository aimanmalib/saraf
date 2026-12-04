"""ABI decoding of the few events the demo reads (standard library only; no keccak needed, topics come from config).

Words are 32-byte big-endian; int256 is two's complement. Layouts follow the event declarations in src/:
  Decision(uint256 indexed originTx, uint64 indexed swap, int256[] features, int256[] logits, uint8 tier, bytes32 model)
  FeeChangeRequested / FeeChangeRefused(uint256 indexed originTx, uint64 indexed decision, uint8 tier)
  ModelSwitched(uint32 indexed version, bytes32 sha256Hash, uint256 indexed originTx)
  ModelRejected(uint32 indexed version, uint8 reason, uint256 indexed originTx)
  FeeTierChanged(uint8 indexed tier, uint16 feeBps, uint64 decision)
  ModelActivated(uint32 indexed version, bytes32 sha256Hash)
"""

NAMES = {
    "Decision(uint256,uint64,int256[],int256[],uint8,bytes32)": "decision",
    "FeeChangeRequested(uint256,uint64,uint8)": "requested",
    "FeeChangeRefused(uint256,uint64,uint8)": "refused",
    "ModelSwitched(uint32,bytes32,uint256)": "switched",
    "ModelRejected(uint32,uint8,uint256)": "rejected",
    "FeeTierChanged(uint8,uint16,uint64)": "fee_changed",
    "ModelActivated(uint32,bytes32)": "activated",
}


def words(data):
    raw = bytes.fromhex(data[2:] if data.startswith("0x") else data)
    if len(raw) % 32:
        raise ValueError("ABI data is not a whole number of words")
    return [raw[i:i + 32] for i in range(0, len(raw), 32)]


def uint(w):
    return int.from_bytes(w, "big")


def sint(w):
    v = uint(w)
    return v - (1 << 256) if v >> 255 else v


def b32(w):
    return "0x" + w.hex()


def topic_int(t):
    return int(t, 16)


def tx_word(t):
    """An `originTx` topic back to the 0x-prefixed tx hash it carries."""
    return "0x" + t[2:].lower().rjust(64, "0")


def int_array(ws, offset):
    start = offset // 32
    n = uint(ws[start])
    return [sint(w) for w in ws[start + 1:start + 1 + n]]


def kinds(cfg):
    """topic0 (lowercase) -> short event name, for the events this module decodes."""
    return {cfg["topics"][sig].lower(): name for sig, name in NAMES.items()}


def decode(log, kind_of):
    """{"event": name, ...fields} for one raw log, or None when its topic0 is not one of ours."""
    t = log["topics"]
    name = kind_of.get(t[0].lower())
    if name is None:
        return None
    ws = words(log["data"])
    if name == "decision":
        return {"event": name, "origin_tx": tx_word(t[1]), "swap": topic_int(t[2]),
                "features": int_array(ws, uint(ws[0])), "logits": int_array(ws, uint(ws[1])),
                "tier": uint(ws[2]), "model": b32(ws[3])}
    if name in ("requested", "refused"):
        return {"event": name, "origin_tx": tx_word(t[1]), "decision": topic_int(t[2]), "tier": uint(ws[0])}
    if name == "switched":
        return {"event": name, "version": topic_int(t[1]), "sha256": b32(ws[0]), "origin_tx": tx_word(t[2])}
    if name == "rejected":
        return {"event": name, "version": topic_int(t[1]), "reason": uint(ws[0]), "origin_tx": tx_word(t[2])}
    if name == "fee_changed":
        return {"event": name, "tier": topic_int(t[1]), "fee_bps": uint(ws[0]), "decision": uint(ws[1])}
    return {"event": name, "version": topic_int(t[1]), "sha256": b32(ws[0])}
