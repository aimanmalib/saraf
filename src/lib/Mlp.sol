// SPDX-License-Identifier: MIT
pragma solidity ^0.8.29;

/// @title Mlp
/// @notice Integer multilayer perceptron over the canonical weight encoding of ADR 0003, bit-exact with
///         `model/mlp.py` `infer_int`: per neuron `a_j = (Σ_i W[j][i]·x_i) >> fracBits + b_j`, ReLU on hidden
///         layers, logits on the last layer, tier = argmax with the lowest index winning ties.
/// @dev Encoding: `uint8 layerCount ‖ uint8 size… ‖ uint8 fracBits ‖ int32 big-endian params`, params in the
///      order W1 (row-major, outputs × inputs), b1, W2, b2, … Solidity's `>>` on a signed integer floors, the
///      same as Python's, so no rounding term is needed.
library Mlp {
    /// @notice Whether `w` is a well-formed encoding with `inputs` inputs, `outputs` outputs, the given
    ///         `fracBits` and at most `maxParams` parameters.
    function fits(bytes memory w, uint256 inputs, uint256 outputs, uint256 fracBits, uint256 maxParams)
        internal
        pure
        returns (bool)
    {
        if (w.length < 4) return false;
        uint256 n = uint8(w[0]);
        if (n < 2 || w.length < n + 2) return false;
        if (uint8(w[1]) != inputs || uint8(w[n]) != outputs || uint8(w[n + 1]) != fracBits) return false;
        uint256 params;
        for (uint256 l = 1; l < n; ++l) {
            uint256 fanIn = uint8(w[l]);
            uint256 fanOut = uint8(w[l + 1]);
            if (fanIn == 0 || fanOut == 0) return false;
            params += fanOut * (fanIn + 1);
        }
        return params <= maxParams && w.length == n + 2 + 4 * params;
    }

    /// @notice Runs the network on `x`. The caller guarantees `w` passed `fits` for `x.length` inputs.
    function infer(bytes memory w, int256[] memory x) internal pure returns (int256[] memory a, uint8 tier) {
        uint256 n = uint8(w[0]);
        uint256 fb = uint8(w[n + 1]);
        uint256 off = n + 2;
        a = x;
        for (uint256 l = 1; l < n; ++l) {
            a = _layer(w, off, uint8(w[l + 1]), a, fb, l + 1 < n);
            off += 4 * a.length * (uint8(w[l]) + 1);
        }
        for (uint256 k = 1; k < a.length; ++k) {
            // forge-lint: disable-next-line(unsafe-typecast)
            if (a[k] > a[tier]) tier = uint8(k); // k < output size <= 255
        }
    }

    /// @dev One dense layer whose weights start at byte `off`: W (fanOut × a.length, row-major) then b (fanOut).
    function _layer(bytes memory w, uint256 off, uint256 fanOut, int256[] memory a, uint256 fb, bool relu)
        private
        pure
        returns (int256[] memory z)
    {
        uint256 bOff = off + 4 * fanOut * a.length;
        z = new int256[](fanOut);
        for (uint256 j; j < fanOut; ++j) {
            int256 v = (_dot(w, off + 4 * j * a.length, a) >> fb) + param(w, bOff + 4 * j);
            z[j] = (relu && v < 0) ? int256(0) : v;
        }
    }

    /// @dev Σ_i W[row][i]·a_i with the row's weights starting at byte `row`.
    function _dot(bytes memory w, uint256 row, int256[] memory a) private pure returns (int256 s) {
        for (uint256 i; i < a.length; ++i) {
            s += param(w, row + 4 * i) * a[i];
        }
    }

    /// @notice The signed 32-bit big-endian parameter starting at byte `o` of `w`.
    function param(bytes memory w, uint256 o) internal pure returns (int256 v) {
        assembly ("memory-safe") {
            v := signextend(3, shr(224, mload(add(add(w, 32), o))))
        }
    }
}
