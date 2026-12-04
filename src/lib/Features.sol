// SPDX-License-Identifier: MIT
pragma solidity ^0.8.29;

/// @title Features
/// @notice Incremental market features from `SwapObserved` events, bit-exact with `model/features.py`
///         `FeatureState.update` (ADR 0003). `ONE = 2^fracBits`, `L = clamp · ONE`.
///         0 price return, 1 volatility EMA, 2 trade size, 3 seconds since last swap, 4 direction streak.
library Features {
    uint256 internal constant COUNT = 5;

    /// @dev Constants from config `features` + `model.frac_bits`; packed into one storage slot.
    struct Params {
        uint8 priceShift;
        uint32 returnMult;
        uint8 emaShift;
        uint32 sizeMult;
        uint32 dtCap;
        uint8 streakCap;
        uint8 clamp;
        uint8 fracBits;
    }

    struct State {
        uint256 lastPrice;
        int256 ema;
        uint64 count;
        uint64 lastTs;
        bool lastDir;
        uint8 streak;
    }

    /// @notice Whether `p` describes features the contract can compute without overflow.
    function valid(Params memory p) internal pure returns (bool) {
        return p.priceShift > 0 && p.priceShift <= 128 && p.returnMult > 0 && p.emaShift < 64 && p.sizeMult > 0
            && p.dtCap > 0 && p.streakCap > 0 && p.clamp > 0 && p.fracBits > 0 && p.fracBits < 32;
    }

    /// @notice Folds one event into `st` and returns its feature vector. Reserves are read after the swap.
    function update(State storage st, Params memory p, uint256 r0, uint256 r1, uint256 amountIn, bool zfo, uint64 ts)
        internal
        returns (int256[] memory x)
    {
        int256 lim = int256(uint256(p.clamp)) << p.fracBits;
        x = new int256[](COUNT);
        uint256 price = (r1 << p.priceShift) / r0;
        x[0] = _ret(st, p, price, lim);
        x[1] = st.ema + ((_abs(x[0]) - st.ema) >> p.emaShift);
        x[2] = _size(p, amountIn, zfo ? r0 : r1, lim);
        x[3] = _gap(st, p, ts);
        uint8 streak =
            (st.count != 0 && zfo == st.lastDir) ? (st.streak < p.streakCap ? st.streak + 1 : p.streakCap) : 1;
        int256 sv = (int256(uint256(streak)) << p.fracBits) / int256(uint256(p.streakCap));
        x[4] = zfo ? sv : -sv;

        st.lastPrice = price;
        st.ema = x[1];
        st.count += 1;
        st.lastTs = ts;
        st.lastDir = zfo;
        st.streak = streak;
    }

    /// @dev Price return against the previous event, `tdiv` semantics (Solidity `/` truncates toward zero).
    ///      First event, or a zero previous price (reserve ratio beyond 2^priceShift), = 0.
    function _ret(State storage st, Params memory p, uint256 price, int256 lim) private view returns (int256) {
        if (st.count == 0 || st.lastPrice == 0) return 0;
        int256 prev = int256(st.lastPrice);
        return _clamp(((int256(price) - prev) << p.fracBits) * int256(uint256(p.returnMult)) / prev, lim);
    }

    /// @dev Seconds since the previous event, capped; first event = cap. Timestamps only grow on one chain, so an
    ///      out-of-order event counts as zero seconds.
    function _gap(State storage st, Params memory p, uint64 ts) private view returns (int256) {
        uint256 dt = st.count == 0 ? p.dtCap : (ts > st.lastTs ? ts - st.lastTs : 0);
        return int256(((dt < p.dtCap ? dt : p.dtCap) << p.fracBits) / p.dtCap);
    }

    function _size(Params memory p, uint256 amountIn, uint256 rIn, int256 lim) private pure returns (int256) {
        // Above 2^128 the product could overflow; the result would be clamped to `lim` anyway (rIn < 2^112).
        if (amountIn >= 1 << 128) return lim;
        uint256 v = amountIn * p.sizeMult * (uint256(1) << p.fracBits) / rIn;
        return v < uint256(lim) ? int256(v) : lim;
    }

    function _clamp(int256 v, int256 lim) private pure returns (int256) {
        return v < -lim ? -lim : (v > lim ? lim : v);
    }

    function _abs(int256 v) private pure returns (int256) {
        return v < 0 ? -v : v;
    }
}
