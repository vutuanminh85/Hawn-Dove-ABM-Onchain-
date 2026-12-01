"use client";

import React from "react";
import { BarChart3 } from "lucide-react";
import { DEFILLAMA_PARAMS, TIER_OPTIONS } from "@/lib/contracts";

export default function DefiLlamaParamsPanel() {
  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 sm:p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <BarChart3 className="h-5 w-5 text-indigo-400" />
          <h2 className="text-base font-semibold text-white">
            Tham số Thực nghiệm DefiLlama (USD thật · mUSDC 6 decimals)
          </h2>
        </div>
        <span className="text-xs text-slate-400">
          N = 100 sàn DEX · Chuẩn AMM 0.30% · Phá giá phí ≤ 0.10%
        </span>
      </div>

      <div className="grid gap-4 lg:grid-cols-12">
        {/* KPI Cards */}
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:col-span-6">
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-xs text-slate-400">Thặng dư ngày (V)</div>
            <div className="mt-1 font-mono text-lg font-bold text-emerald-400">
              {DEFILLAMA_PARAMS.V_USD}
            </div>
            <div className="mt-0.5 font-mono text-[11px] text-slate-500">
              {DEFILLAMA_PARAMS.V_UNITS} units
            </div>
          </div>

          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-xs text-slate-400">Chi phí xung đột (C)</div>
            <div className="mt-1 font-mono text-lg font-bold text-rose-400">
              {DEFILLAMA_PARAMS.C_USD}
            </div>
            <div className="mt-0.5 font-mono text-[11px] text-slate-500">
              {DEFILLAMA_PARAMS.C_UNITS} units
            </div>
          </div>

          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-xs text-slate-400">p* lý thuyết (V/C)</div>
            <div className="mt-1 font-mono text-lg font-bold text-sky-400">
              {DEFILLAMA_PARAMS.P_STAR_PCT}
            </div>
            <div className="mt-0.5 text-[11px] text-slate-500">Cân bằng ESS</div>
          </div>

          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-xs text-slate-400">p thực tế (DefiLlama)</div>
            <div className="mt-1 font-mono text-lg font-bold text-amber-400">
              {DEFILLAMA_PARAMS.P_OBS_PCT}
            </div>
            <div className="mt-0.5 text-[11px] text-slate-500">Đốt trợ giá (+29.64đ%)</div>
          </div>
        </div>

        {/* 2x2 Payoff Matrix */}
        <div className="lg:col-span-6">
          <div className="overflow-hidden rounded-lg border border-slate-800 bg-slate-950/70">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-800/80 text-slate-300">
                <tr>
                  <th className="px-3 py-2">Ma trận lợi ích (USD/vòng)</th>
                  <th className="px-3 py-2 text-rose-300">Đối thủ: Diều hâu (H)</th>
                  <th className="px-3 py-2 text-emerald-300">Đối thủ: Bồ câu (D)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800 font-mono">
                <tr>
                  <td className="px-3 py-2 font-sans font-semibold text-rose-300">
                    Bạn: Diều hâu (H)
                  </td>
                  <td className="px-3 py-2 text-rose-400">
                    u(H,H) = {DEFILLAMA_PARAMS.U_HH_USD}
                  </td>
                  <td className="px-3 py-2 text-emerald-400">
                    u(H,D) = {DEFILLAMA_PARAMS.U_HD_USD}
                  </td>
                </tr>
                <tr>
                  <td className="px-3 py-2 font-sans font-semibold text-emerald-300">
                    Bạn: Bồ câu (D)
                  </td>
                  <td className="px-3 py-2 text-slate-300">
                    u(D,H) = {DEFILLAMA_PARAMS.U_DH_USD}
                  </td>
                  <td className="px-3 py-2 text-sky-400">
                    u(D,D) = {DEFILLAMA_PARAMS.U_DD_USD}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <div className="mt-2 flex flex-wrap gap-3 text-[11px] text-slate-400">
            <span>Đệm vốn K₀:</span>
            {TIER_OPTIONS.map((t) => (
              <span key={t.id} className="font-mono text-slate-300">
                {t.label}: {t.usd}
              </span>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
