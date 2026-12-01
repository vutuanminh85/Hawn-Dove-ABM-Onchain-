"""Publication-grade academic charts (300 DPI, Vietnamese labels) for Chapter 6."""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from scipy import stats

OUTPUT_DIR = Path("outputs")
FIG_DIR = OUTPUT_DIR / "figures"

COLOR_HAWK = "#DC2626"
COLOR_DOVE = "#2563EB"
COLOR_LARGE = "#059669"
COLOR_MID = "#D97706"
COLOR_NAVY = "#1E3A5F"
COLOR_SLATE = "#64748B"

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "axes.edgecolor": "#CBD5E1",
        "axes.linewidth": 0.9,
        "axes.facecolor": "white",
        "figure.facecolor": "white",
        "savefig.facecolor": "white",
        "axes.grid": True,
        "grid.color": "#E2E8F0",
        "grid.linestyle": "--",
        "grid.linewidth": 0.6,
        "grid.alpha": 0.7,
    }
)


def plot_fig_6_1(macro_df: pd.DataFrame, out_path: Path) -> None:
    """Hình 6.1: Quỹ đạo hội tụ tỷ lệ chiến tranh giá p_t (Baseline_p25)."""
    stats_ts = (
        macro_df.groupby("Step")["Hawk_Share"]
        .agg(["mean", "std"])
        .reset_index()
        .sort_values("Step")
    )
    steps = stats_ts["Step"].to_numpy()
    mean_p = stats_ts["mean"].to_numpy()
    sd_p = stats_ts["std"].to_numpy()

    steady_runs = macro_df.loc[macro_df["Step"] >= 101].groupby("Run")["Hawk_Share"].mean()
    p_mesa = float(steady_runs.mean())
    p_sd = float(steady_runs.std(ddof=1))
    t_stat, p_val = stats.ttest_1samp(steady_runs.to_numpy(), 0.3800)

    fig, ax = plt.subplots(figsize=(10.5, 5.8), dpi=300)

    # Shaded burn-in and steady-state zones
    ax.axvspan(1, 100, color="#F8FAFC", alpha=0.9, zorder=0)
    ax.axvspan(100, 200, color="#EFF6FF", alpha=0.45, zorder=0)

    # Mean ± 1 SD band & trajectory
    ax.fill_between(
        steps,
        mean_p - sd_p,
        mean_p + sd_p,
        color=COLOR_NAVY,
        alpha=0.18,
        label="Dải biến động ± 1 SD (30 lần lặp)",
        zorder=2,
    )
    ax.plot(
        steps,
        mean_p,
        color=COLOR_NAVY,
        linewidth=2.3,
        label="Tỷ lệ Diều hâu trung bình ($\\bar{p}_t$)",
        zorder=4,
    )

    # Vertical split at t = 100
    ax.axvline(100, color=COLOR_SLATE, linestyle="--", linewidth=1.4, zorder=3)

    # Reference horizontals
    ax.axhline(
        0.3800,
        color=COLOR_DOVE,
        linestyle="--",
        linewidth=1.7,
        label="Cân bằng ESS đồng nhất ($p^* = 38,00\\%$)",
        zorder=3,
    )
    ax.axhline(
        p_mesa,
        color=COLOR_HAWK,
        linestyle="-.",
        linewidth=1.7,
        label=f"Cân bằng không gian Mesa ($\\bar{{p}}_{{\\mathrm{{Mesa}}}} = {p_mesa*100:.2f}\\%$)",
        zorder=3,
    )

    # Region titles at top
    ax.text(
        50,
        0.546,
        "Giai đoạn quá độ\n(Burn-in: t = 1–100)",
        ha="center",
        va="top",
        fontsize=9.5,
        fontweight="bold",
        color="#475569",
    )
    ax.text(
        150,
        0.546,
        "Trạng thái dừng\n(Steady State: t = 101–200)",
        ha="center",
        va="top",
        fontsize=9.5,
        fontweight="bold",
        color=COLOR_NAVY,
    )

    # Callout box in clean lower-right region
    p_str = "p < 0,001" if p_val < 0.001 else f"p = {p_val:.4f}"
    callout_text = (
        f"Kết quả trạng thái dừng (t = 101–200):\n"
        f"• $\\bar{{p}}_{{\\mathrm{{Mesa}}}}$ = {p_mesa*100:.2f}% ± {p_sd*100:.2f}% (Olist $p^*$ = 38,00%)\n"
        f"• Chênh lệch không gian: +{(p_mesa - 0.38)*100:.2f} điểm %\n"
        f"• Kiểm định t một mẫu: t = {t_stat:.2f} ({p_str})"
    )
    ax.text(
        104,
        0.342,
        callout_text,
        fontsize=8.8,
        color="#0F172A",
        va="bottom",
        ha="left",
        bbox=dict(
            boxstyle="round,pad=0.5",
            facecolor="white",
            edgecolor="#94A3B8",
            linewidth=0.9,
            alpha=0.95,
        ),
        zorder=5,
    )

    ax.set_xlim(1, 200)
    ax.set_ylim(0.33, 0.56)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda y, _: f"{y*100:.0f}%"))
    ax.set_xlabel("Chu kỳ mô phỏng (t)", fontsize=10.5, fontweight="bold", color="#0F172A")
    ax.set_ylabel("Tỷ lệ chiến lược Diều hâu ($p_t$)", fontsize=10.5, fontweight="bold", color="#0F172A")
    ax.set_title(
        "Hình 6.1: Quỹ đạo hội tụ tỷ lệ chiến tranh giá $p_t$ trên lưới không gian (N = 400, 30 runs)",
        fontsize=12,
        fontweight="bold",
        color=COLOR_NAVY,
        pad=12,
    )
    ax.legend(loc="lower left", fontsize=8.8, frameon=True, facecolor="white", framealpha=0.95)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    fig.tight_layout()
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_fig_6_2(snap_path: Path, out_path: Path) -> None:
    """Hình 6.2: Tiến hóa cụm không gian chiến tranh giá (3 panel ngang)."""
    data = np.load(snap_path)
    panels = [
        ("Panel A — t = 0: Khởi tạo từ Olist", data["strat_t0"], data["tier_t0"]),
        ("Panel B — t = 50: Hình thành cụm cạnh tranh", data["strat_t50"], data["tier_t50"]),
        ("Panel C — t = 200: Cân bằng không gian dừng", data["strat_t200"], data["tier_t200"]),
    ]

    cmap = ListedColormap([COLOR_DOVE, COLOR_HAWK])
    fig, axes = plt.subplots(1, 3, figsize=(15.0, 6.0), dpi=300)

    for ax, (title, strat_mat, tier_mat) in zip(axes, panels):
        ax.imshow(strat_mat, cmap=cmap, vmin=0, vmax=1, origin="lower", interpolation="nearest")
        ax.grid(False)

        # Crisp cell borders
        ax.set_xticks(np.arange(-0.5, 20, 1), minor=True)
        ax.set_yticks(np.arange(-0.5, 20, 1), minor=True)
        ax.grid(which="minor", color="white", linestyle="-", linewidth=0.55, alpha=0.85)
        ax.tick_params(which="minor", bottom=False, left=False)

        # Mark Large_Top25 (tier_mat == 2) cells clearly with gold-bordered diamonds
        ys, xs = np.where(tier_mat == 2)
        ax.scatter(
            xs,
            ys,
            s=28,
            marker="D",
            facecolor="#FEF08A",
            edgecolor="#111827",
            linewidth=0.75,
            zorder=4,
        )

        hawk_pct = float(strat_mat.mean() * 100.0)
        large_hawk_pct = float(strat_mat[tier_mat == 2].mean() * 100.0)
        ax.set_title(
            f"{title}\nTỷ lệ Diều hâu: {hawk_pct:.2f}% | Nhóm lớn H: {large_hawk_pct:.1f}%",
            fontsize=10.2,
            fontweight="bold",
            color=COLOR_NAVY,
            pad=8,
        )
        ax.set_xticks([0, 5, 10, 15, 19])
        ax.set_yticks([0, 5, 10, 15, 19])
        ax.set_xlabel("Trục X", fontsize=9, color="#334155")
        if ax is axes[0]:
            ax.set_ylabel("Trục Y", fontsize=9, color="#334155")

    legend_handles = [
        Patch(facecolor=COLOR_HAWK, edgecolor="white", label="Chiến lược Diều hâu (H)"),
        Patch(facecolor=COLOR_DOVE, edgecolor="white", label="Chiến lược Bồ câu (D)"),
        Line2D(
            [0],
            [0],
            marker="D",
            color="none",
            markerfacecolor="#FEF08A",
            markeredgecolor="#111827",
            markersize=7,
            label="Doanh nghiệp lớn (Large_Top25)",
        ),
    ]
    fig.suptitle(
        "Hình 6.2: Tiến hóa phân bố cụm không gian chiến tranh giá trên lưới 20 × 20 (Run 1 — Baseline p25)",
        fontsize=12.5,
        fontweight="bold",
        color=COLOR_NAVY,
        y=0.98,
    )
    fig.legend(
        handles=legend_handles,
        loc="lower center",
        ncol=3,
        fontsize=9.5,
        frameon=True,
        facecolor="white",
        edgecolor="#CBD5E1",
        bbox_to_anchor=(0.5, 0.01),
    )
    fig.tight_layout(rect=[0, 0.12, 1, 0.93])
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_fig_6_3(macro_df: pd.DataFrame, micro_df: pd.DataFrame, out_path: Path) -> None:
    """Hình 6.3: Đào thải phá sản và tích lũy vốn theo tầng quy mô (2 panel ngang)."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.0, 5.6), dpi=300)

    # Panel A: Cumulative bankruptcies by tier (30 runs mean ± 1 SD)
    tier_specs = [
        ("Bankrupt_Small_Bottom25", "Nhóm nhỏ (Small_Bottom25)", COLOR_HAWK),
        ("Bankrupt_Mid_50", "Nhóm vừa (Mid_50)", COLOR_MID),
        ("Bankrupt_Large_Top25", "Nhóm lớn (Large_Top25)", COLOR_LARGE),
    ]
    steps = np.sort(macro_df["Step"].unique())
    for col, label, color in tier_specs:
        agg = macro_df.groupby("Step")[col].agg(["mean", "std"]).reindex(steps)
        m = agg["mean"].to_numpy()
        s = agg["std"].to_numpy()
        ax1.fill_between(steps, np.maximum(m - s, 0.0), m + s, color=color, alpha=0.16)
        ax1.plot(steps, m, color=color, linewidth=2.2, label=label)
        # End value label with clean vertical offsets to prevent overlap
        y_offset = 0.25 if col != "Bankrupt_Large_Top25" else 0.45
        ax1.text(
            202,
            m[-1] + y_offset,
            f"{m[-1]:.2f}",
            color=color,
            fontsize=9.0,
            fontweight="bold",
            va="center",
            ha="left",
        )

    ax1.set_xlim(1, 218)
    ax1.set_ylim(-0.6, 18.0)
    ax1.set_xlabel("Chu kỳ mô phỏng (t)", fontsize=10, fontweight="bold", color="#0F172A")
    ax1.set_ylabel("Số vụ phá sản tích lũy trung bình", fontsize=10, fontweight="bold", color="#0F172A")
    ax1.set_title(
        "Panel A: Tích lũy phá sản theo tầng quy mô (30 runs ± 1 SD)",
        fontsize=11,
        fontweight="bold",
        color=COLOR_NAVY,
        pad=10,
    )
    ax1.legend(loc="upper left", fontsize=8.8, frameon=True, facecolor="white")
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    # Panel B: Capital buffer trajectory K_t across 200 steps by Seller_Tier (Run 1 micro panel)
    tier_cap_specs = [
        ("Large_Top25", "Nhóm lớn (Large_Top25)", COLOR_LARGE),
        ("Mid_50", "Nhóm vừa (Mid_50)", COLOR_MID),
        ("Small_Bottom25", "Nhóm nhỏ (Small_Bottom25)", COLOR_HAWK),
    ]
    micro_cap = (
        micro_df.groupby(["Step", "Seller_Tier"])["Lag_Capital"]
        .mean()
        .unstack("Seller_Tier")
        .reindex(steps)
    )
    for tier_col, label, color in tier_cap_specs:
        y_vals = micro_cap[tier_col].to_numpy()
        ax2.plot(steps, y_vals, color=color, linewidth=2.3, label=label)
        ax2.text(
            202,
            y_vals[-1],
            f"{y_vals[-1]:.1f}",
            color=color,
            fontsize=9.0,
            fontweight="bold",
            va="center",
            ha="left",
        )
        # Initial K0 label near t=1 with clean offset and white background pill
        if tier_col == "Small_Bottom25":
            y_init_pos, va_pos = y_vals[0] - 4.0, "top"
        elif tier_col == "Mid_50":
            y_init_pos, va_pos = y_vals[0] + 8.5, "bottom"
        else:
            y_init_pos, va_pos = y_vals[0] + 8.5, "bottom"
        ax2.text(
            2,
            y_init_pos,
            f"K₀={y_vals[0]:.1f}",
            color=color,
            fontsize=8.4,
            fontweight="bold",
            va=va_pos,
            ha="left",
            bbox=dict(facecolor="white", edgecolor="none", alpha=0.85, pad=1.0),
        )

    ax2.set_xlim(1, 218)
    ax2.set_ylim(-14, 184)
    ax2.set_xlabel("Chu kỳ mô phỏng (t)", fontsize=10, fontweight="bold", color="#0F172A")
    ax2.set_ylabel("Đệm vốn trung bình $\\bar{K}_t$", fontsize=10, fontweight="bold", color="#0F172A")
    ax2.set_title(
        "Panel B: Quỹ đạo tích lũy đệm vốn theo tầng quy mô (Run 1)",
        fontsize=11,
        fontweight="bold",
        color=COLOR_NAVY,
        pad=10,
    )
    ax2.legend(loc="center left", bbox_to_anchor=(0.02, 0.52), fontsize=8.8, frameon=True, facecolor="white")
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.suptitle(
        "Hình 6.3: Cơ chế đào thải phá sản và tích lũy đệm vốn theo phân tầng doanh nghiệp",
        fontsize=12.5,
        fontweight="bold",
        color=COLOR_NAVY,
        y=0.99,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_fig_6_4(scen_df: pd.DataFrame, out_path: Path) -> None:
    """Hình 6.4: Phân tích độ nhạy đa kịch bản (2 panel ngang)."""
    scen_meta = [
        ("Baseline_p25", "Cơ sở (p25, λ=0,50)", COLOR_NAVY),
        ("Cutoff_p30", "Ngưỡng cắt p30", COLOR_DOVE),
        ("Thin_Capital_0.3x", "Vốn mỏng (0,3x)", COLOR_HAWK),
        ("Thick_Capital_2.0x", "Vốn dày (2,0x)", COLOR_LARGE),
        ("Slow_Learning_lam0.10", "Học chậm (λ=0,10)", COLOR_MID),
        ("Fast_Learning_lam1.00", "Học nhanh (λ=1,00)", "#0284C7"),
    ]

    steady = scen_df.loc[scen_df["Step"] >= 101]
    run_means = steady.groupby(["Scenario", "Run"])["Hawk_Share"].mean().reset_index()
    end_rows = scen_df.loc[scen_df["Step"] == 200]

    labels = [lbl for _, lbl, _ in scen_meta]
    colors = [clr for _, _, clr in scen_meta]
    p_means, p_sds, b_means, b_sds = [], [], [], []
    for key, _, _ in scen_meta:
        rm = run_means.loc[run_means["Scenario"] == key, "Hawk_Share"]
        er = end_rows.loc[end_rows["Scenario"] == key, "Cumulative_Bankruptcies"]
        p_means.append(float(rm.mean()))
        p_sds.append(float(rm.std(ddof=1)))
        b_means.append(float(er.mean()))
        b_sds.append(float(er.std(ddof=1)))

    y_pos = np.arange(len(scen_meta))[::-1]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 5.8), dpi=300)

    # Panel A: Steady-state Hawk share comparison
    bars1 = ax1.barh(
        y_pos,
        p_means,
        xerr=p_sds,
        height=0.58,
        color=colors,
        alpha=0.88,
        edgecolor="#1E293B",
        linewidth=0.6,
        error_kw=dict(ecolor="#334155", lw=1.2, capsize=3.5),
    )
    ax1.axvline(
        p_means[0],
        color=COLOR_NAVY,
        linestyle="--",
        linewidth=1.3,
        label=f"Baseline ({p_means[0]*100:.2f}%)",
    )
    ax1.axvline(
        0.3800,
        color=COLOR_DOVE,
        linestyle=":",
        linewidth=1.5,
        label="ESS đồng nhất (38,00%)",
    )
    for y, pm, ps in zip(y_pos, p_means, p_sds):
        ax1.text(
            pm + ps + 0.005,
            y,
            f"{pm*100:.2f}% ± {ps*100:.2f}%",
            va="center",
            ha="left",
            fontsize=8.6,
            fontweight="bold",
            color="#0F172A",
        )

    ax1.set_yticks(y_pos)
    ax1.set_yticklabels(labels, fontsize=9.5, fontweight="bold", color="#1E293B")
    ax1.set_xlim(0.32, 0.635)
    ax1.set_ylim(-1.15, 5.55)
    ax1.xaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f"{x*100:.0f}%"))
    ax1.set_xlabel("Tỷ lệ Diều hâu dừng ($\\bar{p}_{\\mathrm{Mesa}}$)", fontsize=10, fontweight="bold")
    ax1.set_title(
        "Panel A: Tỷ lệ Diều hâu trạng thái dừng (t = 101–200)",
        fontsize=11,
        fontweight="bold",
        color=COLOR_NAVY,
        pad=10,
    )
    ax1.legend(loc="lower right", ncol=2, fontsize=8.4, frameon=True, facecolor="white")
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    # Panel B: Cumulative bankruptcies at t=200
    bar_colors_b = []
    for key, _, clr in scen_meta:
        if key == "Thin_Capital_0.3x":
            bar_colors_b.append(COLOR_HAWK)
        elif key == "Thick_Capital_2.0x":
            bar_colors_b.append(COLOR_LARGE)
        elif key == "Baseline_p25":
            bar_colors_b.append(COLOR_NAVY)
        else:
            bar_colors_b.append("#64748B")

    ax2.barh(
        y_pos,
        b_means,
        xerr=b_sds,
        height=0.58,
        color=bar_colors_b,
        alpha=0.9,
        edgecolor="#1E293B",
        linewidth=0.6,
        error_kw=dict(ecolor="#334155", lw=1.2, capsize=3.5),
    )
    ax2.axvline(
        b_means[0],
        color=COLOR_NAVY,
        linestyle="--",
        linewidth=1.3,
        label=f"Baseline ({b_means[0]:.2f} vụ)",
    )
    for y, bm, bs in zip(y_pos, b_means, b_sds):
        ax2.text(
            bm + bs + 0.8,
            y,
            f"{bm:.2f} vụ",
            va="center",
            ha="left",
            fontsize=8.8,
            fontweight="bold",
            color="#0F172A",
        )

    ax2.set_yticks(y_pos)
    ax2.set_yticklabels(labels, fontsize=9.5, fontweight="bold", color="#1E293B")
    ax2.set_xlim(0, max(b_means) + max(b_sds) + 14)
    ax2.set_ylim(-1.15, 5.55)
    ax2.set_xlabel("Tổng số vụ phá sản trung bình tại t = 200", fontsize=10, fontweight="bold")
    ax2.set_title(
        "Panel B: Tổng số vụ phá sản tích lũy (30 runs ± 1 SD)",
        fontsize=11,
        fontweight="bold",
        color=COLOR_NAVY,
        pad=10,
    )
    ax2.legend(loc="lower right", fontsize=8.4, frameon=True, facecolor="white")
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.suptitle(
        "Hình 6.4: Phân tích độ nhạy cân bằng chiến tranh giá và đào thải phá sản qua 6 kịch bản",
        fontsize=12.5,
        fontweight="bold",
        color=COLOR_NAVY,
        y=0.99,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    macro_df = pd.read_csv(OUTPUT_DIR / "mesa_macro_timeseries.csv")
    micro_df = pd.read_csv(OUTPUT_DIR / "mesa_micro_panel.csv")
    scen_df = pd.read_csv(OUTPUT_DIR / "mesa_scenarios_timeseries.csv")
    snap_path = OUTPUT_DIR / "spatial_snapshots_run1.npz"

    plot_fig_6_1(macro_df, FIG_DIR / "fig6_1_hawk_trajectory.png")
    plot_fig_6_2(snap_path, FIG_DIR / "fig6_2_spatial_snapshots.png")
    plot_fig_6_3(macro_df, micro_df, FIG_DIR / "fig6_3_bankruptcy_and_capital.png")
    plot_fig_6_4(scen_df, FIG_DIR / "fig6_4_sensitivity_comparison.png")

    print("Đã xuất hoàn tất 4 biểu đồ 300 DPI vào outputs/figures/:")
    for fn in [
        "fig6_1_hawk_trajectory.png",
        "fig6_2_spatial_snapshots.png",
        "fig6_3_bankruptcy_and_capital.png",
        "fig6_4_sensitivity_comparison.png",
    ]:
        p = FIG_DIR / fn
        print(f"  - {p} ({p.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
