// SPDX-License-Identifier: MIT
pragma solidity ^0.8.29;

import {Fixture} from "./Fixture.sol";
import {ModelRegistry} from "../src/ModelRegistry.sol";
import {AbstractPayer} from "reactive-lib/base/AbstractPayer.sol";
import {AbstractCallback} from "reactive-lib/base/AbstractCallback.sol";

contract ModelRegistryTest is Fixture {
    event ModelPublished(uint32 indexed version, bytes32 sha256Hash, bytes weights);
    event ModelActivated(uint32 indexed version, bytes32 sha256Hash);

    function test_publishEmitsConfigHash() public {
        bytes memory w = _weights();
        bytes32 expected = vm.parseJsonBytes32(modelCfg, ".sha256");
        vm.expectEmit(address(registry));
        emit ModelPublished(1, expected, w);
        (uint32 version, bytes32 h) = registry.publish(w);
        assertEq(version, 1);
        assertEq(h, expected, "Solidity sha256 = Python canonical hash");
        assertEq(registry.modelHash(1), expected);
    }

    function test_publishOnlyOwner() public {
        bytes memory w = _weights();
        vm.prank(alice);
        vm.expectRevert(ModelRegistry.NotOwner.selector);
        registry.publish(w);
    }

    function test_publishRejectsMalformedWeights() public {
        bytes memory w = _weights();
        bytes memory shortW = new bytes(w.length - 4);
        for (uint256 i; i < shortW.length; ++i) {
            shortW[i] = w[i];
        }
        vm.expectRevert(ModelRegistry.BadWeights.selector);
        registry.publish(shortW);
        bytes memory oneLayer = hex"0105100000000000";
        vm.expectRevert(ModelRegistry.BadWeights.selector);
        registry.publish(oneLayer);
        bytes memory emptyLayer = bytes.concat(hex"03050003", hex"10");
        vm.expectRevert(ModelRegistry.BadWeights.selector);
        registry.publish(emptyLayer);
    }

    function test_publishRejectsOversizedModel() public {
        ModelRegistry tiny = new ModelRegistry(address(proxy), rvm, 10);
        bytes memory w = _weights();
        assertFalse(tiny.wellFormed(w));
        vm.expectRevert(ModelRegistry.BadWeights.selector);
        tiny.publish(w);
    }

    function test_activationRecordsActiveModel() public {
        (uint32 v, bytes32 h) = registry.publish(_weights());
        vm.expectEmit(address(registry));
        emit ModelActivated(v, h);
        vm.prank(address(proxy));
        registry.modelActivated(rvm, v, h);
        assertEq(registry.activeVersion(), v);
        assertEq(registry.activeHash(), h);
    }

    function test_activationRejectsCallerOtherThanProxy() public {
        (uint32 v, bytes32 h) = registry.publish(_weights());
        vm.prank(alice);
        vm.expectRevert(abi.encodeWithSelector(AbstractPayer.NotAuthorized.selector, alice, address(proxy)));
        registry.modelActivated(rvm, v, h);
    }

    function test_activationRejectsOtherReactiveSender() public {
        (uint32 v, bytes32 h) = registry.publish(_weights());
        address other = makeAddr("other-reactive");
        vm.prank(address(proxy));
        vm.expectRevert(abi.encodeWithSelector(AbstractCallback.CallbackNotAuthorized.selector, other, rvm));
        registry.modelActivated(other, v, h);
    }

    function test_activationRejectsUnknownOrStaleModel() public {
        bytes memory w = _weights();
        (uint32 v1, bytes32 h1) = registry.publish(w);
        bytes32 wrong = keccak256("not the model");
        vm.startPrank(address(proxy));
        vm.expectRevert(abi.encodeWithSelector(ModelRegistry.UnknownModel.selector, v1, wrong));
        registry.modelActivated(rvm, v1, wrong);
        vm.expectRevert(abi.encodeWithSelector(ModelRegistry.UnknownModel.selector, uint32(9), h1));
        registry.modelActivated(rvm, 9, h1);
        vm.stopPrank();
        (uint32 v2, bytes32 h2) = registry.publish(w);
        vm.startPrank(address(proxy));
        registry.modelActivated(rvm, v2, h2);
        vm.expectRevert(abi.encodeWithSelector(ModelRegistry.StaleModel.selector, v1, v2));
        registry.modelActivated(rvm, v1, h1);
        vm.stopPrank();
        assertEq(registry.activeVersion(), v2);
    }

    /// @dev Truncating or extending canonical weights by any number of bytes makes them malformed.
    function testFuzz_lengthMustMatchHeader(uint16 cut, bool extend) public view {
        bytes memory w = _weights();
        uint256 delta = bound(cut, 1, w.length - 1);
        uint256 len = extend ? w.length + delta : w.length - delta;
        bytes memory x = new bytes(len);
        for (uint256 i; i < len && i < w.length; ++i) {
            x[i] = w[i];
        }
        assertTrue(registry.wellFormed(w));
        assertFalse(registry.wellFormed(x));
    }
}
