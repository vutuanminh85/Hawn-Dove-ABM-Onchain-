// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Script, console2} from "forge-std/Script.sol";
import {MockUSDC} from "../contracts/MockUSDC.sol";
import {HawkDoveArena} from "../contracts/HawkDoveArena.sol";

/**
 * @title DeployHawkDove
 * @notice Deploys MockUSDC and HawkDoveArena to Base Sepolia with calibrated
 *         DefiLlama real-USD parameters (mUSDC, 6 decimals).
 */
contract DeployHawkDove is Script {
    uint256 internal constant INITIAL_MINT = 10_000_000 * 1e6; // 10,000,000 mUSDC
    uint256 internal constant ARENA_REWARD_RESERVE = 1_000_000 * 1e6; // 1,000,000 mUSDC

    function run() external {
        uint256 deployerPrivateKey = vm.envUint("PRIVATE_KEY");
        address deployer = vm.addr(deployerPrivateKey);

        vm.startBroadcast(deployerPrivateKey);

        MockUSDC usdc = new MockUSDC();
        usdc.mint(deployer, INITIAL_MINT);

        HawkDoveArena.PayoffConfig memory payoffs = HawkDoveArena.PayoffConfig({
            vUnits: 3_052_733_333,
            cUnits: 19_869_374_500,
            uHHUnits: -8_408_320_583,
            uHDUnits: 3_052_733_333,
            uDHUnits: 0,
            uDDUnits: 1_526_366_667
        });

        HawkDoveArena.TierCapitalConfig memory tierCapitals = HawkDoveArena.TierCapitalConfig({
            k0Small: 39_738_749_000,
            k0Mid: 63_278_109_253,
            k0Large: 658_315_057_716
        });

        HawkDoveArena arena = new HawkDoveArena(
            address(usdc),
            payoffs,
            tierCapitals,
            120, // commitDuration (seconds)
            120, // revealDuration (seconds)
            deployer
        );

        // Fund reward reserve so positive Dove/Hawk payoffs remain withdrawable
        usdc.approve(address(arena), ARENA_REWARD_RESERVE);
        arena.fundRewardPool(ARENA_REWARD_RESERVE);

        vm.stopBroadcast();

        console2.log("Deployer     :", deployer);
        console2.log("MockUSDC     :", address(usdc));
        console2.log("HawkDoveArena:", address(arena));

        string memory obj = "deployment";
        vm.serializeString(obj, "network", "base-sepolia");
        vm.serializeUint(obj, "chainId", block.chainid);
        vm.serializeAddress(obj, "deployer", deployer);
        vm.serializeAddress(obj, "mockUSDC", address(usdc));
        vm.serializeAddress(obj, "hawkDoveArena", address(arena));
        vm.serializeUint(obj, "commitDuration", 120);
        vm.serializeUint(obj, "revealDuration", 120);
        vm.serializeUint(obj, "initialMintBaseUnits", INITIAL_MINT);
        string memory finalJson = vm.serializeString(
            obj,
            "broadcastTxLog",
            "broadcast/Deploy.s.sol/84532/run-latest.json"
        );

        vm.writeJson(finalJson, "deployments/base_sepolia.json");
    }
}
