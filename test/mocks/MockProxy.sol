// SPDX-License-Identifier: MIT
pragma solidity ^0.8.29;

import {IPayable} from "reactive-lib/interfaces/IPayable.sol";

/// @notice Test double for the Base Sepolia callback proxy: it only needs an address and a debt figure.
contract MockProxy is IPayable {
    mapping(address => uint256) public override debt;

    function setDebt(address c, uint256 amount) external {
        debt[c] = amount;
    }

    receive() external payable override {}
}
