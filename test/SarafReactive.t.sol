// SPDX-License-Identifier: MIT
pragma solidity ^0.8.29;

import {Vm} from "forge-std/Vm.sol";
import {ReactiveFixture} from "./ReactiveFixture.sol";
import {SarafPool} from "../src/SarafPool.sol";
import {SarafReactive} from "../src/SarafReactive.sol";
import {ModelRegistry} from "../src/ModelRegistry.sol";
import {AbstractPayer} from "reactive-lib/base/AbstractPayer.sol";
import {IReactive} from "reactive-lib/interfaces/IReactive.sol";

/// @notice The reactive contract is fed the REAL logs SarafPool and ModelRegistry emit in the same test (recorded with
///         `vm.recordLogs`), so a mismatch between the origin events and the reactive decoder shows up here.
contract SarafReactiveTest is ReactiveFixture {
    event ModelSwitched(uint32 indexed version, bytes32 sha256Hash, uint256 indexed originTx);
    event ModelRejected(uint32 indexed version, uint8 reason, uint256 indexed originTx);
    event FeeChangeRefused(uint256 indexed originTx, uint64 indexed decision, uint8 tier);

    bytes32 constant DECISION = keccak256("Decision(uint256,uint64,int256[],int256[],uint8,bytes32)");

    // ------------------------------------------------------------ helpers

    /// @dev Delivers every pool/registry log recorded since the last call, as the Reactive Network would.
    function _relay() internal returns (uint8 lastTier) {
        Vm.Log[] memory logs = vm.getRecordedLogs();
        for (uint256 i; i < logs.length; ++i) {
            Vm.Log memory l = logs[i];
            if (l.emitter != address(pool) && l.emitter != address(registry)) continue;
            uint256 t1 = l.topics.length > 1 ? uint256(l.topics[1]) : 0;
            vm.recordLogs();
            _react(_log(l.emitter, uint256(l.topics[0]), t1, l.data, uint256(keccak256(abi.encode(i)))));
            Vm.Log[] memory out = vm.getRecordedLogs();
            for (uint256 j; j < out.length; ++j) {
                if (out[j].topics[0] == DECISION) {
                    (,, lastTier,) = abi.decode(out[j].data, (int256[], int256[], uint8, bytes32));
                }
            }
        }
    }

    function _swap(bool zfo, uint256 amountIn, uint256 gap) internal {
        vm.warp(block.timestamp + gap);
        vm.prank(alice);
        pool.swap(zfo, amountIn, 0, alice);
    }

    /// @dev A 5 → 8 → 3 model whose only non-zero parameter is the bias of output `tier`: it always picks `tier`.
    function _constantModel(uint8 tier) internal pure returns (bytes memory w) {
        w = new bytes(5 + 4 * 75);
        (w[0], w[1], w[2], w[3], w[4]) = (bytes1(0x03), bytes1(0x05), bytes1(0x08), bytes1(0x03), bytes1(0x10));
        w[w.length - 4 * (3 - uint256(tier)) + 3] = 0x01;
    }

    // ------------------------------------------------------------ setup and access

    function test_constructorSubscribesSwapAndModelEvents() public view {
        assertEq(sys.subscribedCount(), 2);
        (uint256 c0, address a0, uint256 s0,,,) = sys.subscribed(0);
        (uint256 c1, address a1, uint256 s1,,,) = sys.subscribed(1);
        assertEq(c0, block.chainid);
        assertEq(c1, block.chainid);
        assertEq(a0, address(pool));
        assertEq(a1, address(registry));
        assertEq(s0, uint256(SarafPool.SwapObserved.selector));
        assertEq(s1, uint256(ModelRegistry.ModelPublished.selector));
        assertEq(rx.modelVersion(), 0);
    }

    function test_constructorRejectsModelOfWrongShape() public {
        bytes memory w = _weights();
        w[3] = 0x02; // two outputs, three tiers
        vm.expectRevert(SarafReactive.BadConfig.selector);
        _deploy(w);
    }

    function test_reactOnlyFromSystem() public {
        IReactive.LogRecord memory r = _swapLog(1e23, 1e23, 1e20, true, 1, 1);
        vm.expectRevert(abi.encodeWithSelector(AbstractPayer.NotAuthorized.selector, address(this), SYS));
        rx.react(r);
    }

    function test_ignoresOtherChainsEmittersAndTopics() public {
        vm.recordLogs();
        _react(_log(alice, rx.TOPIC_SWAP(), 0, abi.encode(uint112(1e23), uint112(1e23), 1e20, true, uint64(1)), 1));
        _react(_log(address(pool), 1234, 0, "", 2));
        (,,,,, uint64 swaps) = rx.policy();
        assertEq(swaps, 0);
        assertEq(vm.getRecordedLogs().length, 0);
    }

    function test_withdrawOnlyOwner() public {
        vm.prank(alice);
        vm.expectRevert(SarafReactive.NotOwner.selector);
        rx.withdraw(payable(alice), 1);
        rx.withdraw(payable(alice), 0.5 ether);
        assertEq(alice.balance, 0.5 ether);
    }

    // ------------------------------------------------------------ fee loop on real pool logs

    function test_realSwapsDriveFeeCallbacksThatThePoolAccepts() public {
        vm.warp(1_765_000_000);
        vm.recordLogs();
        // Calm: small swaps, half a minute apart, alternating direction.
        for (uint256 i; i < 6; ++i) {
            _swap(i % 2 == 0, 20 ether, 30);
        }
        // Toxic: large one-way swaps a second apart.
        for (uint256 i; i < 8; ++i) {
            _swap(true, 2_000 ether, 1);
        }
        _relay();
        uint256 n = sys.callbackCount();
        assertGt(n, 0, "no fee change for calm then toxic flow");
        for (uint256 i; i < n; ++i) {
            assertEq(sys.callbackAt(i).recipient, address(pool));
            assertEq(sys.callbackAt(i).gasLimit, callbackGas);
            assertTrue(_deliver(i), "pool rejected callback");
        }
        (,, uint8 tier,,,) = rx.policy();
        assertEq(pool.tier(), tier);
        assertEq(tier, fees.length - 1, "toxic flow did not end in the top tier");
    }

    function test_refusedCallbackIsRetriedOnTheNextPick() public {
        bytes memory w = _constantModel(0);
        rx = _deploy(w);
        sys.setFailCallback(true);
        for (uint256 k = 1; k <= confirmEvents; ++k) {
            if (k == confirmEvents) {
                vm.expectEmit(address(rx));
                emit FeeChangeRefused(k, uint64(k), 0);
            }
            _react(_swapLog(1e23, 1e23, 1e20, true, uint64(k), k));
        }
        (,, uint8 tier,,,) = rx.policy();
        assertEq(tier, initialTier);
        sys.setFailCallback(false);
        uint256 before = sys.callbackCount();
        _react(_swapLog(1e23, 1e23, 1e20, true, 99, 99));
        assertEq(sys.callbackCount(), before + 1);
        (,, tier,,,) = rx.policy();
        assertEq(tier, 0);
    }

    // ------------------------------------------------------------ model loop

    function test_publishedModelIsCheckedSwitchedAndConfirmed() public {
        bytes memory w = _constantModel(2);
        vm.recordLogs();
        registry.publish(w);
        vm.expectEmit(address(rx));
        emit ModelSwitched(1, sha256(w), uint256(keccak256(abi.encode(uint256(0)))));
        _relay();
        assertEq(rx.modelVersion(), 1);
        assertEq(rx.modelHash(), sha256(w));
        assertEq(keccak256(rx.weights()), keccak256(w));
        assertEq(sys.callbackAt(0).recipient, address(registry));
        assertEq(sys.callbackAt(0).payload, abi.encodeCall(ModelRegistry.modelActivated, (address(0), 1, sha256(w))));
        assertTrue(_deliver(0));
        assertEq(registry.activeVersion(), 1);
        assertEq(registry.activeHash(), sha256(w));
        // The new model decides the next swap.
        vm.recordLogs();
        _swap(true, 20 ether, 30);
        assertEq(_relay(), 2);
    }

    /// @dev The deploy order (scripts/lib/plan.py) then the demo's update: the committed model files go through the
    ///      real registry and switch the reactive contract, with the hashes Python wrote next to the weights.
    function test_committedModelsPublishAsV1ThenV2() public {
        string memory v2 = vm.readFile(string.concat(vm.projectRoot(), "/config/model-v2.json"));
        bytes[2] memory w = [_weights(), vm.parseJsonBytes(v2, ".canonical_hex")];
        bytes32[2] memory h = [vm.parseJsonBytes32(modelCfg, ".sha256"), vm.parseJsonBytes32(v2, ".sha256")];
        for (uint32 v = 1; v <= 2; ++v) {
            uint256 n = sys.callbackCount();
            vm.recordLogs();
            registry.publish(w[v - 1]);
            _relay();
            assertEq(rx.modelVersion(), v);
            assertEq(rx.modelHash(), h[v - 1]);
            assertTrue(_deliver(n));
            assertEq(registry.activeVersion(), v);
            assertEq(registry.activeHash(), h[v - 1]);
        }
    }

    function test_badModelsAreRejectedAndTheOldOneKeepsRunning() public {
        bytes32 h0 = rx.modelHash();
        bytes memory w = _constantModel(2);
        uint256 topic = rx.TOPIC_PUBLISHED();
        // Hash does not match the weights.
        vm.expectEmit(address(rx));
        emit ModelRejected(1, rx.REJECT_HASH(), 1);
        _react(_log(address(registry), topic, 1, abi.encode(bytes32(uint256(1)), w), 1));
        // Wrong shape (4 inputs), published through the real registry, which accepts any well-formed network.
        bytes memory four = new bytes(5 + 4 * 67);
        (four[0], four[1], four[2], four[3], four[4]) =
        (bytes1(0x03), bytes1(0x04), bytes1(0x08), bytes1(0x03), bytes1(0x10));
        vm.recordLogs();
        registry.publish(four);
        vm.expectEmit(address(rx));
        emit ModelRejected(1, rx.REJECT_SHAPE(), uint256(keccak256(abi.encode(uint256(0)))));
        _relay();
        // Stale version: a valid model replayed after a newer one is running.
        _react(_log(address(registry), topic, 5, abi.encode(sha256(w), w), 3));
        vm.expectEmit(address(rx));
        emit ModelRejected(4, rx.REJECT_STALE(), 4);
        _react(_log(address(registry), topic, 4, abi.encode(sha256(w), w), 4));
        assertEq(rx.modelVersion(), 5);
        assertTrue(h0 != rx.modelHash());
        assertEq(sys.callbackCount(), 1, "only the accepted model is confirmed");
    }

    // ------------------------------------------------------------ gas

    /// @notice Every `react()` of a parity stream, callbacks included, stays under config `model.max_gas`
    ///         (itself under Reactive's 900,000 gas cap for reactive transactions).
    function test_reactGasUnderConfiguredCeiling() public {
        string memory fx = vm.readFile("test/fixtures/parity.json");
        string[] memory r0 = vm.parseJsonStringArray(fx, ".streams[0].reserve0");
        string[] memory r1 = vm.parseJsonStringArray(fx, ".streams[0].reserve1");
        string[] memory amt = vm.parseJsonStringArray(fx, ".streams[0].amount_in");
        bool[] memory zfo = vm.parseJsonBoolArray(fx, ".streams[0].zero_for_one");
        uint256[] memory ts = vm.parseJsonUintArray(fx, ".streams[0].timestamp");
        uint256 worst;
        for (uint256 k; k < r0.length; ++k) {
            bytes memory data = abi.encode(
                uint112(vm.parseUint(r0[k])), uint112(vm.parseUint(r1[k])), vm.parseUint(amt[k]), zfo[k], uint64(ts[k])
            );
            IReactive.LogRecord memory r = _log(address(pool), rx.TOPIC_SWAP(), 0, data, k);
            vm.cool(address(rx)); // each reactive transaction starts with cold storage
            vm.cool(SYS);
            vm.prank(SYS);
            uint256 g = gasleft();
            rx.react(r);
            g -= gasleft();
            if (g > worst) worst = g;
        }
        emit log_named_uint("worst react() gas", worst);
        assertLe(worst, vm.parseJsonUint(cfg, ".model.max_gas"));
        assertLe(vm.parseJsonUint(cfg, ".model.max_gas"), 900_000);
    }
}
