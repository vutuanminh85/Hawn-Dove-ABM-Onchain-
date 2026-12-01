"use client";

import React, { useEffect, useState } from "react";
import {
  Clock,
  Flame,
  Feather,
  LockOpen,
  CheckCircle2,
  LogOut,
  Activity,
  ExternalLink,
} from "lucide-react";
import {
  EXPLORER_BASE,
  OnchainEventLog,
  SlotInfo,
  getCommitStorageKey,
} from "@/lib/contracts";

interface Props {
  round: bigint;
  effectivePhase: number; // 0 = COMMIT, 1 = REVEAL, 2 = SETTLED
  commitDeadline: number;
  revealDeadline: number;
  chainTimeOffset: number;
  account: string | null;
  userSlots: SlotInfo[];
  eventLogs: OnchainEventLog[];
  isBusy: boolean;
  onCommit: (slotId: number, strategy: 0 | 1) => void;
  onReveal: (slotId: number, manualStrategy?: 0 | 1, manualSalt?: string) => void;
  onRefreshPhase: () => void;
  onSettleRound: () => void;
  onWithdrawCapital: (slotId: number) => void;
}

export default function PhaseControlAndLogs({
  round,
  effectivePhase,
  commitDeadline,
  revealDeadline,
  chainTimeOffset,
  account,
  userSlots,
  eventLogs,
  isBusy,
  onCommit,
  onReveal,
  onRefreshPhase,
  onSettleRound,
  onWithdrawCapital,
}: Props) {
  const [nowSec, setNowSec] = useState<number>(Math.floor(Date.now() / 1000));
  const [selectedSlotId, setSelectedSlotId] = useState<number | null>(null);
  const [manualSalt, setManualSalt] = useState("");
  const [manualStrat, setManualStrat] = useState<0 | 1>(1);

  useEffect(() => {
    const timer = setInterval(() => {
      setNowSec(Math.floor(Date.now() / 1000) + chainTimeOffset);
    }, 1000);
    return () => clearInterval(timer);
  }, [chainTimeOffset]);

  const activeUserSlots = userSlots.filter((s) => !s.bankrupt);
  const currentSlot =
    activeUserSlots.find((s) => s.slotId === selectedSlotId) ||
    activeUserSlots[0] ||
    null;

  const isCommitWindow = effectivePhase === 0 && nowSec <= commitDeadline;
  const isWaitingRevealSync = effectivePhase === 0 && nowSec > commitDeadline;
  const isRevealWindow = effectivePhase === 1 && nowSec <= revealDeadline;
  const isWaitingSettle = nowSec > revealDeadline && round > 0n;

  const activeDeadline =
    isCommitWindow || isWaitingRevealSync ? commitDeadline : revealDeadline;
  const remainingSec = Math.max(0, activeDeadline - nowSec);
  const mins = Math.floor(remainingSec / 60)
    .toString()
    .padStart(2, "0");
  const secs = (remainingSec % 60).toString().padStart(2, "0");

  let phaseLabel = "COMMIT (Chọn chiến lược kín)";
  let phaseColor = "bg-indigo-500/20 text-indigo-300 ring-indigo-500/40";
  if (isWaitingSettle) {
    phaseLabel = "CHỜ CHỐT VÒNG (Settle)";
    phaseColor = "bg-amber-500/20 text-amber-300 ring-amber-500/40";
  } else if (isRevealWindow || isWaitingRevealSync) {
    phaseLabel = "REVEAL (Mở khóa chiến lược)";
    phaseColor = "bg-cyan-500/20 text-cyan-300 ring-cyan-500/40";
  }

  let hasStoredSecret = false;
  if (typeof window !== "undefined" && account && currentSlot) {
    const raw = window.localStorage.getItem(
      getCommitStorageKey(round, currentSlot.slotId, account)
    );
    hasStoredSecret = Boolean(raw);
  }

  const canCommit =
    Boolean(account && currentSlot) &&
    isCommitWindow &&
    !currentSlot?.committed &&
    !isBusy;

  const canReveal =
    Boolean(account && currentSlot) &&
    (isRevealWindow || isWaitingRevealSync) &&
    Boolean(currentSlot?.committed) &&
    !currentSlot?.revealed &&
    !isBusy;

  const canWithdraw =
    Boolean(account && currentSlot) &&
    !currentSlot?.bankrupt &&
    (currentSlot?.capital ?? 0n) > 0n &&
    !currentSlot?.committed &&
    !isBusy;

  return (
    <div className="grid gap-4 lg:grid-cols-12">
      {/* Phase Control Panel */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 sm:p-5 lg:col-span-5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Clock className="h-5 w-5 text-indigo-400" />
            <h2 className="text-base font-semibold text-white">
              Điều khiển Vòng #{round.toString()}
            </h2>
          </div>
          <span
            className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ${phaseColor}`}
          >
            {phaseLabel}
          </span>
        </div>

        <div className="mt-4 flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/80 px-4 py-3">
          <div>
            <div className="text-xs text-slate-400">Thời gian còn lại của pha</div>
            <div className="mt-0.5 font-mono text-2xl font-bold text-white">
              {mins}:{secs}
            </div>
          </div>
          {activeUserSlots.length > 0 && (
            <div className="text-right">
              <div className="text-xs text-slate-400">Ô điều khiển</div>
              <select
                value={currentSlot?.slotId ?? ""}
                onChange={(e) => setSelectedSlotId(Number(e.target.value))}
                className="mt-1 rounded border border-slate-700 bg-slate-900 px-2 py-1 font-mono text-xs text-white"
              >
                {activeUserSlots.map((s) => (
                  <option key={s.slotId} value={s.slotId}>
                    Slot #{s.slotId}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>

        {!currentSlot && (
          <p className="mt-3 rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs text-slate-400">
            Hãy kết nối MetaMask và gia nhập một ô trống trên lưới 3×3 để gửi chiến lược.
          </p>
        )}

        {/* COMMIT buttons */}
        <div className="mt-4 space-y-2.5">
          <div className="text-xs font-medium text-slate-300">
            1. Pha COMMIT (tạo salt 32-byte &amp; lưu localStorage):
          </div>
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
            <button
              type="button"
              disabled={!canCommit}
              onClick={() => currentSlot && onCommit(currentSlot.slotId, 1)}
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-rose-600 px-3 py-3 text-xs font-semibold text-white transition hover:bg-rose-500 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Flame className="h-4 w-4" />
              Hạ phí / Trợ giá (Diều hâu H)
            </button>
            <button
              type="button"
              disabled={!canCommit}
              onClick={() => currentSlot && onCommit(currentSlot.slotId, 0)}
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-emerald-600 px-3 py-3 text-xs font-semibold text-white transition hover:bg-emerald-500 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Feather className="h-4 w-4" />
              Giữ phí chuẩn (Bồ câu D)
            </button>
          </div>
        </div>

        {/* REVEAL button */}
        <div className="mt-4 space-y-2 border-t border-slate-800 pt-4">
          <div className="text-xs font-medium text-slate-300">
            2. Pha REVEAL (mở khóa đúng strategy &amp; salt đã commit):
          </div>
          <button
            type="button"
            disabled={!canReveal}
            onClick={() =>
              currentSlot &&
              onReveal(
                currentSlot.slotId,
                hasStoredSecret ? undefined : manualStrat,
                hasStoredSecret ? undefined : manualSalt
              )
            }
            className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-cyan-600 px-3 py-2.5 text-xs font-semibold text-white transition hover:bg-cyan-500 disabled:cursor-not-allowed disabled:opacity-40"
          >
            <LockOpen className="h-4 w-4" />
            Mở khóa chiến lược (Reveal)
          </button>

          {!hasStoredSecret && currentSlot?.committed && !currentSlot?.revealed && (
            <div className="mt-2 grid grid-cols-3 gap-2">
              <select
                value={manualStrat}
                onChange={(e) => setManualStrat(Number(e.target.value) as 0 | 1)}
                className="rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
              >
                <option value={1}>Diều hâu (1)</option>
                <option value={0}>Bồ câu (0)</option>
              </select>
              <input
                type="text"
                placeholder="Salt 0x..."
                value={manualSalt}
                onChange={(e) => setManualSalt(e.target.value)}
                className="col-span-2 rounded border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-xs text-white"
              />
            </div>
          )}
        </div>

        {/* Lifecycle helper buttons */}
        <div className="mt-4 grid grid-cols-3 gap-2 border-t border-slate-800 pt-4">
          <button
            type="button"
            disabled={!isWaitingRevealSync}
            onClick={onRefreshPhase}
            className="inline-flex items-center justify-center gap-1 rounded-lg border border-cyan-500/40 bg-cyan-950/40 px-2 py-2 text-[11px] font-semibold text-cyan-200 transition hover:bg-cyan-900/50 disabled:cursor-not-allowed disabled:opacity-40"
          >
            Chuyển sang Reveal
          </button>

          <button
            type="button"
            disabled={!isWaitingSettle || isBusy}
            onClick={onSettleRound}
            className="inline-flex items-center justify-center gap-1 rounded-lg bg-amber-600 px-2 py-2 text-[11px] font-semibold text-white transition hover:bg-amber-500 disabled:cursor-not-allowed disabled:opacity-40"
          >
            <CheckCircle2 className="h-3.5 w-3.5" />
            Chốt vòng Settle
          </button>

          <button
            type="button"
            disabled={!canWithdraw}
            onClick={() => currentSlot && onWithdrawCapital(currentSlot.slotId)}
            className="inline-flex items-center justify-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2 py-2 text-[11px] font-semibold text-slate-200 transition hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-40"
          >
            <LogOut className="h-3.5 w-3.5" />
            Rút vốn Withdraw
          </button>
        </div>
      </section>

      {/* On-chain Event Logs */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 sm:p-5 lg:col-span-7">
        <div className="mb-3 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Activity className="h-5 w-5 text-indigo-400" />
            <h2 className="text-base font-semibold text-white">
              Lịch sử sự kiện On-chain (Base Sepolia)
            </h2>
          </div>
          <span className="text-xs text-slate-400">{eventLogs.length} sự kiện gần nhất</span>
        </div>

        <div className="max-h-96 overflow-y-auto rounded-lg border border-slate-800 bg-slate-950/70">
          <table className="w-full text-left text-xs">
            <thead className="sticky top-0 bg-slate-900 text-slate-400">
              <tr>
                <th className="px-3 py-2">Sự kiện</th>
                <th className="px-3 py-2">Chi tiết</th>
                <th className="px-3 py-2">Block</th>
                <th className="px-3 py-2 text-right">Tx Hash</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {eventLogs.length === 0 ? (
                <tr>
                  <td colSpan={4} className="px-3 py-8 text-center text-slate-500">
                    Chưa có sự kiện nào trong 5,000 block gần nhất.
                  </td>
                </tr>
              ) : (
                eventLogs.map((ev) => (
                  <tr key={ev.id} className="hover:bg-slate-900/60">
                    <td className="px-3 py-2 font-mono font-semibold text-indigo-300">
                      {ev.eventName}
                    </td>
                    <td className="px-3 py-2 text-slate-300">{ev.summary}</td>
                    <td className="px-3 py-2 font-mono text-slate-400">
                      #{ev.blockNumber}
                    </td>
                    <td className="px-3 py-2 text-right font-mono">
                      <a
                        href={`${EXPLORER_BASE}/tx/${ev.txHash}`}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-cyan-400 hover:text-cyan-300"
                      >
                        {ev.txHash.slice(0, 8)}...
                        <ExternalLink className="h-3 w-3" />
                      </a>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
