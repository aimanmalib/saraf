// SPDX-License-Identifier: MIT
pragma solidity ^0.8.29;

import {Fixture} from "./Fixture.sol";
import {MockSystem} from "./mocks/MockSystem.sol";
import {SarafReactive} from "../src/SarafReactive.sol";
import {Features} from "../src/lib/Features.sol";
import {IReactive} from "reactive-lib/interfaces/IReactive.sol";

/// @notice Fixture plus the reactive contract built from config/saraf.json and config/model.json, with the Reactive
///         system contract replaced by a recording mock.
abstract contract ReactiveFixture is Fixture {
    address payable constant SYS = payable(0x8888888888888888888888888888888888888888);
    MockSystem sys;
    SarafReactive rx;
    Features.Params fp;
    uint64 callbackGas;
    uint8 confirmEvents;
    uint256 maxParams;

    function setUp() public virtual override {
        super.setUp();
        vm.etch(SYS, address(new MockSystem()).code);
        sys = MockSystem(SYS);
        fp = Features.Params({
            priceShift: uint8(vm.parseJsonUint(cfg, ".features.price_shift")),
            returnMult: uint32(vm.parseJsonUint(cfg, ".features.return_mult")),
            emaShift: uint8(vm.parseJsonUint(cfg, ".features.ema_shift")),
            sizeMult: uint32(vm.parseJsonUint(cfg, ".features.size_mult")),
            dtCap: uint32(vm.parseJsonUint(cfg, ".features.dt_cap_s")),
            streakCap: uint8(vm.parseJsonUint(cfg, ".features.streak_cap")),
            clamp: uint8(vm.parseJsonUint(cfg, ".features.clamp")),
            fracBits: uint8(vm.parseJsonUint(cfg, ".model.frac_bits"))
        });
        callbackGas = uint64(vm.parseJsonUint(cfg, ".chains.base-sepolia.callback_gas_limit"));
        confirmEvents = uint8(vm.parseJsonUint(cfg, ".hysteresis.confirm_events"));
        maxParams = vm.parseJsonUint(cfg, ".model.max_params");
        rx = _deploy(_weights());
    }

    function _deploy(bytes memory w) internal returns (SarafReactive) {
        return new SarafReactive{value: 1 ether}(
            block.chainid,
            address(pool),
            address(registry),
            callbackGas,
            fp,
            uint8(fees.length),
            initialTier,
            confirmEvents,
            maxParams,
            w
        );
    }

    /// @dev A log record as the Reactive Network would deliver it.
    function _log(address emitter, uint256 topic0, uint256 topic1, bytes memory data, uint256 txHash)
        internal
        view
        returns (IReactive.LogRecord memory r)
    {
        r.chainId = block.chainid;
        r.contractAddress = emitter;
        r.topic0 = topic0;
        r.topic1 = topic1;
        r.data = data;
        r.blockNumber = block.number;
        r.opCode = topic1 == 0 ? 1 : 2;
        r.txHash = txHash;
    }

    function _swapLog(uint112 r0, uint112 r1, uint256 amountIn, bool zfo, uint64 ts, uint256 txHash)
        internal
        view
        returns (IReactive.LogRecord memory)
    {
        return _log(address(pool), rx.TOPIC_SWAP(), 0, abi.encode(r0, r1, amountIn, zfo, ts), txHash);
    }

    function _react(IReactive.LogRecord memory r) internal {
        vm.prank(SYS);
        rx.react(r);
    }

    /// @dev The callback proxy replaces the first payload argument with the requesting contract (`rvm` here).
    function _deliver(uint256 i) internal returns (bool ok) {
        MockSystem.CallbackConfiguration_V_1_0 memory c = sys.callbackAt(i);
        bytes memory p = c.payload;
        bytes32 id = bytes32(uint256(uint160(rvm)));
        assembly ("memory-safe") {
            mstore(add(p, 36), id)
        }
        vm.prank(address(proxy));
        (ok,) = c.recipient.call{gas: c.gasLimit}(p);
    }
}
