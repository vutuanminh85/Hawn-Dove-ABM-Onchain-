import numpy as np
import pandas as pd
from scipy import stats


# ==============================================================================
# MÔ PHỎNG KHÔNG GIAN HAWK-DOVE TRÊN DỮ LIỆU DEX THẬT (N = 100, LƯỚI 10x10)
# ==============================================================================
EXCEL_INPUT = "Data_DEX_Independent_VC.xlsx"
N_RUNS = 30
N_STEPS = 200
BURN_IN = 100
MU_MUTATION = 0.01


def load_dex_data(path: str):
    df_sum = pd.read_excel(path, sheet_name="Independent_VC_Summary")
    df_dex = pd.read_excel(path, sheet_name="Clean_DEX_Protocols")

    meta = dict(zip(df_sum["Metric"], df_sum["Value"]))
    V = float(meta["V_Daily_Fees_Median_USD"])
    C = float(meta["C_Direct_Conflict_Cost_Median_USD"])
    p_star = V / C
    p_obs = float(meta["p_Observed_Hawk_Share"])

    return df_dex, V, C, p_star, p_obs


def get_moore_neighbors(grid_size: int = 10):
    """Tạo danh sách 8 lân cận Moore trên lưới Torus 10x10."""
    neighbors = {}
    for idx in range(grid_size * grid_size):
        r, c = divmod(idx, grid_size)
        nbrs = []
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue
                nr = (r + dr) % grid_size
                nc = (c + dc) % grid_size
                nbrs.append(nr * grid_size + nc)
        neighbors[idx] = nbrs
    return neighbors


def run_single_simulation(df_dex, V, C, lam=0.50, mu=0.01, seed=42):
    rng = np.random.default_rng(seed)
    n = len(df_dex)
    grid_size = int(np.sqrt(n))
    assert grid_size * grid_size == n, f"Cỡ mẫu N={n} phải là số chính phương (ví dụ 100 = 10x10)."

    neighbors = get_moore_neighbors(grid_size)

    # Trộn ngẫu nhiên vị trí 100 sàn DEX lên lưới 10x10
    perm = rng.permutation(n)
    strategies = df_dex["Strategy_Hawk"].to_numpy(dtype=int)[perm].copy()
    capitals = df_dex["Operating_Treasury_USD"].to_numpy(dtype=float)[perm].copy()
    tiers = df_dex["DEX_Tier"].to_numpy(dtype=str)[perm].copy()

    # Quỹ mẫu Cơ chế 3 (Empirical Bootstrap từ nhóm Small_Bottom25)
    small_mask = df_dex["DEX_Tier"] == "Small_Bottom25"
    pool_k0 = df_dex.loc[small_mask, "Operating_Treasury_USD"].to_numpy(dtype=float)
    pool_strat = df_dex.loc[small_mask, "Strategy_Hawk"].to_numpy(dtype=int)

    u_HH = (V - C) / 2.0
    u_HD = V
    u_DH = 0.0
    u_DD = V / 2.0

    p_series = np.zeros(N_STEPS)
    pi_series = np.zeros(N_STEPS)
    bankrupt_counts = {"Small_Bottom25": 0, "Mid_50": 0, "Large_Top25": 0}

    for t in range(N_STEPS):
        # PHA 1: Tính lợi nhuận trung bình từ 8 lân cận Moore
        payoffs = np.zeros(n)
        for i in range(n):
            si = strategies[i]
            nbr_strats = strategies[neighbors[i]]
            n_hawks = np.sum(nbr_strats)
            n_doves = 8 - n_hawks
            if si == 1:
                payoffs[i] = (n_hawks * u_HH + n_doves * u_HD) / 8.0
            else:
                payoffs[i] = (n_hawks * u_DH + n_doves * u_DD) / 8.0

        # Cộng/trừ lợi nhuận vào đệm vốn (USD)
        capitals += payoffs

        # PHA 2: Cập nhật chiến lược đồng thời (bắt chước lân cận lãi cao nhất + đột biến mu)
        next_strategies = strategies.copy()
        for i in range(n):
            if rng.random() < mu:
                next_strategies[i] = 1 - strategies[i]
            elif rng.random() < lam:
                nbrs = neighbors[i]
                best_nbr = nbrs[int(np.argmax(payoffs[nbrs]))]
                if payoffs[best_nbr] > payoffs[i]:
                    next_strategies[i] = strategies[best_nbr]

        # PHA 3: Kiểm tra phá sản (K_i <= 0) & thay thế theo Cơ chế 3 (Bootstrap nhóm nhỏ)
        for i in range(n):
            if capitals[i] <= 0.0:
                bankrupt_counts[tiers[i]] += 1
                draw = int(rng.integers(0, len(pool_k0)))
                capitals[i] = pool_k0[draw]
                next_strategies[i] = pool_strat[draw]
                tiers[i] = "Small_Bottom25"

        strategies = next_strategies
        p_series[t] = float(np.mean(strategies))
        pi_series[t] = float(np.mean(payoffs))

    return {
        "p_steady": float(np.mean(p_series[BURN_IN:])),
        "pi_steady": float(np.mean(pi_series[BURN_IN:])),
        "b_small": bankrupt_counts["Small_Bottom25"],
        "b_mid": bankrupt_counts["Mid_50"],
        "b_large": bankrupt_counts["Large_Top25"],
        "b_total": sum(bankrupt_counts.values()),
    }


