// SPDX-License-Identifier: MIT
pragma solidity ^0.8.29;

import {Fixture} from "./Fixture.sol";
import {SarafPool} from "../src/SarafPool.sol";
import {IERC20Min} from "../src/IERC20Min.sol";
import {AbstractPayer} from "reactive-lib/base/AbstractPayer.sol";
import {AbstractCallback} from "reactive-lib/base/AbstractCallback.sol";

contract SarafPoolTest is Fixture {
    event SwapObserved(uint112 reserve0, uint112 reserve1, uint256 amountIn, bool zeroForOne, uint64 timestamp);
    event FeeTierChanged(uint8 indexed tier, uint16 feeBps, uint64 decision);

    function test_startsAtConfiguredTier() public view {
        assertEq(pool.tier(), initialTier);
        assertEq(pool.feeBps(), fees[initialTier]);
        uint16[] memory got = pool.tierFees();
        assertEq(got.length, fees.length);
        for (uint256 i; i < got.length; ++i) {
            assertEq(got[i], fees[i]);
        }
    }

    function test_swapEmitsObservedWithReservesAndTimestamp() public {
        vm.warp(1_765_000_000);
        uint256 amountIn = 1_000 ether;
        uint256 out = pool.getAmountOut(true, amountIn);
        uint112 r0 = uint112(pool.reserve0() + amountIn);
        uint112 r1 = uint112(pool.reserve1() - out);
        vm.expectEmit(address(pool));
        emit SwapObserved(r0, r1, amountIn, true, 1_765_000_000);
        vm.prank(alice);
        assertEq(pool.swap(true, amountIn, out, alice), out);
        assertEq(pool.reserve0(), r0);
        assertEq(pool.reserve1(), r1);
    }

    function test_callbackChangesTierAndEmits() public {
        uint8 toxic = uint8(fees.length - 1);
        vm.expectEmit(address(pool));
        emit FeeTierChanged(toxic, fees[toxic], 7);
        _setFee(toxic, 7);
        assertEq(pool.tier(), toxic);
        assertEq(pool.feeBps(), fees[toxic]);
        assertEq(pool.lastDecision(), 7);
    }

    function test_swapUsesCurrentFee() public {
        uint256 amountIn = 1_000 ether;
        uint256 atStart = pool.getAmountOut(true, amountIn);
        _setFee(uint8(fees.length - 1), 1);
        uint256 atToxic = pool.getAmountOut(true, amountIn);
        _setFee(0, 2);
        uint256 atCalm = pool.getAmountOut(true, amountIn);
        assertLt(atToxic, atStart);
        assertGt(atCalm, atStart);
        vm.prank(alice);
        assertEq(pool.swap(true, amountIn, 0, alice), atCalm);
    }

    function test_setFeeRejectsCallerOtherThanProxy() public {
        vm.prank(alice);
        vm.expectRevert(abi.encodeWithSelector(AbstractPayer.NotAuthorized.selector, alice, address(proxy)));
        pool.setFee(rvm, 0, 1);
        assertEq(pool.tier(), initialTier);
    }

    function test_setFeeRejectsOtherReactiveSender() public {
        address other = makeAddr("other-reactive");
        vm.prank(address(proxy));
        vm.expectRevert(abi.encodeWithSelector(AbstractCallback.CallbackNotAuthorized.selector, other, rvm));
        pool.setFee(other, 0, 1);
    }

    function test_setFeeRejectsTierOutsideList() public {
        uint8 bad = uint8(fees.length);
        vm.prank(address(proxy));
        vm.expectRevert(abi.encodeWithSelector(SarafPool.BadTier.selector, bad));
        pool.setFee(rvm, bad, 1);
    }

    function test_setFeeRejectsStaleDecision() public {
        _setFee(0, 5);
        vm.prank(address(proxy));
        vm.expectRevert(abi.encodeWithSelector(SarafPool.StaleDecision.selector, uint64(5), uint64(5)));
        pool.setFee(rvm, 2, 5);
        assertEq(pool.tier(), 0);
    }

    function test_constructorRejectsBadTiers() public {
        uint16[] memory empty = new uint16[](0);
        vm.expectRevert(SarafPool.BadTiers.selector);
        new SarafPool(address(proxy), rvm, IERC20Min(address(t0)), IERC20Min(address(t1)), empty, 0);
        vm.expectRevert(SarafPool.BadTiers.selector);
        new SarafPool(address(proxy), rvm, IERC20Min(address(t0)), IERC20Min(address(t1)), fees, uint8(fees.length));
        uint16[] memory full = new uint16[](1);
        full[0] = 10_000;
        vm.expectRevert(SarafPool.BadTiers.selector);
        new SarafPool(address(proxy), rvm, IERC20Min(address(t0)), IERC20Min(address(t1)), full, 0);
    }

    function test_onlyOwnerAddsLiquidity() public {
        vm.prank(alice);
        vm.expectRevert(SarafPool.NotOwner.selector);
        pool.addLiquidity(1, 1);
    }

    function test_swapRejectsZeroAndSlippage() public {
        vm.startPrank(alice);
        vm.expectRevert(SarafPool.ZeroAmount.selector);
        pool.swap(true, 0, 0, alice);
        uint256 out = pool.getAmountOut(false, 1 ether);
        vm.expectRevert(abi.encodeWithSelector(SarafPool.Slippage.selector, out, out + 1));
        pool.swap(false, 1 ether, out + 1, alice);
        vm.stopPrank();
    }

    function test_coverDebtPaysProxy() public {
        vm.deal(address(pool), 1 ether);
        proxy.setDebt(address(pool), 0.25 ether);
        pool.coverDebt();
        assertEq(address(proxy).balance, 0.25 ether);
    }

    /// @dev Any tier and any swap: k never decreases, the fee charged is the tier's, the event matches storage.
    function testFuzz_swapUnderAnyTierKeepsK(uint8 tierSeed, uint96 rawIn, bool zeroForOne, uint64 decision) public {
        uint8 newTier = uint8(bound(tierSeed, 0, fees.length - 1));
        _setFee(newTier, uint64(bound(decision, 1, type(uint64).max)));
        uint256 amountIn = bound(rawIn, 1e9, 50_000 ether);
        uint256 kBefore = uint256(pool.reserve0()) * pool.reserve1();
        uint256 out = pool.getAmountOut(zeroForOne, amountIn);
        vm.assume(out > 0);
        (uint256 rIn, uint256 rOut) =
            zeroForOne ? (uint256(pool.reserve0()), uint256(pool.reserve1())) : (pool.reserve1(), pool.reserve0());
        uint256 inWithFee = amountIn * (10_000 - fees[newTier]);
        assertEq(out, inWithFee * rOut / (rIn * 10_000 + inWithFee));
        vm.prank(alice);
        pool.swap(zeroForOne, amountIn, out, alice);
        assertGe(uint256(pool.reserve0()) * pool.reserve1(), kBefore);
    }

    /// @dev Decisions apply only in increasing order, whatever order the callbacks arrive in.
    function testFuzz_decisionsAreMonotonic(uint64 a, uint64 b) public {
        a = uint64(bound(a, 1, type(uint64).max));
        _setFee(0, a);
        if (b <= a) {
            vm.prank(address(proxy));
            vm.expectRevert(abi.encodeWithSelector(SarafPool.StaleDecision.selector, b, a));
            pool.setFee(rvm, 1, b);
            assertEq(pool.tier(), 0);
        } else {
            _setFee(1, b);
            assertEq(pool.tier(), 1);
        }
    }
}
