// SPDX-License-Identifier: MIT
pragma solidity ^0.8.29;

/// @notice The ERC-20 subset Saraf needs.
interface IERC20Min {
    function balanceOf(address account) external view returns (uint256);
    function approve(address spender, uint256 value) external returns (bool);
    function transfer(address to, uint256 value) external returns (bool);
    function transferFrom(address from, address to, uint256 value) external returns (bool);
}
