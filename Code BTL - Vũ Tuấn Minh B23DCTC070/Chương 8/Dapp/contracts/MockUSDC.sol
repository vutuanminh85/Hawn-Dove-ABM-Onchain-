// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {ERC20} from "@openzeppelin/contracts/token/ERC20/ERC20.sol";

/**
 * @title MockUSDC
 * @notice Testnet ERC-20 token representing calibrated USD values (6 decimals)
 *         for the Hawk-Dove DEX price war research arena.
 */
contract MockUSDC is ERC20 {
    constructor() ERC20("Mock USD Coin (DEX Research)", "mUSDC") {}

    /**
     * @notice Matches real USDC precision (1 mUSDC = 10^6 base units).
     */
    function decimals() public pure override returns (uint8) {
        return 6;
    }

    /**
     * @notice Public testnet faucet mint function to fund researcher/agent wallets.
     * @param to Recipient address.
     * @param amount Amount in base units (6 decimals).
     */
    function mint(address to, uint256 amount) external {
        _mint(to, amount);
    }
}
