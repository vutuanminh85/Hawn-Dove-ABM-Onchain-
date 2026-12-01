"use client";

import React from "react";
import { Wallet, Coins, ExternalLink, RefreshCw } from "lucide-react";
import {
  ARENA_ADDRESS,
  EXPLORER_BASE,
  MOCK_USDC_ADDRESS,
  TARGET_CHAIN_ID,
  formatUSDC,
  shortenAddress,
} from "@/lib/contracts";

interface Props {
  account: string | null;
  chainId: number | null;
  ethBalance: string;
  usdcBalance: bigint;
  isBusy: boolean;
  onConnect: () => void;
  onClaimFaucet: () => void;
  onRefresh: () => void;
}

export default function HeaderWalletBar({
  account,
  chainId,
  ethBalance,
  usdcBalance,
  isBusy,
  onConnect,
  onClaimFaucet,
  onRefresh,
}: Props) {
  const isWrongNetwork = account !== null && chainId !== TARGET_CHAIN_ID;

  return (
    <header className="border-b border-slate-800 bg-slate-900/90 backdrop-blur">
      <div className="mx-auto flex max-w-7xl flex-col gap-4 px-4 py-4 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <div className="flex items-center gap-2.5">
            <span className="inline-flex items-center rounded-full bg-indigo-500/15 px-2.5 py-0.5 text-xs font-semibold text-indigo-300 ring-1 ring-indigo-500/30">
              Base Sepolia · Chain 84532
            </span>
            <span className="inline-flex items-center rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-xs font-semibold text-emerald-300 ring-1 ring-emerald-500/30">
              mUSDC (6 decimals)
            </span>
          </div>
          <h1 className="mt-1.5 text-xl font-bold tracking-tight text-white sm:text-2xl">
            Hawk-Dove DEX Arena — Mô phỏng Chiến tranh Giá On-chain
          </h1>
          <div className="mt-1 flex flex-wrap items-center gap-4 text-xs text-slate-400">
            <a
              href={`${EXPLORER_BASE}/address/${MOCK_USDC_ADDRESS}`}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 hover:text-indigo-300"
            >
              MockUSDC: <span className="font-mono text-slate-300">{shortenAddress(MOCK_USDC_ADDRESS)}</span>
              <ExternalLink className="h-3 w-3" />
            </a>
            <a
              href={`${EXPLORER_BASE}/address/${ARENA_ADDRESS}`}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 hover:text-indigo-300"
            >
              HawkDoveArena: <span className="font-mono text-slate-300">{shortenAddress(ARENA_ADDRESS)}</span>
              <ExternalLink className="h-3 w-3" />
            </a>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {account && (
            <>
              <div className="rounded-lg border border-slate-700 bg-slate-800/80 px-3 py-1.5 text-xs">
                <div className="text-slate-400">Số dư ví</div>
                <div className="font-mono font-semibold text-slate-100">
                  {Number(ethBalance).toFixed(4)} Base Sepolia ETH · {formatUSDC(usdcBalance)} mUSDC
                </div>
              </div>

              <button
                type="button"
                onClick={onClaimFaucet}
                disabled={isBusy || isWrongNetwork}
                className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-2 text-xs font-semibold text-white transition hover:bg-emerald-500 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Coins className="h-4 w-4" />
                Claim Faucet 1,000,000 mUSDC
              </button>
            </>
          )}

          <button
            type="button"
            onClick={onRefresh}
            title="Làm mới dữ liệu on-chain"
            className="inline-flex items-center justify-center rounded-lg border border-slate-700 bg-slate-800 p-2 text-slate-300 transition hover:bg-slate-700 hover:text-white"
          >
            <RefreshCw className="h-4 w-4" />
          </button>

          <button
            type="button"
            onClick={onConnect}
            className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-xs font-semibold transition ${
              isWrongNetwork
                ? "bg-amber-600 text-white hover:bg-amber-500"
                : "bg-indigo-600 text-white hover:bg-indigo-500"
            }`}
          >
            <Wallet className="h-4 w-4" />
            {!account
              ? "Kết nối MetaMask"
              : isWrongNetwork
              ? "Chuyển sang Base Sepolia"
              : shortenAddress(account)}
          </button>
        </div>
      </div>
    </header>
  );
}