def main():
    df_dex, V, C, p_star, p_obs = load_dex_data(EXCEL_INPUT)
    print(f"=== DỮ LIỆU DEX THẬT (N = {len(df_dex)}) ===")
    print(f"V = ${V:,.2f}/ngày | C = ${C:,.2f}/ngày | C/V = {C/V:.2f}x")
    print(f"p* lý thuyết (V/C) = {p_star*100:.2f}% | p thực tế (DefiLlama) = {p_obs*100:.2f}%\n")

    all_rows = []
    for label, lam in [("DEX Baseline (lambda=0.50)", 0.50), ("DEX Fast-Learning (lambda=1.00)", 1.00)]:
        runs = [run_single_simulation(df_dex, V, C, lam=lam, mu=MU_MUTATION, seed=1000 + r) for r in range(N_RUNS)]
        df_r = pd.DataFrame(runs)

        p_mean = df_r["p_steady"].mean()
        p_sd = df_r["p_steady"].std(ddof=1)
        t_stat, t_pval = stats.ttest_1samp(df_r["p_steady"], p_star)

        pi_mean = df_r["pi_steady"].mean()
        pi_coop = V / 2.0
        welfare_loss_pct = (1.0 - pi_mean / pi_coop) * 100.0

        print(f"--- {label} (30 runs x 200 steps) ---")
        print(f"  p_Mesa_DEX (t=101..200) : {p_mean*100:.2f}% +/- {p_sd*100:.2f}%")
        print(f"  Chênh lệch vs p* (V/C)  : {(p_mean - p_star)*100:+.2f} điểm % (t = {t_stat:.2f}, p = {t_pval:.4g})")
        print(f"  Chênh lệch vs p_obs     : {(p_mean - p_obs)*100:+.2f} điểm %")
        print(f"  Lợi nhuận TB / ngày     : ${pi_mean:,.2f} (Mất {welfare_loss_pct:.2f}% so với cùng giữ phí ${pi_coop:,.2f})")
        print(f"  Phá sản TB / run        : Tổng = {df_r['b_total'].mean():.2f} "
              f"(Nhỏ: {df_r['b_small'].mean():.2f} | Vừa: {df_r['b_mid'].mean():.2f} | Lớn: {df_r['b_large'].mean():.2f})\n")

        all_rows.append({
            "Scenario": label,
            "p_Star_Pct": round(p_star * 100, 2),
            "p_Obs_Pct": round(p_obs * 100, 2),
            "p_Mesa_Mean_Pct": round(p_mean * 100, 2),
            "p_Mesa_SD_Pct": round(p_sd * 100, 2),
            "Gap_vs_pStar_pp": round((p_mean - p_star) * 100, 2),
            "t_stat_vs_pStar": round(t_stat, 2),
            "Profit_Mean_USD": round(pi_mean, 2),
            "Welfare_Loss_Pct": round(welfare_loss_pct, 2),
            "Bankrupt_Total_Mean": round(df_r["b_total"].mean(), 2),
            "Bankrupt_Small_Mean": round(df_r["b_small"].mean(), 2),
            "Bankrupt_Mid_Mean": round(df_r["b_mid"].mean(), 2),
            "Bankrupt_Large_Mean": round(df_r["b_large"].mean(), 2),
        })

    pd.DataFrame(all_rows).to_excel("dex_mesa_summary.xlsx", index=False)
    print("Đã lưu bảng tổng hợp vào: dex_mesa_summary.xlsx")


if __name__ == "__main__":
    main()