// SPDX-License-Identifier: MIT
pragma solidity ^0.8.29;

/// @notice Test double for the Reactive system contract (0x8888…8888 on Lasna). Installed with `vm.etch`; records
///         every subscription and callback request so tests can compare exact arguments. Pattern from the author's
///         earlier Sekejap entry (MIT).
contract MockSystem {
    struct Sub {
        uint256 chainId;
        address contract_;
        uint256 topic0;
        uint256 topic1;
        uint256 topic2;
        uint256 topic3;
    }

    struct CallbackConfiguration_V_1_0 {
        uint256 chainId;
        address recipient;
        uint64 gasLimit;
        bytes payload;
    }

    Sub[] public subscribed;
    CallbackConfiguration_V_1_0[] internal _callbacks;
    bool public failCallback;
    mapping(address => uint256) public debt;

    function setFailCallback(bool v) external {
        failCallback = v;
    }

    function subscribe(uint256 a, address b, uint256 c, uint256 d, uint256 e, uint256 f) external {
        subscribed.push(Sub(a, b, c, d, e, f));
    }

    function requestCallbackV_1_0(CallbackConfiguration_V_1_0 memory cfg) external {
        if (failCallback) revert("callback refused");
        _callbacks.push(cfg);
    }

    function subscribedCount() external view returns (uint256) {
        return subscribed.length;
    }

    function callbackCount() external view returns (uint256) {
        return _callbacks.length;
    }

    function callbackAt(uint256 i) external view returns (CallbackConfiguration_V_1_0 memory) {
        return _callbacks[i];
    }

    receive() external payable {
        debt[msg.sender] -= msg.value < debt[msg.sender] ? msg.value : debt[msg.sender];
    }
}
