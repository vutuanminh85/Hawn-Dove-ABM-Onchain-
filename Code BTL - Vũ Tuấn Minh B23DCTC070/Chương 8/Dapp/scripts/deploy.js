const fs = require("fs");
const path = require("path");
const { ethers, network } = require("hardhat");

async function main() {
  const [deployer] = await ethers.getSigners();
  console.log("Network:", network.name);
  console.log("Deploying with account:", deployer.address);

  const MockUSDC = await ethers.getContractFactory("MockUSDC");
  const usdc = await MockUSDC.deploy();
  const usdcDeployTx = usdc.deploymentTransaction();
  await usdc.waitForDeployment();
  const usdcReceipt = usdcDeployTx ? await usdcDeployTx.wait() : null;
  const usdcAddr = await usdc.getAddress();
  console.log("MockUSDC deployed at:", usdcAddr);

  const INITIAL_MINT = 10_000_000n * 1_000_000n;
  const mintTx = await usdc.mint(deployer.address, INITIAL_MINT);
  const mintReceipt = await mintTx.wait();

  const payoffs = {
    vUnits: 3_052_733_333n,
    cUnits: 19_869_374_500n,
    uHHUnits: -8_408_320_583n,
    uHDUnits: 3_052_733_333n,
    uDHUnits: 0n,
    uDDUnits: 1_526_366_667n,
  };

  const tierCapitals = {
    k0Small: 39_738_749_000n,
    k0Mid: 63_278_109_253n,
    k0Large: 658_315_057_716n,
  };

  const HawkDoveArena = await ethers.getContractFactory("HawkDoveArena");
  const arena = await HawkDoveArena.deploy(
    usdcAddr,
    payoffs,
    tierCapitals,
    120,
    120,
    deployer.address
  );
  const arenaDeployTx = arena.deploymentTransaction();
  await arena.waitForDeployment();
  const arenaReceipt = arenaDeployTx ? await arenaDeployTx.wait() : null;
  const arenaAddr = await arena.getAddress();
  console.log("HawkDoveArena deployed at:", arenaAddr);

  const RESERVE = 1_000_000n * 1_000_000n;
  const approveTx = await usdc.approve(arenaAddr, RESERVE);
  await approveTx.wait();
  const fundTx = await arena.fundRewardPool(RESERVE);
  const fundReceipt = await fundTx.wait();

  const outDir = path.join(__dirname, "..", "deployments");
  fs.mkdirSync(outDir, { recursive: true });
  const fileName = network.name === "baseSepolia" ? "base_sepolia.json" : `${network.name}.json`;
  const outPath = path.join(outDir, fileName);

  const payload = {
    network: network.name,
    chainId: Number((await ethers.provider.getNetwork()).chainId),
    deployer: deployer.address,
    mockUSDC: usdcAddr,
    mockUSDCDeployTxHash: usdcDeployTx ? usdcDeployTx.hash : null,
    mockUSDCDeployGasUsed: usdcReceipt ? usdcReceipt.gasUsed.toString() : null,
    mintTxHash: mintTx.hash,
    mintGasUsed: mintReceipt ? mintReceipt.gasUsed.toString() : null,
    hawkDoveArena: arenaAddr,
    hawkDoveArenaDeployTxHash: arenaDeployTx ? arenaDeployTx.hash : null,
    hawkDoveArenaDeployGasUsed: arenaReceipt ? arenaReceipt.gasUsed.toString() : null,
    fundRewardPoolTxHash: fundTx.hash,
    fundRewardPoolGasUsed: fundReceipt ? fundReceipt.gasUsed.toString() : null,
    commitDuration: 120,
    revealDuration: 120,
  };

  fs.writeFileSync(outPath, JSON.stringify(payload, null, 2));
  console.log("Deployment saved to:", outPath);
}

main().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
