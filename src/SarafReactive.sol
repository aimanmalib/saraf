// SPDX-License-Identifier: MIT
pragma solidity ^0.8.29;

import {AbstractReactive} from "reactive-lib/base/AbstractReactive.sol";
import {ISystemContract} from "reactive-lib/interfaces/ISystemContract.sol";
import {Features} from "./lib/Features.sol";
import {Mlp} from "./lib/Mlp.sol";
import {SarafPool} from "./SarafPool.sol";
import {ModelRegistry} from "./ModelRegistry.sol";

/// @title SarafReactive
/// @notice Runs on Reactive Lasna. On every `SwapObserved` from the Saraf pool on Base Sepolia it updates its market
///         features, runs the integer neural network on them and, once the model has picked the same new fee tier on
///         `confirmEvents` swaps in a row, sends one `setFee` callback. On every `ModelPublished` from the registry it
///         checks the weights' SHA-256 and shape, switches to the new model and confirms with `modelActivated`.
/// @dev `react()` never reverts for a log it does not handle (a reverted reactive transaction is still billed). A
///      bad model is rejected with an event and the current model keeps running. Spec: ADR 0003 and ADR 0005.
contract SarafReactive is AbstractReactive {
    uint256 public constant TOPIC_SWAP = uint256(keccak256("SwapObserved(uint112,uint112,uint256,bool,uint64)"));
    uint256 public constant TOPIC_PUBLISHED = uint256(keccak256("ModelPublished(uint32,bytes32,bytes)"));

    /// @dev Model rejection reasons in `ModelRejected`.
    uint8 public constant REJECT_STALE = 1;
    uint8 public constant REJECT_HASH = 2;
    uint8 public constant REJECT_SHAPE = 3;

    struct Policy {
        uint8 tierCount;
        uint8 confirmEvents;
        uint8 tier; // tier the pool was last asked to charge
        uint8 candidate;
        uint8 streak; // consecutive picks of `candidate`
        uint64 swaps; // swaps seen; a fee callback carries it as the pool's decision number
    }

    uint256 public immutable originChainId;
    address public immutable pool;
    address public immutable registry;
    uint64 public immutable callbackGas;
    uint256 public immutable maxParams;
    address public immutable owner;

    Features.Params public params;
    Features.State public state;
    Policy public policy;
    bytes public weights;
    bytes32 public modelHash;
    uint32 public modelVersion;

    /// @notice One per swap: what the network saw and chose. `originTx` links this Lasna transaction to the swap.
    event Decision(
        uint256 indexed originTx, uint64 indexed swap, int256[] features, int256[] logits, uint8 tier, bytes32 model
    );
    event FeeChangeRequested(uint256 indexed originTx, uint64 indexed decision, uint8 tier);
    event FeeChangeRefused(uint256 indexed originTx, uint64 indexed decision, uint8 tier);
    event ModelSwitched(uint32 indexed version, bytes32 sha256Hash, uint256 indexed originTx);
    event ModelRejected(uint32 indexed version, uint8 reason, uint256 indexed originTx);
    event ActivationRefused(uint32 indexed version, uint256 indexed originTx);
    event Withdrawn(address indexed to, uint256 amount);

    error NotOwner();
    error BadConfig();
    error WithdrawFailed();

    /// @param weights_ Canonical encoding of the model that runs until the first `ModelPublished` (version 0).
    constructor(
        uint256 originChainId_,
        address pool_,
        address registry_,
        uint64 callbackGas_,
        Features.Params memory params_,
        uint8 tierCount_,
        uint8 initialTier_,
        uint8 confirmEvents_,
        uint256 maxParams_,
        bytes memory weights_
    ) payable {
        if (pool_ == address(0) || registry_ == address(0) || callbackGas_ == 0 || !Features.valid(params_)) {
            revert BadConfig();
        }
        if (tierCount_ < 2 || initialTier_ >= tierCount_ || confirmEvents_ == 0) revert BadConfig();
        if (!Mlp.fits(weights_, Features.COUNT, tierCount_, params_.fracBits, maxParams_)) revert BadConfig();
        originChainId = originChainId_;
        pool = pool_;
        registry = registry_;
        callbackGas = callbackGas_;
        maxParams = maxParams_;
        owner = msg.sender;
        params = params_;
        policy = Policy(tierCount_, confirmEvents_, initialTier_, initialTier_, 0, 0);
        weights = weights_;
        modelHash = sha256(weights_);
        SYSTEM.subscribe(originChainId_, pool_, TOPIC_SWAP, REACTIVE_IGNORE, REACTIVE_IGNORE, REACTIVE_IGNORE);
        SYSTEM.subscribe(originChainId_, registry_, TOPIC_PUBLISHED, REACTIVE_IGNORE, REACTIVE_IGNORE, REACTIVE_IGNORE);
    }

    /// @notice Entry point for the Reactive system: one origin-chain log per call.
    function react(LogRecord calldata log) external onlySystem {
        if (log.chainId != originChainId) return;
        if (log.contractAddress == pool && log.topic0 == TOPIC_SWAP) _onSwap(log);
        else if (log.contractAddress == registry && log.topic0 == TOPIC_PUBLISHED) _onPublished(log);
    }

    /// @notice Runs the current model on `x` (read-only; lets anyone reproduce a `Decision`).
    function infer(int256[] memory x) external view returns (int256[] memory logits, uint8 tier) {
        return Mlp.infer(weights, x);
    }

    /// @notice Pays this contract's debt to the system contract from its balance. Anyone may call it.
    function coverDebt() external {
        _coverDebt();
    }

    /// @notice Returns unspent lREACT to `to`.
    function withdraw(address payable to, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        (bool ok,) = to.call{value: amount}("");
        if (!ok) revert WithdrawFailed();
        emit Withdrawn(to, amount);
    }

    // ---------------------------------------------------------------- handlers

    function _onSwap(LogRecord calldata log) internal {
        (uint112 r0, uint112 r1, uint256 amountIn, bool zfo, uint64 ts) =
            abi.decode(log.data, (uint112, uint112, uint256, bool, uint64));
        if (r0 == 0 || r1 == 0) return;
        int256[] memory x = Features.update(state, params, r0, r1, amountIn, zfo, ts);
        (int256[] memory logits, uint8 tier) = Mlp.infer(weights, x);
        Policy memory pol = policy;
        pol.swaps += 1;
        emit Decision(log.txHash, pol.swaps, x, logits, tier, modelHash);
        _hysteresis(pol, tier, log.txHash);
        policy = pol;
    }

    /// @dev Same rule as `model/policy.py`: a callback fires after `confirmEvents` consecutive picks of one new tier;
    ///      picking the current tier clears the candidate. A refused request keeps the streak, so the next pick retries.
    function _hysteresis(Policy memory pol, uint8 tier, uint256 originTx) internal {
        if (tier == pol.tier) {
            (pol.candidate, pol.streak) = (tier, 0);
            return;
        }
        if (tier == pol.candidate) pol.streak += 1;
        else (pol.candidate, pol.streak) = (tier, 1);
        if (pol.streak < pol.confirmEvents) return;
        bytes memory payload = abi.encodeCall(SarafPool.setFee, (address(0), tier, pol.swaps));
        if (_callback(pool, payload)) {
            (pol.tier, pol.streak) = (tier, 0);
            emit FeeChangeRequested(originTx, pol.swaps, tier);
        } else {
            pol.streak = pol.confirmEvents - 1;
            emit FeeChangeRefused(originTx, pol.swaps, tier);
        }
    }

    function _onPublished(LogRecord calldata log) internal {
        // forge-lint: disable-next-line(unsafe-typecast)
        uint32 version = uint32(log.topic1); // the registry's version counter is a uint32
        (bytes32 h, bytes memory w) = abi.decode(log.data, (bytes32, bytes));
        uint8 reason;
        if (version <= modelVersion) reason = REJECT_STALE;
        else if (sha256(w) != h) reason = REJECT_HASH;
        else if (!Mlp.fits(w, Features.COUNT, policy.tierCount, params.fracBits, maxParams)) reason = REJECT_SHAPE;
        if (reason != 0) {
            emit ModelRejected(version, reason, log.txHash);
            return;
        }
        weights = w;
        modelHash = h;
        modelVersion = version;
        emit ModelSwitched(version, h, log.txHash);
        bytes memory payload = abi.encodeCall(ModelRegistry.modelActivated, (address(0), version, h));
        if (!_callback(registry, payload)) emit ActivationRefused(version, log.txHash);
    }

    /// @dev The proxy overwrites the first payload argument with this contract's address (the RVM id).
    function _callback(address recipient, bytes memory payload) internal returns (bool) {
        ISystemContract.CallbackConfiguration_V_1_0 memory cfg = ISystemContract.CallbackConfiguration_V_1_0({
            chainId: originChainId, recipient: recipient, gasLimit: callbackGas, payload: payload
        });
        try SYSTEM.requestCallbackV_1_0(cfg) {
            return true;
        } catch {
            return false;
        }
    }
}
