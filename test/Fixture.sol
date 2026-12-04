// SPDX-License-Identifier: MIT
pragma solidity ^0.8.29;

import {Test} from "forge-std/Test.sol";
import {TestToken} from "../src/TestToken.sol";
import {SarafPool} from "../src/SarafPool.sol";
import {ModelRegistry} from "../src/ModelRegistry.sol";
import {IERC20Min} from "../src/IERC20Min.sol";
import {MockProxy} from "./mocks/MockProxy.sol";

/// @notice Shared deployment built from config/saraf.json (tiers, initial tier, reserves, max_params) and
///         config/model.json (canonical weights), wired to a mock callback proxy.
abstract contract Fixture is Test {
    string cfg;
    string modelCfg;
    TestToken t0;
    TestToken t1;
    SarafPool pool;
    ModelRegistry registry;
    MockProxy proxy;
    uint16[] fees;
    uint8 initialTier;
    address rvm = makeAddr("reactive");
    address alice = makeAddr("alice");

    function setUp() public virtual {
        cfg = vm.readFile("config/saraf.json");
        modelCfg = vm.readFile("config/model.json");
        uint256 n;
        while (vm.keyExistsJson(cfg, string.concat(".fees.tiers[", vm.toString(n), "]"))) {
            fees.push(uint16(vm.parseJsonUint(cfg, string.concat(".fees.tiers[", vm.toString(n), "].fee_bps"))));
            ++n;
        }
        initialTier = uint8(vm.parseJsonUint(cfg, ".fees.initial_tier"));
        uint256 supply = vm.parseJsonUint(cfg, ".pool.token_supply");
        t0 = new TestToken("Saraf Test Alpha", "SRA", supply, address(this));
        t1 = new TestToken("Saraf Test Beta", "SRB", supply, address(this));
        proxy = new MockProxy();
        pool = new SarafPool(address(proxy), rvm, IERC20Min(address(t0)), IERC20Min(address(t1)), fees, initialTier);
        registry = new ModelRegistry(address(proxy), rvm, vm.parseJsonUint(cfg, ".model.max_params"));
        t0.approve(address(pool), type(uint256).max);
        t1.approve(address(pool), type(uint256).max);
        pool.addLiquidity(
            vm.parseJsonUint(cfg, ".pool.initial_reserve0"), vm.parseJsonUint(cfg, ".pool.initial_reserve1")
        );
        t0.transfer(alice, supply / 4);
        t1.transfer(alice, supply / 4);
        vm.startPrank(alice);
        t0.approve(address(pool), type(uint256).max);
        t1.approve(address(pool), type(uint256).max);
        vm.stopPrank();
    }

    function _weights() internal view returns (bytes memory) {
        return vm.parseJsonBytes(modelCfg, ".canonical_hex");
    }

    function _setFee(uint8 newTier, uint64 decision) internal {
        vm.prank(address(proxy));
        pool.setFee(rvm, newTier, decision);
    }
}
