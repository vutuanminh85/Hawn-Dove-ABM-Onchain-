// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Test} from "forge-std/Test.sol";
import {MockUSDC} from "../contracts/MockUSDC.sol";
import {HawkDoveArena} from "../contracts/HawkDoveArena.sol";

contract HawkDoveArenaTest is Test {
    MockUSDC public usdc;
    HawkDoveArena public arena;

    address public owner = makeAddr("owner");
    address[9] public players;

    int256 constant V_UNITS = 3_052_733_333;
    int256 constant C_UNITS = 19_869_374_500;
    int256 constant U_HH = -8_408_320_583;
    int256 constant U_HD = 3_052_733_333;
    int256 constant U_DH = 0;
    int256 constant U_DD = 1_526_366_667;

    uint256 constant K0_SMALL = 39_738_749_000;
    uint256 constant K0_MID = 63_278_109_253;
    uint256 constant K0_LARGE = 658_315_057_716;

    uint256 constant COMMIT_DURATION = 120;
    uint256 constant REVEAL_DURATION = 120;

    function setUp() public {
        vm.startPrank(owner);
        usdc = new MockUSDC();

        HawkDoveArena.PayoffConfig memory payoffs = HawkDoveArena.PayoffConfig({
            vUnits: V_UNITS,
            cUnits: C_UNITS,
            uHHUnits: U_HH,
            uHDUnits: U_HD,
            uDHUnits: U_DH,
            uDDUnits: U_DD
        });

        HawkDoveArena.TierCapitalConfig memory tiers = HawkDoveArena.TierCapitalConfig({
            k0Small: K0_SMALL,
            k0Mid: K0_MID,
            k0Large: K0_LARGE
        });

        arena = new HawkDoveArena(
            address(usdc),
            payoffs,
            tiers,
            COMMIT_DURATION,
            REVEAL_DURATION,
            owner
        );

        usdc.mint(owner, 10_000_000 * 1e6);
        usdc.approve(address(arena), 1_000_000 * 1e6);
        arena.fundRewardPool(1_000_000 * 1e6);
        vm.stopPrank();

        for (uint8 i = 0; i < 9; i++) {
            players[i] = makeAddr(string.concat("player", vm.toString(i)));
            usdc.mint(players[i], 1_000_000 * 1e6);
            vm.prank(players[i]);
            usdc.approve(address(arena), type(uint256).max);
        }
    }

    function test_InitialParameters() public view {
        assertEq(usdc.decimals(), 6);
        assertEq(usdc.name(), "Mock USD Coin (DEX Research)");
        assertEq(usdc.symbol(), "mUSDC");

        (int256 v, int256 c, int256 hh, int256 hd, int256 dh, int256 dd) = arena.payoffs();
        assertEq(v, V_UNITS);
        assertEq(c, C_UNITS);
        assertEq(hh, U_HH);
        assertEq(hd, U_HD);
        assertEq(dh, U_DH);
        assertEq(dd, U_DD);

        assertEq(arena.getTierCapital(HawkDoveArena.Tier.SMALL), K0_SMALL);
        assertEq(arena.getTierCapital(HawkDoveArena.Tier.MID), K0_MID);
        assertEq(arena.getTierCapital(HawkDoveArena.Tier.LARGE), K0_LARGE);
        assertEq(arena.round(), 1);
        assertEq(uint8(arena.currentPhase()), uint8(HawkDoveArena.Phase.COMMIT));
    }

    function test_JoinSlot() public {
        vm.expectEmit(true, true, false, true);
        emit HawkDoveArena.SlotJoined(0, players[0], HawkDoveArena.Tier.SMALL, K0_SMALL);

        vm.prank(players[0]);
        arena.joinSlot(0, HawkDoveArena.Tier.SMALL);

        HawkDoveArena.SlotState memory s0 = arena.getSlot(0);
        assertEq(s0.player, players[0]);
        assertEq(uint8(s0.tier), uint8(HawkDoveArena.Tier.SMALL));
        assertEq(s0.capital, int256(K0_SMALL));
        assertFalse(s0.bankrupt);

        // Joining an already occupied slot must revert
        vm.prank(players[1]);
        vm.expectRevert(abi.encodeWithSelector(HawkDoveArena.SlotOccupied.selector, 0));
        arena.joinSlot(0, HawkDoveArena.Tier.MID);
    }

    function test_CommitRevealValid() public {
        vm.prank(players[0]);
        arena.joinSlot(0, HawkDoveArena.Tier.MID);

        bytes32 salt = keccak256("secret-salt-0");
        uint256 r = arena.round();
        bytes32 commitHash = keccak256(abi.encodePacked(uint8(1), salt, players[0], r));

        vm.expectEmit(true, true, true, true);
        emit HawkDoveArena.StrategyCommitted(r, 0, players[0], commitHash);
        vm.prank(players[0]);
        arena.commitStrategy(0, commitHash);

        vm.warp(block.timestamp + COMMIT_DURATION + 1);
        assertEq(uint8(arena.currentPhase()), uint8(HawkDoveArena.Phase.REVEAL));

        vm.expectEmit(true, true, true, true);
        emit HawkDoveArena.StrategyRevealed(r, 0, players[0], 1);
        vm.prank(players[0]);
        arena.revealStrategy(0, 1, salt);
    }

    function test_RejectInvalidHashOrWrongSalt() public {
        vm.prank(players[0]);
        arena.joinSlot(0, HawkDoveArena.Tier.MID);

        bytes32 salt = keccak256("correct-salt");
        bytes32 wrongSalt = keccak256("wrong-salt");
        bytes32 commitHash = keccak256(abi.encodePacked(uint8(1), salt, players[0], arena.round()));

        vm.prank(players[0]);
        arena.commitStrategy(0, commitHash);

        vm.warp(block.timestamp + COMMIT_DURATION + 1);

        // Wrong salt
        vm.prank(players[0]);
        vm.expectRevert(HawkDoveArena.HashMismatch.selector);
        arena.revealStrategy(0, 1, wrongSalt);

        // Wrong strategy
        vm.prank(players[0]);
        vm.expectRevert(HawkDoveArena.HashMismatch.selector);
        arena.revealStrategy(0, 0, salt);
    }

    function test_NoRevealPenalty() public {
        vm.prank(players[0]);
        arena.joinSlot(0, HawkDoveArena.Tier.SMALL);

        bytes32 commitHash = keccak256(abi.encodePacked(uint8(0), keccak256("salt0"), players[0], arena.round()));
        vm.prank(players[0]);
        arena.commitStrategy(0, commitHash);

        // Warp past revealDeadline without revealing
        vm.warp(block.timestamp + COMMIT_DURATION + REVEAL_DURATION + 1);
        arena.settleRound();

        HawkDoveArena.SlotState memory s0 = arena.getSlot(0);
        assertEq(s0.capital, int256(K0_SMALL) + U_HH);
        assertEq(arena.round(), 2);
        assertEq(uint8(arena.currentPhase()), uint8(HawkDoveArena.Phase.COMMIT));
    }

    function test_PayoffEightMooreNeighborsSignedInt256() public {
        // Fill all 9 slots: slots 0..3 = HAWK (1), slots 4..8 = DOVE (0)
        for (uint8 i = 0; i < 9; i++) {
            vm.prank(players[i]);
            arena.joinSlot(i, HawkDoveArena.Tier.LARGE);
        }

        uint256 r = arena.round();
        bytes32[9] memory salts;
        uint8[9] memory strats;

        for (uint8 i = 0; i < 9; i++) {
            strats[i] = i < 4 ? 1 : 0;
            salts[i] = keccak256(abi.encodePacked("salt", i));
            bytes32 h = keccak256(abi.encodePacked(strats[i], salts[i], players[i], r));
            vm.prank(players[i]);
            arena.commitStrategy(i, h);
        }

        vm.warp(block.timestamp + COMMIT_DURATION + 1);
        for (uint8 i = 0; i < 9; i++) {
            vm.prank(players[i]);
            arena.revealStrategy(i, strats[i], salts[i]);
        }

        vm.warp(block.timestamp + REVEAL_DURATION + 1);
        vm.expectEmit(true, false, false, true);
        emit HawkDoveArena.RoundSettled(r, 4, 5, 0);
        arena.settleRound();

        // Slot 0 (HAWK) has 3 HAWK neighbors and 5 DOVE neighbors:
        // (3 * (-8408320583) + 5 * 3052733333) / 8 = (-25224961749 + 15263666665) / 8 = -1245161885
        int256 expectedHawkPayoff = (3 * U_HH + 5 * U_HD) / 8;
        assertEq(arena.getSlot(0).capital, int256(K0_LARGE) + expectedHawkPayoff);

        // Slot 4 (DOVE) has 4 HAWK neighbors and 4 DOVE neighbors:
        // (4 * 0 + 4 * 1526366667) / 8 = 763183333
        int256 expectedDovePayoff = (4 * U_DH + 4 * U_DD) / 8;
        assertEq(arena.getSlot(4).capital, int256(K0_LARGE) + expectedDovePayoff);

        // Automatically transitioned to round 2 COMMIT
        assertEq(arena.round(), 2);
        assertEq(uint8(arena.currentPhase()), uint8(HawkDoveArena.Phase.COMMIT));
    }

    function test_FirmBankruptWhenCapitalNonPositive() public {
        vm.prank(players[0]);
        arena.joinSlot(0, HawkDoveArena.Tier.SMALL);

        // 5 rounds of unrevealed penalty: 39_738_749_000 + 5 * (-8_408_320_583) = -2_302_853_915 <= 0
        for (uint256 k = 0; k < 4; k++) {
            bytes32 h = keccak256(abi.encodePacked(uint8(1), bytes32(k), players[0], arena.round()));
            vm.prank(players[0]);
            arena.commitStrategy(0, h);
            vm.warp(block.timestamp + COMMIT_DURATION + REVEAL_DURATION + 1);
            arena.settleRound();
            assertFalse(arena.getSlot(0).bankrupt);
        }

        // Round 5 triggers bankruptcy
        uint256 r5 = arena.round();
        bytes32 h5 = keccak256(abi.encodePacked(uint8(1), bytes32(uint256(4)), players[0], r5));
        vm.prank(players[0]);
        arena.commitStrategy(0, h5);
        vm.warp(block.timestamp + COMMIT_DURATION + REVEAL_DURATION + 1);

        int256 expectedFinal = int256(K0_SMALL) + 5 * U_HH;
        assertLe(expectedFinal, 0);

        vm.expectEmit(true, true, true, true);
        emit HawkDoveArena.FirmBankrupt(r5, 0, players[0], expectedFinal);
        arena.settleRound();

        HawkDoveArena.SlotState memory s0 = arena.getSlot(0);
        assertTrue(s0.bankrupt);
        assertEq(s0.capital, expectedFinal);

        // Bankrupt player cannot commit or withdraw
        vm.prank(players[0]);
        vm.expectRevert(abi.encodeWithSelector(HawkDoveArena.SlotIsBankrupt.selector, 0));
        arena.commitStrategy(0, keccak256("next"));

        vm.prank(players[0]);
        vm.expectRevert(abi.encodeWithSelector(HawkDoveArena.SlotIsBankrupt.selector, 0));
        arena.withdrawCapital(0);
    }

    function test_WithdrawCapitalForSurvivor() public {
        vm.prank(players[0]);
        arena.joinSlot(0, HawkDoveArena.Tier.MID);
        vm.prank(players[1]);
        arena.joinSlot(1, HawkDoveArena.Tier.MID);

        // Both play DOVE in round 1 -> each earns +U_DD (+1,526.366667 mUSDC)
        uint256 r = arena.round();
        bytes32 s0 = keccak256("s0");
        bytes32 s1 = keccak256("s1");

        vm.prank(players[0]);
        arena.commitStrategy(0, keccak256(abi.encodePacked(uint8(0), s0, players[0], r)));
        vm.prank(players[1]);
        arena.commitStrategy(1, keccak256(abi.encodePacked(uint8(0), s1, players[1], r)));

        vm.warp(block.timestamp + COMMIT_DURATION + 1);
        vm.prank(players[0]);
        arena.revealStrategy(0, 0, s0);
        vm.prank(players[1]);
        arena.revealStrategy(1, 0, s1);

        vm.warp(block.timestamp + REVEAL_DURATION + 1);
        arena.settleRound();

        uint256 balBefore = usdc.balanceOf(players[0]);
        uint256 expectedWithdraw = K0_MID + uint256(U_DD);

        vm.expectEmit(true, true, false, true);
        emit HawkDoveArena.CapitalWithdrawn(0, players[0], expectedWithdraw);

        vm.prank(players[0]);
        arena.withdrawCapital(0);

        assertEq(usdc.balanceOf(players[0]), balBefore + expectedWithdraw);
        assertEq(arena.getSlot(0).player, address(0));
    }

    function test_UpdateDurationsOnlyOwner() public {
        vm.prank(players[0]);
        vm.expectRevert();
        arena.updateDurations(60, 60);

        vm.prank(owner);
        arena.updateDurations(300, 180);
        assertEq(arena.commitDuration(), 300);
        assertEq(arena.revealDuration(), 180);
    }
}
