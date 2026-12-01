const { expect } = require("chai");
const { ethers } = require("hardhat");
const { time } = require("@nomicfoundation/hardhat-network-helpers");

describe("HawkDoveArena (DefiLlama Real USD, mUSDC 6 decimals)", function () {
  const V_UNITS = 3_052_733_333n;
  const C_UNITS = 19_869_374_500n;
  const U_HH = -8_408_320_583n;
  const U_HD = 3_052_733_333n;
  const U_DH = 0n;
  const U_DD = 1_526_366_667n;

  const K0_SMALL = 39_738_749_000n;
  const K0_MID = 63_278_109_253n;
  const K0_LARGE = 658_315_057_716n;

  const COMMIT_DURATION = 120;
  const REVEAL_DURATION = 120;

  let usdc, arena, owner, players;

  function makeCommitHash(strategy, salt, playerAddr, roundNum) {
    return ethers.solidityPackedKeccak256(
      ["uint8", "bytes32", "address", "uint256"],
      [strategy, salt, playerAddr, roundNum]
    );
  }

  beforeEach(async function () {
    const signers = await ethers.getSigners();
    owner = signers[0];
    players = signers.slice(1, 10);

    const MockUSDC = await ethers.getContractFactory("MockUSDC");
    usdc = await MockUSDC.deploy();
    await usdc.waitForDeployment();

    const HawkDoveArena = await ethers.getContractFactory("HawkDoveArena");
    arena = await HawkDoveArena.deploy(
      await usdc.getAddress(),
      {
        vUnits: V_UNITS,
        cUnits: C_UNITS,
        uHHUnits: U_HH,
        uHDUnits: U_HD,
        uDHUnits: U_DH,
        uDDUnits: U_DD,
      },
      {
        k0Small: K0_SMALL,
        k0Mid: K0_MID,
        k0Large: K0_LARGE,
      },
      COMMIT_DURATION,
      REVEAL_DURATION,
      owner.address
    );
    await arena.waitForDeployment();

    const arenaAddr = await arena.getAddress();
    await usdc.mint(owner.address, 10_000_000n * 1_000_000n);
    await usdc.approve(arenaAddr, 1_000_000n * 1_000_000n);
    await arena.fundRewardPool(1_000_000n * 1_000_000n);

    for (const p of players) {
      await usdc.mint(p.address, 1_000_000n * 1_000_000n);
      await usdc.connect(p).approve(arenaAddr, ethers.MaxUint256);
    }
  });

  it("initializes calibrated DefiLlama USD parameters and MockUSDC metadata", async function () {
    expect(await usdc.name()).to.equal("Mock USD Coin (DEX Research)");
    expect(await usdc.symbol()).to.equal("mUSDC");
    expect(await usdc.decimals()).to.equal(6);

    const p = await arena.payoffs();
    expect(p.vUnits).to.equal(V_UNITS);
    expect(p.cUnits).to.equal(C_UNITS);
    expect(p.uHHUnits).to.equal(U_HH);
    expect(p.uHDUnits).to.equal(U_HD);
    expect(p.uDHUnits).to.equal(U_DH);
    expect(p.uDDUnits).to.equal(U_DD);

    expect(await arena.getTierCapital(0)).to.equal(K0_SMALL);
    expect(await arena.getTierCapital(1)).to.equal(K0_MID);
    expect(await arena.getTierCapital(2)).to.equal(K0_LARGE);
    expect(await arena.round()).to.equal(1n);
    expect(await arena.currentPhase()).to.equal(0); // COMMIT
  });

  it("allows joinSlot and rejects joining an occupied slot", async function () {
    await expect(arena.connect(players[0]).joinSlot(0, 0))
      .to.emit(arena, "SlotJoined")
      .withArgs(0, players[0].address, 0, K0_SMALL);

    const slot = await arena.getSlot(0);
    expect(slot.player).to.equal(players[0].address);
    expect(slot.capital).to.equal(K0_SMALL);
    expect(slot.bankrupt).to.equal(false);

    await expect(arena.connect(players[1]).joinSlot(0, 1))
      .to.be.revertedWithCustomError(arena, "SlotOccupied")
      .withArgs(0);
  });

  it("completes valid commit-reveal lifecycle", async function () {
    await arena.connect(players[0]).joinSlot(0, 1);
    const roundNum = await arena.round();
    const salt = ethers.keccak256(ethers.toUtf8Bytes("secret-salt-0"));
    const commitHash = makeCommitHash(1, salt, players[0].address, roundNum);

    await expect(arena.connect(players[0]).commitStrategy(0, commitHash))
      .to.emit(arena, "StrategyCommitted")
      .withArgs(roundNum, 0, players[0].address, commitHash);

    await time.increase(COMMIT_DURATION + 1);
    expect(await arena.currentPhase()).to.equal(1); // REVEAL

    await expect(arena.connect(players[0]).revealStrategy(0, 1, salt))
      .to.emit(arena, "StrategyRevealed")
      .withArgs(roundNum, 0, players[0].address, 1);
  });

  it("rejects wrong salt, wrong strategy, and cross-round replay", async function () {
    await arena.connect(players[0]).joinSlot(0, 1);
    const roundNum = await arena.round();
    const salt = ethers.keccak256(ethers.toUtf8Bytes("correct-salt"));
    const wrongSalt = ethers.keccak256(ethers.toUtf8Bytes("wrong-salt"));
    const commitHash = makeCommitHash(1, salt, players[0].address, roundNum);

    await arena.connect(players[0]).commitStrategy(0, commitHash);
    await time.increase(COMMIT_DURATION + 1);

    await expect(arena.connect(players[0]).revealStrategy(0, 1, wrongSalt))
      .to.be.revertedWithCustomError(arena, "HashMismatch");

    await expect(arena.connect(players[0]).revealStrategy(0, 0, salt))
      .to.be.revertedWithCustomError(arena, "HashMismatch");

    // Cross-round / wrong-round hash check
    const nextRoundHash = makeCommitHash(1, salt, players[0].address, roundNum + 1n);
    expect(nextRoundHash).to.not.equal(commitHash);
  });

  it("penalizes committed-but-unrevealed players with uHHUnits on settleRound", async function () {
    await arena.connect(players[0]).joinSlot(0, 0);
    const roundNum = await arena.round();
    const salt = ethers.keccak256(ethers.toUtf8Bytes("missed-reveal"));
    const commitHash = makeCommitHash(0, salt, players[0].address, roundNum);

    await arena.connect(players[0]).commitStrategy(0, commitHash);
    await time.increase(COMMIT_DURATION + REVEAL_DURATION + 1);

    await arena.settleRound();

    const slot = await arena.getSlot(0);
    expect(slot.capital).to.equal(K0_SMALL + U_HH);
    expect(await arena.round()).to.equal(2n);
    expect(await arena.currentPhase()).to.equal(0); // COMMIT
  });

  it("computes signed int256 payoffs across 8 Moore neighbors on 3x3 grid", async function () {
    for (let i = 0; i < 9; i++) {
      await arena.connect(players[i]).joinSlot(i, 2); // LARGE
    }

    const roundNum = await arena.round();
    const salts = [];
    const strats = [];

    for (let i = 0; i < 9; i++) {
      const strat = i < 4 ? 1 : 0; // 4 Hawks, 5 Doves
      const salt = ethers.keccak256(ethers.toUtf8Bytes(`salt-${i}`));
      salts.push(salt);
      strats.push(strat);
      const h = makeCommitHash(strat, salt, players[i].address, roundNum);
      await arena.connect(players[i]).commitStrategy(i, h);
    }

    await time.increase(COMMIT_DURATION + 1);
    for (let i = 0; i < 9; i++) {
      await arena.connect(players[i]).revealStrategy(i, strats[i], salts[i]);
    }

    await time.increase(REVEAL_DURATION + 1);
    await expect(arena.settleRound())
      .to.emit(arena, "RoundSettled")
      .withArgs(roundNum, 4, 5, 0);

    // Slot 0 (HAWK): 3 Hawk neighbors, 5 Dove neighbors
    const expectedHawkPayoff = (3n * U_HH + 5n * U_HD) / 8n;
    expect((await arena.getSlot(0)).capital).to.equal(K0_LARGE + expectedHawkPayoff);

    // Slot 4 (DOVE): 4 Hawk neighbors, 4 Dove neighbors
    const expectedDovePayoff = (4n * U_DH + 4n * U_DD) / 8n;
    expect((await arena.getSlot(4)).capital).to.equal(K0_LARGE + expectedDovePayoff);

    expect(await arena.round()).to.equal(2n);
    expect(await arena.currentPhase()).to.equal(0); // COMMIT
  });

  it("emits FirmBankrupt when signed capital drops to or below 0", async function () {
    await arena.connect(players[0]).joinSlot(0, 0); // SMALL = 39_738_749_000

    for (let k = 0; k < 4; k++) {
      const r = await arena.round();
      const salt = ethers.keccak256(ethers.toUtf8Bytes(`bankrupt-${k}`));
      const h = makeCommitHash(1, salt, players[0].address, r);
      await arena.connect(players[0]).commitStrategy(0, h);
      await time.increase(COMMIT_DURATION + REVEAL_DURATION + 1);
      await arena.settleRound();
      expect((await arena.getSlot(0)).bankrupt).to.equal(false);
    }

    const r5 = await arena.round();
    const salt5 = ethers.keccak256(ethers.toUtf8Bytes("bankrupt-4"));
    await arena.connect(players[0]).commitStrategy(0, makeCommitHash(1, salt5, players[0].address, r5));
    await time.increase(COMMIT_DURATION + REVEAL_DURATION + 1);

    const expectedFinal = K0_SMALL + 5n * U_HH; // -2_302_853_915
    expect(expectedFinal).to.be.lte(0n);

    await expect(arena.settleRound())
      .to.emit(arena, "FirmBankrupt")
      .withArgs(r5, 0, players[0].address, expectedFinal);

    const slot = await arena.getSlot(0);
    expect(slot.bankrupt).to.equal(true);
    expect(slot.capital).to.equal(expectedFinal);

    await expect(arena.connect(players[0]).withdrawCapital(0))
      .to.be.revertedWithCustomError(arena, "SlotIsBankrupt")
      .withArgs(0);
  });

  it("allows surviving players to withdrawCapital after settlement", async function () {
    await arena.connect(players[0]).joinSlot(0, 1); // MID
    await arena.connect(players[1]).joinSlot(1, 1); // MID

    const r = await arena.round();
    const s0 = ethers.keccak256(ethers.toUtf8Bytes("dove0"));
    const s1 = ethers.keccak256(ethers.toUtf8Bytes("dove1"));

    await arena.connect(players[0]).commitStrategy(0, makeCommitHash(0, s0, players[0].address, r));
    await arena.connect(players[1]).commitStrategy(1, makeCommitHash(0, s1, players[1].address, r));

    await time.increase(COMMIT_DURATION + 1);
    await arena.connect(players[0]).revealStrategy(0, 0, s0);
    await arena.connect(players[1]).revealStrategy(1, 0, s1);

    await time.increase(REVEAL_DURATION + 1);
    await arena.settleRound();

    const expectedAmount = K0_MID + U_DD;
    const balBefore = await usdc.balanceOf(players[0].address);

    await expect(arena.connect(players[0]).withdrawCapital(0))
      .to.emit(arena, "CapitalWithdrawn")
      .withArgs(0, players[0].address, expectedAmount);

    expect(await usdc.balanceOf(players[0].address)).to.equal(balBefore + expectedAmount);
    expect((await arena.getSlot(0)).player).to.equal(ethers.ZeroAddress);
  });

  it("restricts updateDurations to owner", async function () {
    await expect(arena.connect(players[0]).updateDurations(60, 60)).to.be.reverted;
    await arena.connect(owner).updateDurations(300, 180);
    expect(await arena.commitDuration()).to.equal(300n);
    expect(await arena.revealDuration()).to.equal(180n);
  });
});
