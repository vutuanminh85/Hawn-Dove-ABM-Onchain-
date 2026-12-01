import { ethers } from "ethers";
import MockUSDCArtifact from "../../../artifacts/contracts/MockUSDC.sol/MockUSDC.json";
import HawkDoveArenaArtifact from "../../../artifacts/contracts/HawkDoveArena.sol/HawkDoveArena.json";

export const TARGET_CHAIN_ID = 84532;
export const TARGET_CHAIN_HEX = "0x14a34";
export const TARGET_RPC_URL =
  process.env.NEXT_PUBLIC_BASE_SEPOLIA_RPC_URL || "https://sepolia.base.org";

export const MOCK_USDC_ADDRESS =
  process.env.NEXT_PUBLIC_MOCK_USDC_ADDRESS ||
  "0xCF2bb46D7167D92e70230B57e232Cf5ae75530B6";

export const ARENA_ADDRESS =
  process.env.NEXT_PUBLIC_ARENA_ADDRESS ||
  "0x31A0e2a86445a98DBFD05cE8393d16518C87dd96";

export const EXPLORER_BASE = "https://sepolia.basescan.org";

export const MOCK_USDC_ABI = MockUSDCArtifact.abi;
export const ARENA_ABI = HawkDoveArenaArtifact.abi;

export const DEFILLAMA_PARAMS = {
  V_USD: "$3,052.73",
  V_UNITS: "3,052,733,333",
  C_USD: "$19,869.37",
  C_UNITS: "19,869,374,500",
  P_STAR_PCT: "15.36%",
  P_OBS_PCT: "45.00%",
  U_HH_USD: "-$8,408.32",
  U_HD_USD: "+$3,052.73",
  U_DH_USD: "$0.00",
  U_DD_USD: "+$1,526.37",
};

export const TIER_OPTIONS = [
  {
    id: 0,
    label: "SMALL",
    desc: "Nhỏ (Bottom 25%)",
    usd: "$39,738.75",
    units: 39_738_749_000n,
  },
  {
    id: 1,
    label: "MID",
    desc: "Vừa (Mid 50%)",
    usd: "$63,278.11",
    units: 63_278_109_253n,
  },
  {
    id: 2,
    label: "LARGE",
    desc: "Lớn (Top 25%)",
    usd: "$658,315.06",
    units: 658_315_057_716n,
  },
] as const;

export interface SlotInfo {
  slotId: number;
  player: string;
  tier: number;
  capital: bigint;
  bankrupt: boolean;
  committed: boolean;
  revealed: boolean;
  strategy: number;
}

export interface OnchainEventLog {
  id: string;
  eventName: string;
  blockNumber: number;
  txHash: string;
  summary: string;
}

export function shortenAddress(addr: string): string {
  if (!addr || addr.length < 10) return addr;
  return `${addr.slice(0, 6)}...${addr.slice(-4)}`;
}

export function formatUSDC(baseUnits: bigint): string {
  const negative = baseUnits < 0n;
  const abs = negative ? -baseUnits : baseUnits;
  const whole = abs / 1_000_000n;
  const cents = (abs % 1_000_000n) / 10_000n;
  const wholeStr = whole.toString().replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  const centsStr = cents.toString().padStart(2, "0");
  return `${negative ? "-" : ""}$${wholeStr}.${centsStr}`;
}

export function makeCommitHash(
  strategy: number,
  salt: string,
  player: string,
  roundNum: bigint
): string {
  return ethers.solidityPackedKeccak256(
    ["uint8", "bytes32", "address", "uint256"],
    [strategy, salt, player, roundNum]
  );
}

export function getCommitStorageKey(
  roundNum: bigint,
  slotId: number,
  player: string
): string {
  return `hd_commit_${ARENA_ADDRESS.toLowerCase()}_r${roundNum.toString()}_s${slotId}_${player.toLowerCase()}`;
}
