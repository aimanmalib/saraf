// SPDX-License-Identifier: MIT
pragma solidity ^0.8.29;

import {IERC20Min} from "./IERC20Min.sol";
import {AbstractCallback} from "reactive-lib/base/AbstractCallback.sol";
import {IPayable} from "reactive-lib/interfaces/IPayable.sol";

/// @title SarafPool
/// @notice Constant-product (x*y=k) test pool whose swap fee is one of a fixed list of tiers. The tier is chosen by a
///         neural network running inside the Saraf reactive contract on Reactive Lasna and delivered as a callback.
/// @dev Every swap emits `SwapObserved` with the post-swap reserves and `block.timestamp`, because Reactive's log
///      record carries no block time and the model's features are time-based. Liquidity is added by the deployer
///      only and there are no LP shares (testnet demo pool).
contract SarafPool is AbstractCallback {
    uint256 private constant BPS = 10_000;
    uint256 public constant MAX_TIERS = 8;

    IERC20Min public immutable token0;
    IERC20Min public immutable token1;
    address public immutable owner;

    uint112 public reserve0;
    uint112 public reserve1;
    uint8 public tier;
    /// @notice Sequence number of the last decision applied; callbacks carrying an older one are rejected.
    uint64 public lastDecision;
    uint16[] private _tierFees;

    event SwapObserved(uint112 reserve0, uint112 reserve1, uint256 amountIn, bool zeroForOne, uint64 timestamp);
    event Swap(address indexed sender, bool zeroForOne, uint256 amountIn, uint256 amountOut, uint256 feeBps);
    event FeeTierChanged(uint8 indexed tier, uint16 feeBps, uint64 decision);

    error NotOwner();
    error BadTiers();
    error BadTier(uint8 tier);
    error StaleDecision(uint64 decision, uint64 lastDecision);
    error ZeroAmount();
    error NoLiquidity();
    error Slippage(uint256 amountOut, uint256 minOut);
    error Overflow();
    error TokenTransferFailed();

    /// @param tierFees_ Fee in bps for each tier index (config `fees.tiers`); each below 100 %.
    /// @param initialTier_ Tier in force until the first callback (config `fees.initial_tier`).
    constructor(
        address callbackProxy,
        address callbackSender,
        IERC20Min token0_,
        IERC20Min token1_,
        uint16[] memory tierFees_,
        uint8 initialTier_
    ) AbstractCallback(IPayable(payable(callbackProxy)), callbackSender) {
        uint256 n = tierFees_.length;
        if (n == 0 || n > MAX_TIERS || initialTier_ >= n) revert BadTiers();
        for (uint256 i; i < n; ++i) {
            if (tierFees_[i] >= BPS) revert BadTiers();
        }
        token0 = token0_;
        token1 = token1_;
        owner = msg.sender;
        _tierFees = tierFees_;
        tier = initialTier_;
    }

    /// @notice Reactive callback: switch the fee to `newTier`. The proxy overwrites `rvm` with the requesting
    ///         reactive contract; `decision` is that contract's swap counter, so a late callback cannot undo a newer one.
    function setFee(address rvm, uint8 newTier, uint64 decision) external onlyServiceProvider onlyCallbackSender(rvm) {
        if (newTier >= _tierFees.length) revert BadTier(newTier);
        if (decision <= lastDecision) revert StaleDecision(decision, lastDecision);
        lastDecision = decision;
        tier = newTier;
        emit FeeTierChanged(newTier, _tierFees[newTier], decision);
    }

    /// @notice Pays this contract's outstanding callback debt from its own balance.
    function coverDebt() external {
        _coverDebt();
    }

    function feeBps() public view returns (uint256) {
        return _tierFees[tier];
    }

    function tierFees() external view returns (uint16[] memory) {
        return _tierFees;
    }

    /// @notice Deposits both tokens (pulled from the owner) and records the reserves.
    function addLiquidity(uint256 amount0, uint256 amount1) external {
        if (msg.sender != owner) revert NotOwner();
        _setReserves(uint256(reserve0) + amount0, uint256(reserve1) + amount1);
        _pull(token0, amount0);
        _pull(token1, amount1);
    }

    /// @notice Output of a swap of `amountIn` at the current reserves and fee (V2 formula).
    function getAmountOut(bool zeroForOne, uint256 amountIn) public view returns (uint256) {
        (uint256 rIn, uint256 rOut) = zeroForOne ? (reserve0, reserve1) : (reserve1, reserve0);
        if (rIn == 0 || rOut == 0) revert NoLiquidity();
        uint256 inWithFee = amountIn * (BPS - feeBps());
        return inWithFee * rOut / (rIn * BPS + inWithFee);
    }

    /// @notice Sells `amountIn` of one token (pulled from the caller) and sends the output to `to`.
    function swap(bool zeroForOne, uint256 amountIn, uint256 minOut, address to) external returns (uint256 amountOut) {
        if (amountIn == 0) revert ZeroAmount();
        uint256 fee = feeBps();
        amountOut = getAmountOut(zeroForOne, amountIn);
        if (amountOut < minOut || amountOut == 0) revert Slippage(amountOut, minOut);
        // Effects (reserves + events) before interactions.
        if (zeroForOne) _setReserves(uint256(reserve0) + amountIn, uint256(reserve1) - amountOut);
        else _setReserves(uint256(reserve0) - amountOut, uint256(reserve1) + amountIn);
        emit Swap(msg.sender, zeroForOne, amountIn, amountOut, fee);
        emit SwapObserved(reserve0, reserve1, amountIn, zeroForOne, uint64(block.timestamp));
        (IERC20Min tIn, IERC20Min tOut) = zeroForOne ? (token0, token1) : (token1, token0);
        _pull(tIn, amountIn);
        if (!tOut.transfer(to, amountOut)) revert TokenTransferFailed();
    }

    function _pull(IERC20Min token, uint256 amount) private {
        if (!token.transferFrom(msg.sender, address(this), amount)) revert TokenTransferFailed();
    }

    function _setReserves(uint256 r0, uint256 r1) private {
        if (r0 > type(uint112).max || r1 > type(uint112).max) revert Overflow();
        // forge-lint: disable-next-line(unsafe-typecast)
        reserve0 = uint112(r0); // bounded above
        // forge-lint: disable-next-line(unsafe-typecast)
        reserve1 = uint112(r1); // bounded above
    }
}
