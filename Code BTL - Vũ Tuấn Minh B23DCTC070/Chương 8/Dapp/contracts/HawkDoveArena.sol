// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {IERC20} from "@openzeppelin/contracts/token/ERC20/IERC20.sol";
import {SafeERC20} from "@openzeppelin/contracts/token/ERC20/utils/SafeERC20.sol";
import {Ownable} from "@openzeppelin/contracts/access/Ownable.sol";
import {ReentrancyGuard} from "@openzeppelin/contracts/utils/ReentrancyGuard.sol";

/**
 * @title HawkDoveArena
 * @notice On-chain 3x3 Torus Moore-neighborhood Hawk-Dove game calibrated with
 *         empirical DefiLlama DEX data in real USD (mUSDC, 6 decimals).
 * @dev Implements commit-reveal anti-front-running, signed int256 capital accounting,
 *      no-reveal penalties, bankruptcy detection, and safe capital withdrawal.
 */
contract HawkDoveArena is Ownable, ReentrancyGuard {
    using SafeERC20 for IERC20;

    uint8 public constant GRID_SIZE = 3;
    uint8 public constant TOTAL_SLOTS = 9;

    enum Strategy {
        DOVE, // 0: Maintain standard AMM fee / peaceful equilibrium
        HAWK  // 1: Aggressive fee war / LP fee rebate
    }

    enum Tier {
        SMALL, // 0: Small_Bottom25
        MID,   // 1: Mid_50
        LARGE  // 2: Large_Top25
    }

    enum Phase {
        COMMIT,
        REVEAL,
        SETTLED
    }

    struct PayoffConfig {
        int256 vUnits;   // Daily fee surplus V (mUSDC base units)
        int256 cUnits;   // Direct conflict cost C (mUSDC base units)
        int256 uHHUnits; // (V - C) / 2
        int256 uHDUnits; // V
        int256 uDHUnits; // 0
        int256 uDDUnits; // V / 2
    }

    struct TierCapitalConfig {
        uint256 k0Small;
        uint256 k0Mid;
        uint256 k0Large;
    }

    struct SlotState {
        address player;
        Tier tier;
        int256 capital;
        bool bankrupt;
    }

    struct RoundMove {
        bytes32 commitHash;
        bool committed;
        bool revealed;
        Strategy strategy;
    }

    IERC20 public immutable mUSDC;
    PayoffConfig public payoffs;
    TierCapitalConfig public tierCapitals;

    uint256 public round;
    Phase public phase;
    uint256 public commitDuration;
    uint256 public revealDuration;
    uint256 public commitDeadline;
    uint256 public revealDeadline;

    mapping(uint8 => SlotState) public slots;
    mapping(uint256 => mapping(uint8 => RoundMove)) public roundMoves;

    event SlotJoined(uint8 indexed slotId, address indexed player, Tier tier, uint256 initialCapital);
    event StrategyCommitted(uint256 indexed round, uint8 indexed slotId, address indexed player, bytes32 commitHash);
    event StrategyRevealed(uint256 indexed round, uint8 indexed slotId, address indexed player, uint8 strategy);
    event RoundSettled(uint256 indexed round, uint8 hawkCount, uint8 doveCount, uint8 bankruptCount);
    event FirmBankrupt(uint256 indexed round, uint8 indexed slotId, address indexed player, int256 finalCapital);
    event CapitalWithdrawn(uint8 indexed slotId, address indexed player, uint256 amount);
    event DurationsUpdated(uint256 commitDuration, uint256 revealDuration);
    event RewardPoolFunded(address indexed funder, uint256 amount);

    error InvalidSlot(uint8 slotId);
    error SlotOccupied(uint8 slotId);
    error NotSlotPlayer(uint8 slotId);
    error SlotIsBankrupt(uint8 slotId);
    error InvalidPhase(Phase expected, Phase actual);
    error AlreadyCommitted();
    error InvalidCommitHash();
    error NotCommitted();
    error AlreadyRevealed();
    error InvalidStrategy(uint8 strategy);
    error HashMismatch();
    error RevealDeadlineNotReached();
    error InvalidDurations();
    error PendingCommitInRound();
    error NoPositiveCapital();
    error InsufficientArenaLiquidity(uint256 available, uint256 required);

    constructor(
        address mUSDCAddress,
        PayoffConfig memory _payoffs,
        TierCapitalConfig memory _tierCapitals,
        uint256 _commitDuration,
        uint256 _revealDuration,
        address initialOwner
    ) Ownable(initialOwner) {
        if (_commitDuration == 0 || _revealDuration == 0) revert InvalidDurations();

        mUSDC = IERC20(mUSDCAddress);
        payoffs = _payoffs;
        tierCapitals = _tierCapitals;
        commitDuration = _commitDuration;
        revealDuration = _revealDuration;

        round = 1;
        phase = Phase.COMMIT;
        commitDeadline = block.timestamp + _commitDuration;
        revealDeadline = commitDeadline + _revealDuration;
    }

    /**
     * @notice Returns the effective current lifecycle phase of the active round.
     */
    function currentPhase() public view returns (Phase) {
        if (phase == Phase.SETTLED) {
            return Phase.SETTLED;
        }
        if (block.timestamp <= commitDeadline) {
            return Phase.COMMIT;
        }
        return Phase.REVEAL;
    }

    /**
     * @notice Updates commit and reveal phase durations (takes effect on next round).
     */
    function updateDurations(uint256 newCommitDuration, uint256 newRevealDuration) external onlyOwner {
        if (newCommitDuration == 0 || newRevealDuration == 0) revert InvalidDurations();
        commitDuration = newCommitDuration;
        revealDuration = newRevealDuration;
        emit DurationsUpdated(newCommitDuration, newRevealDuration);
    }

    /**
     * @notice Funds the arena with mUSDC reserves to back positive net Dove/Hawk payoffs.
     */
    function fundRewardPool(uint256 amount) external nonReentrant {
        mUSDC.safeTransferFrom(msg.sender, address(this), amount);
        emit RewardPoolFunded(msg.sender, amount);
    }

    /**
     * @notice Joins an empty slot (0..8) by depositing the tier's calibrated initial capital.
     */
    function joinSlot(uint8 slotId, Tier tier) external nonReentrant {
        if (slotId >= TOTAL_SLOTS) revert InvalidSlot(slotId);
        SlotState storage s = slots[slotId];
        if (s.player != address(0)) revert SlotOccupied(slotId);

        uint256 k0 = getTierCapital(tier);
        mUSDC.safeTransferFrom(msg.sender, address(this), k0);

        s.player = msg.sender;
        s.tier = tier;
        s.capital = int256(k0);
        s.bankrupt = false;

        emit SlotJoined(slotId, msg.sender, tier, k0);
    }

    /**
     * @notice Commits a hashed strategy during the COMMIT phase.
     * @dev Hash must equal keccak256(abi.encodePacked(strategy, salt, msg.sender, round)).
     */
    function commitStrategy(uint8 slotId, bytes32 commitHash) external {
        if (slotId >= TOTAL_SLOTS) revert InvalidSlot(slotId);
        if (commitHash == bytes32(0)) revert InvalidCommitHash();

        SlotState storage s = slots[slotId];
        if (s.player != msg.sender) revert NotSlotPlayer(slotId);
        if (s.bankrupt) revert SlotIsBankrupt(slotId);

        Phase effectivePhase = currentPhase();
        if (effectivePhase != Phase.COMMIT) revert InvalidPhase(Phase.COMMIT, effectivePhase);

        RoundMove storage move = roundMoves[round][slotId];
        if (move.committed) revert AlreadyCommitted();

        move.commitHash = commitHash;
        move.committed = true;

        emit StrategyCommitted(round, slotId, msg.sender, commitHash);
    }

    /**
     * @notice Reveals the committed strategy and salt during the REVEAL phase.
     */
    function revealStrategy(uint8 slotId, uint8 strategy, bytes32 salt) external {
        if (slotId >= TOTAL_SLOTS) revert InvalidSlot(slotId);
        if (strategy > uint8(Strategy.HAWK)) revert InvalidStrategy(strategy);

        SlotState storage s = slots[slotId];
        if (s.player != msg.sender) revert NotSlotPlayer(slotId);
        if (s.bankrupt) revert SlotIsBankrupt(slotId);

        Phase effectivePhase = currentPhase();
        if (effectivePhase != Phase.REVEAL) revert InvalidPhase(Phase.REVEAL, effectivePhase);
        if (block.timestamp > revealDeadline) revert InvalidPhase(Phase.REVEAL, Phase.SETTLED);

        if (phase == Phase.COMMIT) {
            phase = Phase.REVEAL;
        }

        RoundMove storage move = roundMoves[round][slotId];
        if (!move.committed) revert NotCommitted();
        if (move.revealed) revert AlreadyRevealed();

        bytes32 expectedHash = keccak256(abi.encodePacked(strategy, salt, msg.sender, round));
        if (expectedHash != move.commitHash) revert HashMismatch();

        move.revealed = true;
        move.strategy = Strategy(strategy);

        emit StrategyRevealed(round, slotId, msg.sender, strategy);
    }

    /**
     * @notice Settles the current round after revealDeadline:
     *         - Computes 8-Moore-neighbor payoffs for revealed players
     *         - Penalizes committed-but-unrevealed players with payoffs.uHHUnits
     *         - Marks bankruptcies when capital <= 0 and emits FirmBankrupt
     *         - Transitions through SETTLED and automatically opens round + 1 in COMMIT phase
     */
    function settleRound() external {
        if (block.timestamp <= revealDeadline) revert RevealDeadlineNotReached();

        uint256 settledRound = round;
        phase = Phase.SETTLED;

        uint8[9] memory effectiveStrategies;
        bool[9] memory participates;
        uint8 hawkCount = 0;
        uint8 doveCount = 0;

        for (uint8 i = 0; i < TOTAL_SLOTS; i++) {
            SlotState storage s = slots[i];
            if (s.player == address(0) || s.bankrupt) continue;

            RoundMove storage move = roundMoves[settledRound][i];
            if (!move.committed) continue;

            participates[i] = true;
            if (move.revealed) {
                effectiveStrategies[i] = uint8(move.strategy);
            } else {
                // Committed but failed to reveal in time -> treated as Hawk
                effectiveStrategies[i] = uint8(Strategy.HAWK);
            }

            if (effectiveStrategies[i] == uint8(Strategy.HAWK)) {
                hawkCount++;
            } else {
                doveCount++;
            }
        }

        int256[9] memory roundPayoffs;
        for (uint8 i = 0; i < TOTAL_SLOTS; i++) {
            if (!participates[i]) continue;

            RoundMove storage move = roundMoves[settledRound][i];
            if (!move.revealed) {
                // Unrevealed penalty: direct conflict loss u_HH
                roundPayoffs[i] = payoffs.uHHUnits;
                continue;
            }

            uint8[8] memory nbrs = getMooreNeighbors(i);
            uint256 activeNbrs = 0;
            uint256 nHawks = 0;
            uint256 nDoves = 0;

            for (uint8 k = 0; k < 8; k++) {
                uint8 j = nbrs[k];
                if (!participates[j]) continue;
                activeNbrs++;
                if (effectiveStrategies[j] == uint8(Strategy.HAWK)) {
                    nHawks++;
                } else {
                    nDoves++;
                }
            }

            if (activeNbrs == 0) {
                roundPayoffs[i] = 0;
            } else if (effectiveStrategies[i] == uint8(Strategy.HAWK)) {
                roundPayoffs[i] =
                    (int256(nHawks) * payoffs.uHHUnits + int256(nDoves) * payoffs.uHDUnits) /
                    int256(activeNbrs);
            } else {
                roundPayoffs[i] =
                    (int256(nHawks) * payoffs.uDHUnits + int256(nDoves) * payoffs.uDDUnits) /
                    int256(activeNbrs);
            }
        }

        uint8 bankruptCount = 0;
        for (uint8 i = 0; i < TOTAL_SLOTS; i++) {
            if (!participates[i]) continue;

            SlotState storage s = slots[i];
            s.capital += roundPayoffs[i];
            if (s.capital <= 0) {
                s.bankrupt = true;
                bankruptCount++;
                emit FirmBankrupt(settledRound, i, s.player, s.capital);
            }
        }

        emit RoundSettled(settledRound, hawkCount, doveCount, bankruptCount);

        // Automatically advance to next round in COMMIT phase
        round = settledRound + 1;
        phase = Phase.COMMIT;
        commitDeadline = block.timestamp + commitDuration;
        revealDeadline = commitDeadline + revealDuration;
    }

    /**
     * @notice Allows a surviving slot player (not bankrupt, capital > 0, no active round commit)
     *         to withdraw their remaining capital in mUSDC and vacate the slot.
     */
    function withdrawCapital(uint8 slotId) external nonReentrant {
        if (slotId >= TOTAL_SLOTS) revert InvalidSlot(slotId);
        SlotState storage s = slots[slotId];
        if (s.player != msg.sender) revert NotSlotPlayer(slotId);
        if (s.bankrupt) revert SlotIsBankrupt(slotId);
        if (s.capital <= 0) revert NoPositiveCapital();
        if (roundMoves[round][slotId].committed) revert PendingCommitInRound();

        uint256 amount = uint256(s.capital);
        uint256 balance = mUSDC.balanceOf(address(this));
        if (balance < amount) revert InsufficientArenaLiquidity(balance, amount);

        delete slots[slotId];
        mUSDC.safeTransfer(msg.sender, amount);

        emit CapitalWithdrawn(slotId, msg.sender, amount);
    }

    /**
     * @notice Returns the 8 Moore neighbors on the 3x3 Torus grid for a given slotId (0..8).
     */
    function getMooreNeighbors(uint8 slotId) public pure returns (uint8[8] memory neighbors) {
        if (slotId >= TOTAL_SLOTS) revert InvalidSlot(slotId);
        uint8 r = slotId / GRID_SIZE;
        uint8 c = slotId % GRID_SIZE;
        uint8 idx = 0;

        for (uint8 dr = 0; dr < 3; dr++) {
            for (uint8 dc = 0; dc < 3; dc++) {
                // dr=1, dc=1 corresponds to offset (0, 0) -> self
                if (dr == 1 && dc == 1) continue;
                uint8 nr = (r + dr + GRID_SIZE - 1) % GRID_SIZE;
                uint8 nc = (c + dc + GRID_SIZE - 1) % GRID_SIZE;
                neighbors[idx] = nr * GRID_SIZE + nc;
                idx++;
            }
        }
    }

    /**
     * @notice Returns the calibrated initial capital (mUSDC base units) for a given tier.
     */
    function getTierCapital(Tier tier) public view returns (uint256) {
        if (tier == Tier.SMALL) return tierCapitals.k0Small;
        if (tier == Tier.MID) return tierCapitals.k0Mid;
        return tierCapitals.k0Large;
    }

    /**
     * @notice Helper to compute commitHash consistently with reveal verification.
     */
    function computeCommitHash(
        uint8 strategy,
        bytes32 salt,
        address player,
        uint256 roundNumber
    ) external pure returns (bytes32) {
        return keccak256(abi.encodePacked(strategy, salt, player, roundNumber));
    }

    /**
     * @notice Returns full slot state for frontend/DApp polling.
     */
    function getSlot(uint8 slotId) external view returns (SlotState memory) {
        if (slotId >= TOTAL_SLOTS) revert InvalidSlot(slotId);
        return slots[slotId];
    }
}
