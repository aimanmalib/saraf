// SPDX-License-Identifier: MIT
pragma solidity ^0.8.29;

import {Test} from "forge-std/Test.sol";
import {SarafPool} from "../src/SarafPool.sol";
import {ModelRegistry} from "../src/ModelRegistry.sol";
import {SarafReactive} from "../src/SarafReactive.sol";

/// @notice The demo and measuring scripts filter logs by the topics written in config/saraf.json (Python's stdlib
///         has no keccak). This test recomputes every one and ties it to the contracts' own events, so a renamed
///         event or a typo in config turns the suite red.
contract ConfigTopicsTest is Test {
    string internal json;

    function setUp() public {
        json = vm.readFile(string.concat(vm.projectRoot(), "/config/saraf.json"));
    }

    function _topic(string memory sig) internal view returns (bytes32) {
        return vm.parseJsonBytes32(json, string.concat(".topics['", sig, "']"));
    }

    function test_configTopicsAreTheEventSignatures() public view {
        string[] memory keys = vm.parseJsonKeys(json, ".topics");
        assertEq(keys.length, 9);
        for (uint256 i; i < keys.length; ++i) {
            assertEq(_topic(keys[i]), keccak256(bytes(keys[i])), keys[i]);
        }
    }

    function test_configTopicsAreTheContractsEvents() public view {
        assertEq(_topic("SwapObserved(uint112,uint112,uint256,bool,uint64)"), SarafPool.SwapObserved.selector);
        assertEq(_topic("FeeTierChanged(uint8,uint16,uint64)"), SarafPool.FeeTierChanged.selector);
        assertEq(_topic("ModelPublished(uint32,bytes32,bytes)"), ModelRegistry.ModelPublished.selector);
        assertEq(_topic("ModelActivated(uint32,bytes32)"), ModelRegistry.ModelActivated.selector);
        assertEq(_topic("Decision(uint256,uint64,int256[],int256[],uint8,bytes32)"), SarafReactive.Decision.selector);
        assertEq(_topic("FeeChangeRequested(uint256,uint64,uint8)"), SarafReactive.FeeChangeRequested.selector);
        assertEq(_topic("FeeChangeRefused(uint256,uint64,uint8)"), SarafReactive.FeeChangeRefused.selector);
        assertEq(_topic("ModelSwitched(uint32,bytes32,uint256)"), SarafReactive.ModelSwitched.selector);
        assertEq(_topic("ModelRejected(uint32,uint8,uint256)"), SarafReactive.ModelRejected.selector);
    }

    /// The read-only real-swap replay (scripts/replay_real.py) filters Uniswap V2 logs by these two topics.
    function test_replayTopicsAreTheEventSignatures() public view {
        string[] memory keys = vm.parseJsonKeys(json, ".real_replay.topics");
        assertEq(keys.length, 2);
        for (uint256 i; i < keys.length; ++i) {
            bytes32 got = vm.parseJsonBytes32(json, string.concat(".real_replay.topics['", keys[i], "']"));
            assertEq(got, keccak256(bytes(keys[i])), keys[i]);
        }
    }
}
