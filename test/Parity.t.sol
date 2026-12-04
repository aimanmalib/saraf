// SPDX-License-Identifier: MIT
pragma solidity ^0.8.29;

import {Vm} from "forge-std/Vm.sol";
import {ReactiveFixture} from "./ReactiveFixture.sol";
import {SarafPool} from "../src/SarafPool.sol";

/// @notice Bit-exact parity with the Python reference (`test/fixtures/parity.json`, written by `python3 -m model.build`):
///         every vector through the deployed contract's network, and raw event streams through `react()` with the
///         features, tier and hysteresis callbacks Python computed.
contract ParityTest is ReactiveFixture {
    /// @dev Keys in alphabetical order: Foundry decodes JSON objects into structs by sorted key.
    struct Vec {
        int256[] logits;
        uint256 tier;
        int256[] x;
    }

    bytes32 constant DECISION = keccak256("Decision(uint256,uint64,int256[],int256[],uint8,bytes32)");
    string fixture;

    function setUp() public override {
        super.setUp();
        fixture = vm.readFile("test/fixtures/parity.json");
    }

    function test_fixtureIsForTheConfiguredModel() public view {
        assertEq(vm.parseJsonBytes32(fixture, ".model_sha256"), rx.modelHash());
        assertEq(rx.modelHash(), vm.parseJsonBytes32(modelCfg, ".sha256"));
    }

    function test_everyVectorMatchesPythonBitForBit() public view {
        Vec[] memory v = abi.decode(vm.parseJson(fixture, ".vectors"), (Vec[]));
        assertGe(v.length, 1000, "fixture too small");
        assertEq(v.length, vm.parseJsonUint(fixture, ".count"));
        for (uint256 n; n < v.length; ++n) {
            (int256[] memory logits, uint8 tier) = rx.infer(v[n].x);
            assertEq(logits, v[n].logits, string.concat("logits differ at vector ", vm.toString(n)));
            assertEq(tier, v[n].tier, string.concat("tier differs at vector ", vm.toString(n)));
        }
    }

    function test_eventStreamsMatchPython() public {
        uint256 streams;
        while (vm.keyExistsJson(fixture, string.concat(".streams[", vm.toString(streams), "]"))) {
            rx = _deploy(_weights()); // fresh feature and hysteresis state per stream
            _checkStream(string.concat(".streams[", vm.toString(streams), "]"));
            ++streams;
        }
        assertGe(streams, 1);
    }

    struct Stream {
        string[] r0;
        string[] r1;
        string[] amt;
        bool[] zfo;
        uint256[] ts;
        int256[] feats;
        uint256[] tiers;
        int256[] cb;
    }

    function _stream(string memory key) internal view returns (Stream memory s) {
        s.r0 = vm.parseJsonStringArray(fixture, string.concat(key, ".reserve0"));
        s.r1 = vm.parseJsonStringArray(fixture, string.concat(key, ".reserve1"));
        s.amt = vm.parseJsonStringArray(fixture, string.concat(key, ".amount_in"));
        s.zfo = vm.parseJsonBoolArray(fixture, string.concat(key, ".zero_for_one"));
        s.ts = vm.parseJsonUintArray(fixture, string.concat(key, ".timestamp"));
        s.feats = vm.parseJsonIntArray(fixture, string.concat(key, ".features"));
        s.tiers = vm.parseJsonUintArray(fixture, string.concat(key, ".tier"));
        s.cb = vm.parseJsonIntArray(fixture, string.concat(key, ".callback_tier"));
    }

    function _checkStream(string memory key) internal {
        Stream memory s = _stream(key);
        uint256 callbacks = sys.callbackCount();
        for (uint256 k; k < s.r0.length; ++k) {
            vm.recordLogs();
            _react(
                _swapLog(
                    uint112(vm.parseUint(s.r0[k])),
                    uint112(vm.parseUint(s.r1[k])),
                    vm.parseUint(s.amt[k]),
                    s.zfo[k],
                    uint64(s.ts[k]),
                    k + 1
                )
            );
            _checkEvent(s, k, key);
            if (s.cb[k] < 0) {
                assertEq(sys.callbackCount(), callbacks, "unexpected callback");
                continue;
            }
            assertEq(sys.callbackCount(), ++callbacks, "missing callback");
            assertEq(
                sys.callbackAt(callbacks - 1).payload,
                abi.encodeCall(SarafPool.setFee, (address(0), uint8(uint256(s.cb[k])), uint64(k + 1)))
            );
        }
    }

    function _checkEvent(Stream memory s, uint256 k, string memory key) internal view {
        (int256[] memory x,, uint8 tier) = _decision(vm.getRecordedLogs());
        string memory at = string.concat(key, " event ", vm.toString(k));
        for (uint256 i; i < x.length; ++i) {
            assertEq(x[i], s.feats[x.length * k + i], string.concat(at, ": feature differs"));
        }
        assertEq(tier, s.tiers[k], string.concat(at, ": tier differs"));
    }

    function _decision(Vm.Log[] memory logs) internal pure returns (int256[] memory x, int256[] memory lo, uint8 t) {
        for (uint256 i; i < logs.length; ++i) {
            if (logs[i].topics[0] != DECISION) continue;
            (x, lo, t,) = abi.decode(logs[i].data, (int256[], int256[], uint8, bytes32));
            return (x, lo, t);
        }
        revert("no Decision event");
    }
}
