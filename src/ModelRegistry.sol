// SPDX-License-Identifier: MIT
pragma solidity ^0.8.29;

import {AbstractCallback} from "reactive-lib/base/AbstractCallback.sol";
import {IPayable} from "reactive-lib/interfaces/IPayable.sol";

/// @title ModelRegistry
/// @notice On-chain model governance for Saraf. The owner publishes network weights as an event; the reactive
///         contract on Reactive Lasna picks the event up, checks the hash, swaps its model and confirms the switch
///         with a `modelActivated` callback, so the model in force is always visible on the origin chain.
/// @dev Weights use the canonical encoding of ADR 0003: `uint8 layerCount ‖ uint8 size… ‖ uint8 fracBits ‖
///      int32 big-endian params` (W1 row-major, b1, W2, b2, …). The model id is its SHA-256 (EVM precompile 0x02).
contract ModelRegistry is AbstractCallback {
    address public immutable owner;
    /// @notice Largest parameter count accepted (config `model.max_params`): bounds event size and reactive gas.
    uint256 public immutable maxParams;

    uint32 public latestVersion;
    uint32 public activeVersion;
    bytes32 public activeHash;
    mapping(uint32 version => bytes32 sha256Hash) public modelHash;

    event ModelPublished(uint32 indexed version, bytes32 sha256Hash, bytes weights);
    event ModelActivated(uint32 indexed version, bytes32 sha256Hash);

    error NotOwner();
    error BadMaxParams();
    error BadWeights();
    error UnknownModel(uint32 version, bytes32 sha256Hash);
    error StaleModel(uint32 version, uint32 activeVersion);

    constructor(address callbackProxy, address callbackSender, uint256 maxParams_)
        AbstractCallback(IPayable(payable(callbackProxy)), callbackSender)
    {
        if (maxParams_ == 0) revert BadMaxParams();
        owner = msg.sender;
        maxParams = maxParams_;
    }

    /// @notice Publishes a new model version. Reverts unless `weights` is a well-formed canonical encoding.
    function publish(bytes calldata weights) external returns (uint32 version, bytes32 h) {
        if (msg.sender != owner) revert NotOwner();
        if (!wellFormed(weights)) revert BadWeights();
        h = sha256(weights);
        version = ++latestVersion;
        modelHash[version] = h;
        emit ModelPublished(version, h, weights);
    }

    /// @notice Reactive callback: the reactive contract now runs model `version` with hash `h`.
    /// @dev The proxy overwrites `rvm` with the requesting reactive contract. Only a published (version, hash) pair
    ///      newer than the active one is accepted.
    function modelActivated(address rvm, uint32 version, bytes32 h)
        external
        onlyServiceProvider
        onlyCallbackSender(rvm)
    {
        bytes32 published = modelHash[version];
        if (published == bytes32(0) || published != h) revert UnknownModel(version, h);
        if (version <= activeVersion) revert StaleModel(version, activeVersion);
        activeVersion = version;
        activeHash = h;
        emit ModelActivated(version, h);
    }

    /// @notice Pays this contract's outstanding callback debt from its own balance.
    function coverDebt() external {
        _coverDebt();
    }

    /// @notice Whether `w` has a sane header (≥ 2 layers, no empty layer, fracBits < 32) and exactly the parameter
    ///         bytes that header implies, with at most `maxParams` parameters.
    function wellFormed(bytes calldata w) public view returns (bool) {
        if (w.length < 4) return false;
        uint256 layers = uint8(w[0]);
        if (layers < 2 || w.length < layers + 2) return false;
        uint256 params;
        for (uint256 i = 1; i < layers; ++i) {
            uint256 fanIn = uint8(w[i]);
            uint256 fanOut = uint8(w[i + 1]);
            if (fanIn == 0 || fanOut == 0) return false;
            params += fanOut * (fanIn + 1);
        }
        if (uint8(w[layers + 1]) >= 32 || params > maxParams) return false;
        return w.length == layers + 2 + 4 * params;
    }
}
