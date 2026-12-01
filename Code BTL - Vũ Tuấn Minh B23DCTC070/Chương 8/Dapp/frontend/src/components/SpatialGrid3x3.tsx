"use client";

import React, { useState } from "react";
import { ethers } from "ethers";
import { Grid3X3, ShieldAlert, Bot, UserCheck, PlusCircle } from "lucide-react";
import { SlotInfo, TIER_OPTIONS, formatUSDC, shortenAddress } from "@/lib/contracts";

interface Props {
  slots: SlotInfo[];
  account: string | null;
  isBusy: boolean;
  onJoinSlot: (slotId: number, tier: number) => void;
}

export default function SpatialGrid3x3({
  slots,
  account,
  isBusy,
  onJoinSlot,
}: Props) {
  const [selectedTiers, setSelectedTiers] = useState<Record<number, number>>({});

  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 sm:p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Grid3X3 className="h-5 w-5 text-indigo-400" />
          <h2 className="text-base font-semibold text-white">
            Bàn đấu Lưới Không gian 3×3 (9 ô · 8 hàng xóm Moore)
          </h2>
        </div>
        <span className="text-xs text-slate-400">
          Ô trống cho phép chọn Tier vốn K₀ và gia nhập trực tiếp
        </span>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        {slots.map((slot) => {
          const isEmpty = slot.player === ethers.ZeroAddress;
          const isYou =
            !isEmpty &&
            account !== null &&
            slot.player.toLowerCase() === account.toLowerCase();
          const tierObj = TIER_OPTIONS[slot.tier] || TIER_OPTIONS[0];
          const chosenTier = selectedTiers[slot.slotId] ?? 0;

          let statusBadge = (
            <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-400">
              Chưa Commit
            </span>
          );
          if (slot.bankrupt) {
            statusBadge = (
              <span className="inline-flex items-center gap-1 rounded bg-rose-500/20 px-2 py-0.5 text-[11px] font-semibold text-rose-300">
                <ShieldAlert className="h-3 w-3" />
                Phá sản (Bankrupt)
              </span>
            );
          } else if (slot.revealed) {
            statusBadge =
              slot.strategy === 1 ? (
                <span className="rounded bg-rose-500/20 px-2 py-0.5 text-[11px] font-semibold text-rose-300">
                  Revealed: Diều hâu (H)
                </span>
              ) : (
                <span className="rounded bg-emerald-500/20 px-2 py-0.5 text-[11px] font-semibold text-emerald-300">
                  Revealed: Bồ câu (D)
                </span>
              );
          } else if (slot.committed) {
            statusBadge = (
              <span className="rounded bg-amber-500/20 px-2 py-0.5 text-[11px] font-semibold text-amber-300">
                Committed (Đã khóa)
              </span>
            );
          }

          return (
            <div
              key={slot.slotId}
              className={`flex flex-col justify-between rounded-xl border p-3.5 transition ${
                slot.bankrupt
                  ? "border-rose-900/70 bg-rose-950/20"
                  : isYou
                  ? "border-indigo-500/70 bg-indigo-950/25 ring-1 ring-indigo-500/30"
                  : isEmpty
                  ? "border-dashed border-slate-700 bg-slate-950/50"
                  : "border-slate-800 bg-slate-950/80"
              }`}
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs font-bold text-slate-300">
                    Slot #{slot.slotId}
                  </span>
                  {isEmpty ? (
                    <span className="rounded-full bg-slate-800 px-2 py-0.5 text-[11px] font-medium text-slate-400">
                      Trống
                    </span>
                  ) : isYou ? (
                    <span className="inline-flex items-center gap-1 rounded-full bg-indigo-500/25 px-2 py-0.5 text-[11px] font-semibold text-indigo-200">
                      <UserCheck className="h-3 w-3" />
                      Bạn
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 rounded-full bg-cyan-500/15 px-2 py-0.5 text-[11px] font-medium text-cyan-300">
                      <Bot className="h-3 w-3" />
                      Bot AI
                    </span>
                  )}
                </div>

                {!isEmpty ? (
                  <div className="mt-2.5 space-y-1.5">
                    <div className="font-mono text-xs text-slate-400">
                      {shortenAddress(slot.player)} ·{" "}
                      <span className="font-semibold text-slate-200">{tierObj.label}</span>
                    </div>
                    <div
                      className={`font-mono text-lg font-bold ${
                        slot.capital <= 0n ? "text-rose-400" : "text-emerald-400"
                      }`}
                    >
                      {formatUSDC(slot.capital)}
                    </div>
                    <div className="pt-1">{statusBadge}</div>
                  </div>
                ) : (
                  <div className="mt-3 space-y-2.5">
                    <div className="text-xs text-slate-400">
                      Ô sẵn sàng cho sàn DEX mới tham gia
                    </div>
                    <select
                      value={chosenTier}
                      onChange={(e) =>
                        setSelectedTiers((prev) => ({
                          ...prev,
                          [slot.slotId]: Number(e.target.value),
                        }))
                      }
                      className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-200 focus:border-indigo-500 focus:outline-none"
                    >
                      {TIER_OPTIONS.map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.label} — {t.usd} ({t.desc})
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      disabled={isBusy || !account}
                      onClick={() => onJoinSlot(slot.slotId, chosenTier)}
                      className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      <PlusCircle className="h-3.5 w-3.5" />
                      Gia nhập ô này
                    </button>
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
