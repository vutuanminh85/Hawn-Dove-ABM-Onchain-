"""
Chapter 6 ABM Simulation Runner, Statistical Verification, Plots, and Stata Panel Export.

Runs 6 scenarios (30 runs x 200 steps each) of PriceWarModel, computes Tables 6.1, 6.2, 6.4,
generates Figures 6.1-6.4 (300 DPI), and exports the 80,000-row micro panel from Run 1
of KB1_Baseline for Stata (outputs/panel_agent_80k_stata.csv).
"""

from __future__ import annotations

import argparse
import os
import warnings
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import numpy as np
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
import pandas as pd
from scipy import stats
from statsmodels.tsa.stattools import adfuller, kpss

from model import PriceWarModel


DATA_PATH = os.path.join("data", "Data_Olist_CosmeticsBeauty_400_Clean2.xlsx")
BCTC_PATH = os.path.join("data", "Data_BCTC_25Ma_16Quy_Clean_v2.xlsx")
OUT_DIR = "outputs"
N_RUNS = 30
N_STEPS = 200
BURN_IN = 100
BASE_SEED = 42

TIERS = ["Small_Bottom25", "Mid_50", "Large_Top25"]
TIER_LABELS_VI = {
    "Small_Bottom25": "Nhóm nhỏ (Small_Bottom25)",
    "Mid_50": "Nhóm vừa (Mid_50)",
    "Large_Top25": "Nhóm lớn (Large_Top25)",
}


def load_calibration_and_data(excel_path: str) -> tuple[dict[str, float], pd.DataFrame, pd.DataFrame]:
    """Load calibration parameters, 400 sellers, and bootstrap pool from Olist Excel."""
    xl = pd.ExcelFile(excel_path)
    calib_df = pd.read_excel(xl, sheet_name="Calibration_Summary")
    calib = dict(zip(calib_df["Metric"], calib_df["Value"]))
    sellers_df = pd.read_excel(xl, sheet_name="Clean_400_Sellers")
    bootstrap_df = pd.read_excel(xl, sheet_name="Mechanism3_Bootstrap_Pool")
    return calib, sellers_df, bootstrap_df


def load_and_verify_bctc_calibration(
    bctc_path: str,
    calib: dict[str, float],
    sellers_df: pd.DataFrame,
) -> dict[str, Any]:
    """Load BCTC dataset and cross-verify endurance_cycles, C > V > 0, and K0_recalc against Olist."""
    bctc_xl = pd.ExcelFile(bctc_path)
    bctc_clean = pd.read_excel(bctc_xl, sheet_name="Clean_Data")
    bctc_sector = pd.read_excel(bctc_xl, sheet_name="Sector_Summary")
    bctc_val = pd.read_excel(bctc_xl, sheet_name="Validation_Report")

    n_tickers = int(bctc_clean["Ticker"].nunique())
    n_obs = int(len(bctc_clean))
    gross_margin_v = float(bctc_clean["GrossMargin_V"].mean())
    cost_pressure_mean = float(bctc_clean["CostPressure"].mean())

    ict_2023_mwg_frt = bctc_clean[
        (bctc_clean["Ticker"].isin(["MWG", "FRT"])) & (bctc_clean["Year"] == 2023)
    ]
    ict_2023_peak_cp = float(ict_2023_mwg_frt["CostPressure"].mean())
    kdc_max_cp = float(bctc_clean.loc[bctc_clean["Ticker"] == "KDC", "CostPressure"].max())
    ctf_max_cp = float(bctc_clean.loc[bctc_clean["Ticker"] == "CTF", "CostPressure"].max())

    k0_bctc_median = float(bctc_clean["CapitalBuffer_K0"].median())
    endurance_cycles = int(round(k0_bctc_median))

    V = float(calib["V_calibrated"])
    p_emp_25 = float((sellers_df["Strategy_Hawk"] == 1).mean())
    p_emp_30 = float((sellers_df["Strategy_Hawk_30"] == 1).mean())
    c25_exact = V / p_emp_25
    c30_exact = V / p_emp_30
    c25_cal = float(calib["C_calibrated_25"])
    c30_cal = float(calib["C_calibrated_30"])

    # Recalculate K0 from BCTC endurance_cycles and Olist Rel_Scale_Winsor
    k0_recalc = sellers_df["Rel_Scale_Winsor"] * endurance_cycles * (c25_exact / 2.0)
    k0_max_abs_diff = float(np.abs(k0_recalc - sellers_df["Initial_Capital_K0"]).max())
    k0_median_recalc = float(k0_recalc.median())
    k0_mean_recalc = float(k0_recalc.mean())

    if not (c25_cal > V > 0.0 and c30_cal > V > 0.0):
        raise ValueError(f"Invalid Hawk-Dove parameters: C25={c25_cal}, C30={c30_cal}, V={V}")
    if k0_max_abs_diff >= 1e-4:
        raise ValueError(f"K0 recalculation mismatch: max abs diff = {k0_max_abs_diff:.6e}")

    summary = {
        "n_tickers": n_tickers,
        "n_obs": n_obs,
        "gross_margin_v": gross_margin_v,
        "cost_pressure_mean": cost_pressure_mean,
        "ict_2023_peak_cp": ict_2023_peak_cp,
        "kdc_max_cp": kdc_max_cp,
        "ctf_max_cp": ctf_max_cp,
        "capital_buffer_k0_median": k0_bctc_median,
        "endurance_cycles": endurance_cycles,
        "V": V,
        "p_emp_25": p_emp_25,
        "p_emp_30": p_emp_30,
        "C25_exact": c25_exact,
        "C30_exact": c30_exact,
        "C25_cal": c25_cal,
        "C30_cal": c30_cal,
        "k0_recalc_median": k0_median_recalc,
        "k0_recalc_mean": k0_mean_recalc,
        "k0_max_abs_diff": k0_max_abs_diff,
        "bctc_sector": bctc_sector,
        "bctc_validation": bctc_val,
    }
    print(
        f"[BCTC + Olist Calibration Verified] "
        f"Tickers={n_tickers}, Obs={n_obs}, GM_V={gross_margin_v*100:.2f}%, "
        f"CP_mean={cost_pressure_mean*100:.2f}%, ICT2023(MWG/FRT)={ict_2023_peak_cp*100:.2f}%, "
        f"K0_buf_med={k0_bctc_median:.4f} -> endurance_cycles={endurance_cycles} | "
        f"K0_recalc max_diff={k0_max_abs_diff:.2e} (med={k0_median_recalc:.4f}, mean={k0_mean_recalc:.4f})",
        flush=True,
    )
    return summary


def build_scenarios(calib: dict[str, float]) -> list[dict[str, Any]]:
    """Define the 6 simulation scenarios using calibrated V, C_25, and C_30."""
    V = float(calib["V_calibrated"])
    C25 = float(calib["C_calibrated_25"])
    C30 = float(calib["C_calibrated_30"])
    return [
        {
            "id": "KB1_Baseline",
            "label": "KB1: Cơ sở (p25, λ=0.50, vốn 1.0×)",
            "V": V,
            "C": C25,
            "lam": 0.50,
            "mu": 0.01,
            "capital_scale": 1.0,
            "strategy_col": "Strategy_Hawk",
        },
        {
            "id": "KB2_Strict_p30",
            "label": "KB2: Ngưỡng khắt khe (p30, C=2.8777)",
            "V": V,
            "C": C30,
            "lam": 0.50,
            "mu": 0.01,
            "capital_scale": 1.0,
            "strategy_col": "Strategy_Hawk_30",
        },
        {
            "id": "KB3_Thin_Capital",
            "label": "KB3: Vốn mỏng (0.3× vốn gốc)",
            "V": V,
            "C": C25,
            "lam": 0.50,
            "mu": 0.01,
            "capital_scale": 0.3,
            "strategy_col": "Strategy_Hawk",
        },
        {
            "id": "KB4_Thick_Capital",
            "label": "KB4: Vốn dày (2.0× vốn gốc)",
            "V": V,
            "C": C25,
            "lam": 0.50,
            "mu": 0.01,
            "capital_scale": 2.0,
            "strategy_col": "Strategy_Hawk",
        },
        {
            "id": "KB5_Slow_Learning",
            "label": "KB5: Điều chỉnh chậm (λ=0.10)",
            "V": V,
            "C": C25,
            "lam": 0.10,
            "mu": 0.01,
            "capital_scale": 1.0,
            "strategy_col": "Strategy_Hawk",
        },
        {
            "id": "KB6_Fast_Learning",
            "label": "KB6: Điều chỉnh nhanh (λ=1.00)",
            "V": V,
            "C": C25,
            "lam": 1.00,
            "mu": 0.01,
            "capital_scale": 1.0,
            "strategy_col": "Strategy_Hawk",
        },
    ]


def run_scenario(
    cfg: dict[str, Any],
    sellers_df: pd.DataFrame,
    bootstrap_df: pd.DataFrame,
) -> dict[str, Any]:
    """Execute 30 runs x 200 steps for a single scenario."""
    is_baseline = cfg["id"] == "KB1_Baseline"
    run_model_dfs: list[pd.DataFrame] = []
    run1_extras: dict[str, Any] = {}

    for r in range(N_RUNS):
        seed = BASE_SEED + r
        is_run1 = is_baseline and (r == 0)
        model = PriceWarModel(
            sellers_df=sellers_df,
            bootstrap_df=bootstrap_df,
            V=cfg["V"],
            C=cfg["C"],
            lam=cfg["lam"],
            mu=cfg["mu"],
            capital_scale=cfg["capital_scale"],
            strategy_col=cfg["strategy_col"],
            seed=seed,
            collect_agent_data=is_run1,
        )

        if is_run1:
            run1_extras["grid_t0"] = model.get_grid_snapshot()
            run1_extras["large_hawk_t0"] = model.large_tier_hawk_share()
            run1_extras["init_cap_by_tier"] = {
                t: model.mean_capital_initial_tier(t) for t in TIERS
            }
            run1_extras["init_cap_all"] = float(
                np.mean([a.capital for a in model.agents])
            )

        for step_idx in range(1, N_STEPS + 1):
            model.step()
            if is_run1 and step_idx == 50:
                run1_extras["grid_t50"] = model.get_grid_snapshot()
                run1_extras["same_pair_t50"] = model.same_strategy_neighbor_pair_share()

        if is_run1:
            run1_extras["grid_t200"] = model.get_grid_snapshot()
            run1_extras["large_hawk_t200"] = model.large_tier_hawk_share()
            run1_extras["final_cap_agents"] = pd.DataFrame(
                [
                    {
                        "agent_id": a.agent_id,
                        "initial_tier": a.initial_tier,
                        "final_capital": a.capital,
                    }
                    for a in model.agents
                ]
            )
            run1_extras["agent_df"] = (
                model.datacollector.get_agent_vars_dataframe().reset_index()
            )

        mdf = model.datacollector.get_model_vars_dataframe().copy()
        mdf["Run"] = r + 1
        run_model_dfs.append(mdf)

    all_runs_df = pd.concat(run_model_dfs, ignore_index=True)

    # Steady-state (t = 101..200) per-run averages
    ss_df = all_runs_df[all_runs_df["Step"] > BURN_IN]
    per_run_ss = ss_df.groupby("Run").agg(
        steady_hawk=("Hawk_Share", "mean"),
        steady_payoff=("Mean_Payoff", "mean"),
    )

    per_run_bankrupt = all_runs_df.groupby("Run").agg(
        bankrupt_total=("Bankrupt_Total", "sum"),
        bankrupt_small=("Bankrupt_Small", "sum"),
        bankrupt_mid=("Bankrupt_Mid", "sum"),
        bankrupt_large=("Bankrupt_Large", "sum"),
    )

    return {
        "cfg": cfg,
        "all_runs_df": all_runs_df,
        "per_run_ss": per_run_ss,
        "per_run_bankrupt": per_run_bankrupt,
        "run1_extras": run1_extras,
    }


def compute_table6_1(kb1: dict[str, Any]) -> pd.DataFrame:
    """Compute Table 6.1: steady-state equilibrium, stationarity, payoff loss, and Run 1 spatial metrics."""
    cfg = kb1["cfg"]
    V = cfg["V"]
    C = cfg["C"]
    p_star = V / C  # 1.0 / 2.6316 = 0.3800
    pi_coop = V / 2.0  # 0.5000
    pi_theor = (V / 2.0) * (1.0 - p_star)  # 0.3100

    run_p = kb1["per_run_ss"]["steady_hawk"].to_numpy()
    run_pi = kb1["per_run_ss"]["steady_payoff"].to_numpy()

    p_mean = float(np.mean(run_p))
    p_sd = float(np.std(run_p, ddof=1))
    ci_low, ci_high = stats.t.interval(
        0.95, df=len(run_p) - 1, loc=p_mean, scale=stats.sem(run_p)
    )

    diff_pp = p_mean - p_star
    diff_rel_pct = (p_mean - p_star) / p_star * 100.0
    t_stat, t_pval = stats.ttest_1samp(run_p, p_star)

    # Cross-run average time series p_t for t = 101..200
    all_df = kb1["all_runs_df"]
    p_t_ss = (
        all_df[all_df["Step"] > BURN_IN]
        .groupby("Step")["Hawk_Share"]
        .mean()
        .sort_index()
        .to_numpy()
    )
    dp_t_ss = np.diff(p_t_ss)

    adf_lvl_stat, adf_lvl_p, *_ = adfuller(p_t_ss, autolag="AIC")
    adf_d1_stat, adf_d1_p, *_ = adfuller(dp_t_ss, autolag="AIC")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        kpss_lvl_stat, kpss_lvl_p, *_ = kpss(p_t_ss, regression="c", nlags="auto")
        kpss_d1_stat, kpss_d1_p, *_ = kpss(dp_t_ss, regression="c", nlags="auto")

    pi_mean = float(np.mean(run_pi))
    pi_sd = float(np.std(run_pi, ddof=1))
    loss_coop = pi_mean - pi_coop
    loss_coop_pct = loss_coop / pi_coop * 100.0
    loss_theor = pi_mean - pi_theor
    loss_theor_pct = loss_theor / pi_theor * 100.0

    r1 = kb1["run1_extras"]

    rows = [
        {
            "Chi_Tieu": "Tỷ lệ Diều hâu ổn định (p_bar_Mesa)",
            "Gia_Tri": round(p_mean, 6),
            "SD_hoac_Thong_Ke": round(p_sd, 6),
            "p_value": np.nan,
            "Ghi_Chu": f"{p_mean*100:.2f}% ± {p_sd*100:.2f}% | 95% CI: [{ci_low*100:.2f}%, {ci_high*100:.2f}%]",
        },
        {
            "Chi_Tieu": "Mốc cân bằng lý thuyết (p* = V/C)",
            "Gia_Tri": round(p_star, 6),
            "SD_hoac_Thong_Ke": np.nan,
            "p_value": np.nan,
            "Ghi_Chu": f"{p_star*100:.2f}%",
        },
        {
            "Chi_Tieu": "Chênh lệch so với lý thuyết (p_bar_Mesa - p*)",
            "Gia_Tri": round(diff_pp, 6),
            "SD_hoac_Thong_Ke": round(diff_rel_pct, 4),
            "p_value": np.nan,
            "Ghi_Chu": f"+{diff_pp*100:.2f} điểm % (tăng +{diff_rel_pct:.2f}%)",
        },
        {
            "Chi_Tieu": "One-sample t-test (H0: p_bar_Mesa = 0.38)",
            "Gia_Tri": round(float(t_stat), 4),
            "SD_hoac_Thong_Ke": len(run_p) - 1,
            "p_value": float(t_pval),
            "Ghi_Chu": f"t = {t_stat:.4f}, p = {t_pval:.3e}",
        },
        {
            "Chi_Tieu": "ADF test — Bậc gốc (t=101..200)",
            "Gia_Tri": round(float(adf_lvl_stat), 4),
            "SD_hoac_Thong_Ke": np.nan,
            "p_value": round(float(adf_lvl_p), 6),
            "Ghi_Chu": f"ADF(level) = {adf_lvl_stat:.4f} (p={adf_lvl_p:.4f})",
        },
        {
            "Chi_Tieu": "ADF test — Sai phân bậc 1 (t=101..200)",
            "Gia_Tri": round(float(adf_d1_stat), 4),
            "SD_hoac_Thong_Ke": np.nan,
            "p_value": round(float(adf_d1_p), 6),
            "Ghi_Chu": f"ADF(diff1) = {adf_d1_stat:.4f} (p={adf_d1_p:.4f})",
        },
        {
            "Chi_Tieu": "KPSS test — Bậc gốc (t=101..200)",
            "Gia_Tri": round(float(kpss_lvl_stat), 4),
            "SD_hoac_Thong_Ke": np.nan,
            "p_value": round(float(kpss_lvl_p), 6),
            "Ghi_Chu": f"KPSS(level) = {kpss_lvl_stat:.4f} (p={kpss_lvl_p:.4f})",
        },
        {
            "Chi_Tieu": "KPSS test — Sai phân bậc 1 (t=101..200)",
            "Gia_Tri": round(float(kpss_d1_stat), 4),
            "SD_hoac_Thong_Ke": np.nan,
            "p_value": round(float(kpss_d1_p), 6),
            "Ghi_Chu": f"KPSS(diff1) = {kpss_d1_stat:.4f} (p={kpss_d1_p:.4f})",
        },
        {
            "Chi_Tieu": "Lợi nhuận trung bình mỗi cửa hàng (pi_bar)",
            "Gia_Tri": round(pi_mean, 6),
            "SD_hoac_Thong_Ke": round(pi_sd, 6),
            "p_value": np.nan,
            "Ghi_Chu": f"{pi_mean:.4f} ± {pi_sd:.4f}",
        },
        {
            "Chi_Tieu": "Lợi nhuận khi cùng giữ giá (p = 0)",
            "Gia_Tri": round(pi_coop, 6),
            "SD_hoac_Thong_Ke": np.nan,
            "p_value": np.nan,
            "Ghi_Chu": f"{pi_coop:.4f}",
        },
        {
            "Chi_Tieu": "Mất lợi nhuận so với cùng giữ giá",
            "Gia_Tri": round(loss_coop, 6),
            "SD_hoac_Thong_Ke": round(loss_coop_pct, 4),
            "p_value": np.nan,
            "Ghi_Chu": f"{loss_coop:.4f} ({loss_coop_pct:.2f}%)",
        },
        {
            "Chi_Tieu": "Lợi nhuận cân bằng lý thuyết (tại p* = 38%)",
            "Gia_Tri": round(pi_theor, 6),
            "SD_hoac_Thong_Ke": np.nan,
            "p_value": np.nan,
            "Ghi_Chu": f"{pi_theor:.4f}",
        },
        {
            "Chi_Tieu": "Mất lợi nhuận thêm so với cân bằng lý thuyết",
            "Gia_Tri": round(loss_theor, 6),
            "SD_hoac_Thong_Ke": round(loss_theor_pct, 4),
            "p_value": np.nan,
            "Ghi_Chu": f"{loss_theor:.4f} ({loss_theor_pct:.2f}%)",
        },
        {
            "Chi_Tieu": "Run 1: Tỷ lệ cặp hàng xóm cùng chiến lược tại t=50",
            "Gia_Tri": round(float(r1["same_pair_t50"]), 6),
            "SD_hoac_Thong_Ke": np.nan,
            "p_value": np.nan,
            "Ghi_Chu": f"{r1['same_pair_t50']*100:.2f}%",
        },
        {
            "Chi_Tieu": "Run 1: Tỷ lệ Diều hâu nhóm Large_Top25 tại t=0 và t=200",
            "Gia_Tri": round(float(r1["large_hawk_t0"]), 6),
            "SD_hoac_Thong_Ke": round(float(r1["large_hawk_t200"]), 6),
            "p_value": np.nan,
            "Ghi_Chu": f"t=0: {r1['large_hawk_t0']*100:.2f}% -> t=200: {r1['large_hawk_t200']*100:.2f}%",
        },
    ]
    return pd.DataFrame(rows)


def compute_table6_2(kb1: dict[str, Any], sellers_df: pd.DataFrame) -> pd.DataFrame:
    """Compute Table 6.2: tier-level bankruptcies, initial/final capital, steady payoff, ANOVA & Kruskal-Wallis."""
    b_runs = kb1["per_run_bankrupt"]
    r1 = kb1["run1_extras"]
    final_cap_df = r1["final_cap_agents"]
    agent_df = r1["agent_df"]

    # Steady-state payoff per agent (grouped by initial_tier) in Run 1
    ss_agent_payoff = (
        agent_df[agent_df["Step"] > BURN_IN]
        .groupby(["AgentID", "initial_tier"], as_index=False)["payoff"]
        .mean()
    )

    tier_col_map = {
        "Small_Bottom25": "bankrupt_small",
        "Mid_50": "bankrupt_mid",
        "Large_Top25": "bankrupt_large",
    }
    total_bankrupt_30 = int(b_runs["bankrupt_total"].sum())

    rows = []
    bankrupt_groups = []
    final_cap_groups = []
    steady_payoff_groups = []

    for tier in TIERS:
        n_shops = int((sellers_df["Seller_Tier"] == tier).sum())
        b_arr = b_runs[tier_col_map[tier]].to_numpy()
        b_sum = int(b_arr.sum())
        b_share_pct = (b_sum / total_bankrupt_30 * 100.0) if total_bankrupt_30 > 0 else 0.0
        b_mean = float(np.mean(b_arr))
        b_sd = float(np.std(b_arr, ddof=1))
        b_rate_pct = b_mean / n_shops * 100.0

        init_cap = r1["init_cap_by_tier"][tier]
        fcap_arr = final_cap_df.loc[final_cap_df["initial_tier"] == tier, "final_capital"].to_numpy()
        spay_arr = ss_agent_payoff.loc[ss_agent_payoff["initial_tier"] == tier, "payoff"].to_numpy()

        bankrupt_groups.append(b_arr)
        final_cap_groups.append(fcap_arr)
        steady_payoff_groups.append(spay_arr)

        rows.append(
            {
                "Nhom_Doanh_Nghiep": TIER_LABELS_VI[tier],
                "So_Shop": n_shops,
                "Tong_Pha_San_30_Runs": b_sum,
                "Ty_Trong_Pha_San_Pct": round(b_share_pct, 2),
                "TB_Pha_San_Per_Run": round(b_mean, 4),
                "SD_Pha_San_Per_Run": round(b_sd, 4),
                "Ty_Le_Pha_San_Nhom_Pct": round(b_rate_pct, 2),
                "Von_Dau_Ky_TB_Run1": round(float(init_cap), 4),
                "Von_Cuoi_Ky_TB_Run1": round(float(np.mean(fcap_arr)), 4),
                "Lai_On_Dinh_TB_Run1": round(float(np.mean(spay_arr)), 4),
            }
        )

    # Total / Industry row
    tot_arr = b_runs["bankrupt_total"].to_numpy()
    tot_mean = float(np.mean(tot_arr))
    tot_sd = float(np.std(tot_arr, ddof=1))
    rows.append(
        {
            "Nhom_Doanh_Nghiep": "Tổng / Toàn ngành",
            "So_Shop": len(sellers_df),
            "Tong_Pha_San_30_Runs": total_bankrupt_30,
            "Ty_Trong_Pha_San_Pct": 100.0,
            "TB_Pha_San_Per_Run": round(tot_mean, 4),
            "SD_Pha_San_Per_Run": round(tot_sd, 4),
            "Ty_Le_Pha_San_Nhom_Pct": round(tot_mean / len(sellers_df) * 100.0, 2),
            "Von_Dau_Ky_TB_Run1": round(r1["init_cap_all"], 4),
            "Von_Cuoi_Ky_TB_Run1": round(float(final_cap_df["final_capital"].mean()), 4),
            "Lai_On_Dinh_TB_Run1": round(float(ss_agent_payoff["payoff"].mean()), 4),
        }
    )

    # ANOVA & Kruskal-Wallis tests across 3 groups
    f_b, p_fb = stats.f_oneway(*bankrupt_groups)
    f_k, p_fk = stats.f_oneway(*final_cap_groups)
    f_pi, p_fpi = stats.f_oneway(*steady_payoff_groups)

    h_b, p_hb = stats.kruskal(*bankrupt_groups)
    h_k, p_hk = stats.kruskal(*final_cap_groups)
    h_pi, p_hpi = stats.kruskal(*steady_payoff_groups)

    rows.append(
        {
            "Nhom_Doanh_Nghiep": "Kiểm định ANOVA (F / p)",
            "So_Shop": np.nan,
            "Tong_Pha_San_30_Runs": np.nan,
            "Ty_Trong_Pha_San_Pct": np.nan,
            "TB_Pha_San_Per_Run": round(float(f_b), 4),
            "SD_Pha_San_Per_Run": float(p_fb),
            "Ty_Le_Pha_San_Nhom_Pct": np.nan,
            "Von_Dau_Ky_TB_Run1": np.nan,
            "Von_Cuoi_Ky_TB_Run1": f"F={f_k:.4f} (p={p_fk:.3e})",
            "Lai_On_Dinh_TB_Run1": f"F={f_pi:.4f} (p={p_fpi:.4f})",
        }
    )
    rows.append(
        {
            "Nhom_Doanh_Nghiep": "Kiểm định Kruskal-Wallis (H / p)",
            "So_Shop": np.nan,
            "Tong_Pha_San_30_Runs": np.nan,
            "Ty_Trong_Pha_San_Pct": np.nan,
            "TB_Pha_San_Per_Run": round(float(h_b), 4),
            "SD_Pha_San_Per_Run": float(p_hb),
            "Ty_Le_Pha_San_Nhom_Pct": np.nan,
            "Von_Dau_Ky_TB_Run1": np.nan,
            "Von_Cuoi_Ky_TB_Run1": f"H={h_k:.4f} (p={p_hk:.3e})",
            "Lai_On_Dinh_TB_Run1": f"H={h_pi:.4f} (p={p_hpi:.4f})",
        }
    )
    return pd.DataFrame(rows)


def compute_table6_4(results: dict[str, dict[str, Any]]) -> pd.DataFrame:
    """Compute Table 6.4: sensitivity analysis across all 6 scenarios."""
    kb1_b_mean = float(results["KB1_Baseline"]["per_run_bankrupt"]["bankrupt_total"].mean())
    rows = []
    for scen_id, res in results.items():
        cfg = res["cfg"]
        ss = res["per_run_ss"]
        br = res["per_run_bankrupt"]
        b_mean = float(br["bankrupt_total"].mean())
        ratio = b_mean / kb1_b_mean if kb1_b_mean > 0 else np.nan
        pct_chg = (ratio - 1.0) * 100.0
        rows.append(
            {
                "Scenario_ID": scen_id,
                "Kich_Ban": cfg["label"],
                "Steady_Hawk_Mean_Pct": round(float(ss["steady_hawk"].mean()) * 100.0, 2),
                "Steady_Hawk_SD_Pct": round(float(ss["steady_hawk"].std(ddof=1)) * 100.0, 2),
                "Steady_Payoff_Mean": round(float(ss["steady_payoff"].mean()), 4),
                "Steady_Payoff_SD": round(float(ss["steady_payoff"].std(ddof=1)), 4),
                "Bankrupt_Total_Mean": round(b_mean, 2),
                "Bankrupt_Total_SD": round(float(br["bankrupt_total"].std(ddof=1)), 2),
                "Bankrupt_Small_Mean": round(float(br["bankrupt_small"].mean()), 2),
                "Bankrupt_Mid_Mean": round(float(br["bankrupt_mid"].mean()), 2),
                "Bankrupt_Large_Mean": round(float(br["bankrupt_large"].mean()), 2),
                "Ratio_vs_Baseline": round(ratio, 2),
                "Pct_Change_vs_Baseline": round(pct_chg, 1),
            }
        )
    return pd.DataFrame(rows)


def build_stata_panel_df(kb1: dict[str, Any]) -> pd.DataFrame:
    """Build 80,000-row raw micro panel DataFrame from Run 1 of KB1_Baseline for Stata."""
    adf = kb1["run1_extras"]["agent_df"].copy()

    # Keep only the 9 raw columns (no precomputed log or tier dummy variables)
    panel = pd.DataFrame(
        {
            "agent_id": adf["agent_id"].astype(int),
            "step": adf["Step"].astype(int),
            "seller_tier": adf["seller_tier"].astype(str),
            "strategy_hawk": adf["next_strategy_hawk"].astype(int),
            "lag_strategy_h": adf["current_strategy_hawk"].astype(int),
            "neighbor_hawk_share": adf["neighbor_hawk_share"].astype(float),
            "lag_capital": adf["lag_capital"].astype(float),
            "payoff": adf["payoff"].astype(float),
            "bankrupt": adf["bankrupt"].astype(int),
        }
    )
    return panel.sort_values(["agent_id", "step"]).reset_index(drop=True)


def export_stata_panel(kb1: dict[str, Any], out_path: str) -> pd.DataFrame:
    """Export 80,000-row raw micro panel from Run 1 of KB1_Baseline to CSV for Stata."""
    panel = build_stata_panel_df(kb1)
    panel.to_csv(out_path, index=False)
    return panel


def _style_ax(ax: plt.Axes, grid_axis: str = "both") -> None:
    """Apply clean publication-grade styling to a Matplotlib Axes."""
    ax.set_facecolor("#F8FAFC")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#94A3B8")
    ax.spines["bottom"].set_color("#94A3B8")
    ax.spines["left"].set_linewidth(0.9)
    ax.spines["bottom"].set_linewidth(0.9)
    ax.tick_params(colors="#334155", labelsize=9.5)
    ax.grid(True, axis=grid_axis, linestyle="--", linewidth=0.7, color="#CBD5E1", alpha=0.65, zorder=0)


def _write_styled_sheet(
    wb: openpyxl.Workbook,
    sheet_name: str,
    title_text: str,
    df: pd.DataFrame,
    num_formats: dict[int, str],
    bold_keys: set[str],
) -> None:
    """Write a single cleanly formatted table sheet into an openpyxl Workbook."""
    title_font = Font(name="Calibri", size=12, bold=True, color="1F4E79")
    header_font = Font(name="Calibri", size=10.5, bold=True, color="FFFFFF")
    body_font = Font(name="Calibri", size=10.5, color="1E293B")
    bold_font = Font(name="Calibri", size=10.5, bold=True, color="0F172A")

    header_fill = PatternFill("solid", fgColor="1F4E79")
    zebra_fill = PatternFill("solid", fgColor="F8FAFC")
    highlight_fill = PatternFill("solid", fgColor="E6F2FF")

    thin_side = Side(style="thin", color="CBD5E1")
    med_bottom = Side(style="medium", color="1F4E79")
    cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
    header_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=med_bottom)

    ws = wb.create_sheet(title=sheet_name)
    n_cols = len(df.columns)

    # Row 1: Title banner
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=n_cols)
    t_cell = ws.cell(row=1, column=1, value=title_text)
    t_cell.font = title_font
    t_cell.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 26

    # Row 2: Column headers
    ws.row_dimensions[2].height = 26
    for c_idx, col_name in enumerate(df.columns, start=1):
        cell = ws.cell(row=2, column=c_idx, value=str(col_name))
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = header_border

    # Data rows starting at row 3
    for r_offset, row_vals in enumerate(df.itertuples(index=False)):
        r_idx = 3 + r_offset
        ws.row_dimensions[r_idx].height = 21
        is_bold = str(row_vals[0]) in bold_keys
        for c_idx, val in enumerate(row_vals, start=1):
            if hasattr(val, "item"):
                val = val.item()
            cell = ws.cell(row=r_idx, column=c_idx, value=val)
            cell.font = bold_font if is_bold else body_font
            if is_bold:
                cell.fill = highlight_fill
            elif r_offset % 2 == 1:
                cell.fill = zebra_fill
            cell.border = cell_border

            if isinstance(val, (int, float)):
                cell.alignment = Alignment(horizontal="right", vertical="center")
                if c_idx in num_formats:
                    if abs(val) > 0 and abs(val) < 1e-4:
                        cell.number_format = "0.00E+00"
                    else:
                        cell.number_format = num_formats[c_idx]
            else:
                align_h = "left" if c_idx in (1, 2, n_cols) else "center"
                cell.alignment = Alignment(horizontal=align_h, vertical="center")

    for c_idx in range(1, n_cols + 1):
        col_letter = get_column_letter(c_idx)
        max_len = len(str(df.columns[c_idx - 1]))
        for r_idx in range(3, 3 + len(df)):
            v = ws.cell(row=r_idx, column=c_idx).value
            s_len = len(f"{v:.4f}") if isinstance(v, float) else len(str(v))
            if s_len > max_len:
                max_len = s_len
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 12), 54)

    ws.freeze_panes = "A3"
    ws.views.sheetView[0].showGridLines = True


def export_excel_tables(
    t61: pd.DataFrame,
    t62: pd.DataFrame,
    t64: pd.DataFrame,
    out_dir: str,
) -> None:
    """Export Tables 6.1, 6.2, and 6.4 into cleanly formatted individual .xlsx files."""
    specs = [
        (
            "table6_1.xlsx",
            "Bang_6_1",
            "BẢNG 6.1: KIỂM ĐỊNH TRẠNG THÁI DỪNG, SO SÁNH CÂN BẰNG VÀ LỢI NHUẬN (t = 101–200)",
            t61.fillna("—"),
            {2: "0.0000", 3: "0.0000", 4: "0.0000"},
            set(),
        ),
        (
            "table6_2.xlsx",
            "Bang_6_2",
            "BẢNG 6.2: SO SÁNH PHÁ SẢN, VỐN VÀ LỢI NHUẬN THEO 3 PHÂN TẦNG QUY MÔ (KB1 BASELINE)",
            t62.fillna("—"),
            {2: "#,##0", 3: "#,##0", 4: "0.00", 5: "0.0000", 6: "0.0000", 7: "0.00", 8: "0.0000", 9: "0.0000", 10: "0.0000"},
            {"Tổng / Toàn ngành"},
        ),
        (
            "table6_4.xlsx",
            "Bang_6_4",
            "BẢNG 6.4: PHÂN TÍCH ĐỘ NHẠY QUA 6 KỊCH BẢN MÔ PHỎNG (30 RUNS × 200 CHU KỲ)",
            t64.fillna("—"),
            {3: "0.00", 4: "0.00", 5: "0.0000", 6: "0.0000", 7: "0.00", 8: "0.00", 9: "0.00", 10: "0.00", 11: "0.00", 12: "0.00", 13: "0.0"},
            {"KB1_Baseline"},
        ),
    ]

    for filename, sheet_name, title_text, df, num_formats, bold_keys in specs:
        wb = openpyxl.Workbook()
        wb.remove(wb.active)
        _write_styled_sheet(wb, sheet_name, title_text, df, num_formats, bold_keys)
        wb.save(os.path.join(out_dir, filename))


def plot_fig6_1(kb1: dict[str, Any], out_path: str) -> None:
    """Figure 6.1: Convergence of Hawk share p_t (mean ± 1 SD across 30 runs)."""
    df = kb1["all_runs_df"]
    stats_t = df.groupby("Step")["Hawk_Share"].agg(["mean", "std"]).reset_index()
    steps = stats_t["Step"].to_numpy()
    mean_p = stats_t["mean"].to_numpy() * 100.0
    sd_p = stats_t["std"].to_numpy() * 100.0

    p_mesa = float(kb1["per_run_ss"]["steady_hawk"].mean()) * 100.0
    p_sd = float(kb1["per_run_ss"]["steady_hawk"].std(ddof=1)) * 100.0
    p_star = (kb1["cfg"]["V"] / kb1["cfg"]["C"]) * 100.0

    fig, ax = plt.subplots(figsize=(10.8, 5.8), dpi=300, facecolor="#FFFFFF")
    _style_ax(ax)

    # Shaded Burn-in & Steady-state regions
    ax.axvspan(1, BURN_IN, color="#E2E8F0", alpha=0.45, zorder=1)
    ax.axvline(BURN_IN, color="#475569", linestyle="--", linewidth=1.4, zorder=2, label="Mốc Burn-in (t = 100)")

    # Reference benchmarks
    ax.axhline(p_star, color="#1F4E79", linestyle=":", linewidth=1.9, zorder=2, label=f"Mốc lý thuyết p* = V/C = {p_star:.2f}%")
    ax.axhline(p_mesa, color="#1E8449", linestyle="-.", linewidth=1.7, zorder=2, label=f"Cân bằng không gian p̄_Mesa = {p_mesa:.2f}%")

    # Main convergence curve + SD band
    ax.fill_between(
        steps,
        mean_p - sd_p,
        mean_p + sd_p,
        color="#D64541",
        alpha=0.18,
        zorder=3,
        label="Dải biến động ±1 SD (30 runs)",
    )
    ax.plot(steps, mean_p, color="#C0392B", linewidth=2.5, zorder=4, label="Tỷ lệ Diều hâu TB (p_t)")

    # Region headers & gap annotation
    ax.text(50, 56.8, "Giai đoạn Burn-in (t = 1–100)", ha="center", va="center",
            fontsize=9.5, color="#475569", fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.3", facecolor="white", edgecolor="#CBD5E1", alpha=0.9))
    ax.text(150, 56.8, "Trạng thái dừng (t = 101–200)", ha="center", va="center",
            fontsize=9.5, color="#0F172A", fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.3", facecolor="#ECFDF5", edgecolor="#A7F3D0", alpha=0.95))

    ax.annotate(
        f"Chênh lệch: +{p_mesa - p_star:.2f} điểm %\n(p̄_Mesa = {p_mesa:.2f}% ± {p_sd:.2f}%)",
        xy=(160, p_mesa),
        xytext=(132, 43.2),
        fontsize=9.2,
        fontweight="bold",
        color="#1E293B",
        bbox=dict(boxstyle="round,pad=0.35", facecolor="white", edgecolor="#1E8449", linewidth=1.0),
        arrowprops=dict(arrowstyle="->", color="#1E8449", lw=1.3),
        zorder=5,
    )

    fig.suptitle(
        "Hình 6.1: Quỹ đạo hội tụ tỷ lệ chiến lược Diều hâu (p_t) qua 200 chu kỳ",
        fontsize=13,
        fontweight="bold",
        color="#0F172A",
        y=0.97,
    )
    ax.set_title(
        "Kịch bản cơ sở (V = 1,00; C = 2,6316; λ = 0,50; μ = 0,01 — Trung bình 30 lần chạy)",
        fontsize=10,
        color="#475569",
        pad=10,
    )
    ax.set_xlabel("Chu kỳ mô phỏng (t)", fontsize=10.5, fontweight="bold", color="#1E293B")
    ax.set_ylabel("Tỷ lệ cửa hàng chọn Diều hâu (%)", fontsize=10.5, fontweight="bold", color="#1E293B")
    ax.set_xlim(1, N_STEPS)
    ax.set_ylim(31, 59)
    ax.legend(loc="lower right", frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=9.2)

    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def plot_fig6_2(kb1: dict[str, Any], out_path: str) -> None:
    """Figure 6.2: 20x20 spatial grid snapshots of Run 1 at t=0, t=50, t=200."""
    r1 = kb1["run1_extras"]
    snapshots = [
        ("t = 0 (Khởi tạo Olist)", r1["grid_t0"]),
        ("t = 50 (Đang chuyển tiếp)", r1["grid_t50"]),
        ("t = 200 (Trạng thái dừng)", r1["grid_t200"]),
    ]

    cmap = ListedColormap(["#2E6F9E", "#D94E4E"])  # 0 = Dove (Steel Blue), 1 = Hawk (Coral Red)
    fig, axes = plt.subplots(1, 3, figsize=(14.8, 5.6), dpi=300, facecolor="#FFFFFF")

    for ax, (title, (strat_grid, large_mask)) in zip(axes, snapshots):
        ax.imshow(strat_grid, cmap=cmap, vmin=0, vmax=1, origin="lower", interpolation="nearest")
        # Crisp lattice cell borders
        ax.set_xticks(np.arange(-0.5, 20, 1), minor=True)
        ax.set_yticks(np.arange(-0.5, 20, 1), minor=True)
        ax.grid(which="minor", color="white", linestyle="-", linewidth=0.5, alpha=0.55)
        ax.tick_params(which="minor", bottom=False, left=False)

        ys, xs = np.where(large_mask)
        ax.scatter(
            xs,
            ys,
            marker="D",
            s=30,
            facecolor="#F7C948",
            edgecolor="#0F172A",
            linewidth=0.75,
            zorder=3,
        )
        hawk_pct = strat_grid.mean() * 100.0
        large_hawk_pct = strat_grid[large_mask].mean() * 100.0
        ax.set_title(
            f"{title}\nDiều hâu toàn lưới: {hawk_pct:.1f}% | Nhóm lớn: {large_hawk_pct:.1f}%",
            fontsize=10.2,
            fontweight="bold",
            color="#0F172A",
            pad=8,
        )
        ax.set_xticks(range(0, 20, 5))
        ax.set_yticks(range(0, 20, 5))
        ax.tick_params(colors="#334155", labelsize=9)
        ax.set_xlabel("Tọa độ X", fontsize=9.8, fontweight="bold", color="#1E293B", labelpad=5)
        ax.set_ylabel("Tọa độ Y", fontsize=9.8, fontweight="bold", color="#1E293B")
        for sp in ax.spines.values():
            sp.set_color("#334155")
            sp.set_linewidth(1.0)

    legend_handles = [
        Patch(facecolor="#D94E4E", edgecolor="#0F172A", linewidth=0.7, label="Diều hâu — Giảm giá (H)"),
        Patch(facecolor="#2E6F9E", edgecolor="#0F172A", linewidth=0.7, label="Bồ câu — Giữ giá (D)"),
        Line2D(
            [0], [0], marker="D", color="w", label="Doanh nghiệp lớn (Large_Top25)",
            markerfacecolor="#F7C948", markeredgecolor="#0F172A", markersize=7.5,
        ),
    ]
    fig.suptitle(
        "Hình 6.2: Phân bố không gian chiến lược trên lưới 20 × 20 (Run 1 — Kịch bản cơ sở)",
        fontsize=13,
        fontweight="bold",
        color="#0F172A",
        y=0.96,
    )
    fig.subplots_adjust(left=0.05, right=0.98, top=0.81, bottom=0.20, wspace=0.22)
    fig.legend(
        handles=legend_handles,
        loc="lower center",
        ncol=3,
        frameon=True,
        facecolor="#F8FAFC",
        edgecolor="#CBD5E1",
        fontsize=10,
        bbox_to_anchor=(0.5, 0.02),
    )
    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def plot_fig6_3(kb1: dict[str, Any], out_path: str) -> None:
    """Figure 6.3: Cumulative bankruptcies (30 runs) & average capital trajectory (Run 1) by tier."""
    df = kb1["all_runs_df"]
    r1_df = df[df["Run"] == 1].sort_values("Step")

    cum_cols = {
        "Small_Bottom25": ("Cum_Bankrupt_Small", "#C0392B", "Nhóm nhỏ (Small_Bottom25)"),
        "Mid_50": ("Cum_Bankrupt_Mid", "#1F4E79", "Nhóm vừa (Mid_50)"),
        "Large_Top25": ("Cum_Bankrupt_Large", "#1E8449", "Nhóm lớn (Large_Top25)"),
    }
    cap_cols = {
        "Small_Bottom25": ("Mean_Cap_Small", "#C0392B", "Nhóm nhỏ (t=0)"),
        "Mid_50": ("Mean_Cap_Mid", "#1F4E79", "Nhóm vừa (t=0)"),
        "Large_Top25": ("Mean_Cap_Large", "#1E8449", "Nhóm lớn (t=0)"),
    }

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.0, 5.7), dpi=300, facecolor="#FFFFFF")
    _style_ax(ax1)
    _style_ax(ax2)

    # Panel A: Cumulative bankruptcies mean ± 1 SD over 30 runs
    ax1.axvspan(1, BURN_IN, color="#E2E8F0", alpha=0.40, zorder=1)
    for _, (col, color, label) in cum_cols.items():
        agg = df.groupby("Step")[col].agg(["mean", "std"]).reset_index()
        s = agg["Step"].to_numpy()
        m = agg["mean"].to_numpy()
        sd = agg["std"].to_numpy()
        ax1.fill_between(s, np.maximum(0, m - sd), m + sd, color=color, alpha=0.14, zorder=2)
        ax1.plot(s, m, color=color, linewidth=2.3, label=label, zorder=3)
        ax1.text(202, m[-1], f"{m[-1]:.2f}", color=color, fontsize=9.2, fontweight="bold", va="center")

    ax1.axvline(BURN_IN, color="#64748B", linestyle="--", linewidth=1.2, zorder=2)
    ax1.text(
        103, 18.2, "← Burn-in (t=1–100) | Ổn định (t=101–200) →",
        ha="left", va="center", fontsize=8.6, color="#475569", fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor="#CBD5E1", alpha=0.9),
    )
    ax1.set_title("Panel A: Số vụ phá sản cộng dồn TB (±1 SD, 30 runs)", fontsize=11, fontweight="bold", color="#0F172A", pad=8)
    ax1.set_xlabel("Chu kỳ mô phỏng (t)", fontsize=10.2, fontweight="bold", color="#1E293B")
    ax1.set_ylabel("Số vụ phá sản cộng dồn", fontsize=10.2, fontweight="bold", color="#1E293B")
    ax1.set_xlim(1, 214)
    ax1.legend(loc="upper left", frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=9.2)

    # Panel B: Average capital trajectory by initial tier (Run 1)
    steps_r1 = r1_df["Step"].to_numpy()
    for _, (col, color, label) in cap_cols.items():
        vals = r1_df[col].to_numpy()
        ax2.plot(steps_r1, vals, color=color, linewidth=2.4, label=label, zorder=3)
        ax2.text(202, vals[-1], f"{vals[-1]:.2f}", color=color, fontsize=9.2, fontweight="bold", va="center")

    ax2.axvline(BURN_IN, color="#64748B", linestyle="--", linewidth=1.2, zorder=2)
    ax2.set_title("Panel B: Quỹ đạo tích lũy vốn TB theo nhóm ban đầu (Run 1)", fontsize=11, fontweight="bold", color="#0F172A", pad=8)
    ax2.set_xlabel("Chu kỳ mô phỏng (t)", fontsize=10.2, fontweight="bold", color="#1E293B")
    ax2.set_ylabel("Mức vốn trung bình (K_t)", fontsize=10.2, fontweight="bold", color="#1E293B")
    ax2.set_xlim(1, 216)
    ax2.legend(loc="upper left", frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=9.2)

    fig.suptitle(
        "Hình 6.3: Phá sản cộng dồn và Tích lũy vốn theo 3 phân tầng quy mô",
        fontsize=13,
        fontweight="bold",
        color="#0F172A",
        y=0.98,
    )
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def plot_fig6_4(table6_4: pd.DataFrame, out_path: str) -> None:
    """Figure 6.4: Horizontal 2-panel comparison across the 6 sensitivity scenarios."""
    df_plot = table6_4.iloc[::-1].reset_index(drop=True)  # Put KB1 at top
    y = np.arange(len(df_plot))
    labels = df_plot["Kich_Ban"].tolist()

    colors_a = [
        "#1E8449" if sid == "KB1_Baseline" else "#2B6CB0"
        for sid in df_plot["Scenario_ID"]
    ]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.0, 6.0), dpi=300, sharey=True, facecolor="#FFFFFF")
    _style_ax(ax1, grid_axis="x")
    _style_ax(ax2, grid_axis="x")

    # Subtle highlight band for KB1 Baseline row
    kb1_idx = int(df_plot.index[df_plot["Scenario_ID"] == "KB1_Baseline"][0])
    ax1.axhspan(kb1_idx - 0.42, kb1_idx + 0.42, color="#E8F8F5", zorder=0)
    ax2.axhspan(kb1_idx - 0.42, kb1_idx + 0.42, color="#E8F8F5", zorder=0)

    # Panel A: Steady-state Hawk share (%)
    hawk_m = df_plot["Steady_Hawk_Mean_Pct"].to_numpy()
    hawk_sd = df_plot["Steady_Hawk_SD_Pct"].to_numpy()
    ax1.barh(
        y, hawk_m, xerr=hawk_sd, height=0.58, color=colors_a, alpha=0.90,
        capsize=4, edgecolor="#1E293B", linewidth=0.8, error_kw={"ecolor": "#1E293B", "lw": 1.1}, zorder=2
    )
    ax1.axvline(38.0, color="#C0392B", linestyle="--", linewidth=1.6, zorder=3, label="Mốc lý thuyết p25 (p* = 38,0%)")
    for idx, (val, sd) in enumerate(zip(hawk_m, hawk_sd)):
        ax1.text(val + sd + 0.7, idx, f"{val:.2f}%", va="center", fontsize=9.3, fontweight="bold", color="#0F172A")
    ax1.set_yticks(y)
    ax1.set_yticklabels(labels, fontsize=9.8, fontweight="bold", color="#1E293B")
    ax1.set_xlim(0, 60)
    ax1.set_ylim(-0.65, len(df_plot) - 0.35)
    ax1.set_xlabel("Tỷ lệ Diều hâu ổn định (%)", fontsize=10.2, fontweight="bold", color="#1E293B")
    ax1.set_title("Panel A: Tỷ lệ chiến tranh giá ổn định (±1 SD)", fontsize=11, fontweight="bold", color="#0F172A", pad=8)
    ax1.legend(loc="upper center", bbox_to_anchor=(0.5, -0.14), frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=9.2)

    # Panel B: Total mean bankruptcies per run
    bank_m = df_plot["Bankrupt_Total_Mean"].to_numpy()
    bank_sd = df_plot["Bankrupt_Total_SD"].to_numpy()
    pct_chgs = df_plot["Pct_Change_vs_Baseline"].to_numpy()
    colors_b = [
        "#1E8449" if sid == "KB1_Baseline" else ("#C0392B" if m > 25 else "#D97706")
        for sid, m in zip(df_plot["Scenario_ID"], bank_m)
    ]
    ax2.barh(
        y, bank_m, xerr=bank_sd, height=0.58, color=colors_b, alpha=0.90,
        capsize=4, edgecolor="#1E293B", linewidth=0.8, error_kw={"ecolor": "#1E293B", "lw": 1.1}, zorder=2
    )
    for idx, (sid, val, sd, pchg) in enumerate(zip(df_plot["Scenario_ID"], bank_m, bank_sd, pct_chgs)):
        txt = f"{val:.2f} (Gốc)" if sid == "KB1_Baseline" else f"{val:.2f} ({pchg:+.1f}%)"
        ax2.text(val + sd + 0.9, idx, txt, va="center", fontsize=9.1, fontweight="bold", color="#0F172A")
    ax2.set_xlim(0, max(bank_m + bank_sd) * 1.30)
    ax2.set_xlabel("Tổng số vụ phá sản TB / run", fontsize=10.2, fontweight="bold", color="#1E293B")
    ax2.set_title("Panel B: Tổng số vụ phá sản trung bình (±1 SD)", fontsize=11, fontweight="bold", color="#0F172A", pad=8)

    fig.suptitle(
        "Hình 6.4: Kiểm tra độ nhạy qua 6 kịch bản mô phỏng (30 runs × 200 chu kỳ)",
        fontsize=13,
        fontweight="bold",
        color="#0F172A",
        y=0.98,
    )
    plt.tight_layout(rect=[0, 0.05, 1, 0.94])
    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def verify_pipeline_without_overwrite(
    calib: dict[str, float],
    sellers_df: pd.DataFrame,
    bootstrap_df: pd.DataFrame,
) -> None:
    """Verify Run 1 (KB1_Baseline, seed=42) reproduces existing outputs/panel_agent_80k_stata.csv identically."""
    cfg = build_scenarios(calib)[0]
    model = PriceWarModel(
        sellers_df=sellers_df,
        bootstrap_df=bootstrap_df,
        V=cfg["V"],
        C=cfg["C"],
        lam=cfg["lam"],
        mu=cfg["mu"],
        capital_scale=cfg["capital_scale"],
        strategy_col=cfg["strategy_col"],
        seed=BASE_SEED,
        collect_agent_data=True,
    )
    for _ in range(N_STEPS):
        model.step()

    kb1_stub = {"run1_extras": {"agent_df": model.datacollector.get_agent_vars_dataframe().reset_index()}}
    panel_new = build_stata_panel_df(kb1_stub)
    stata_path = os.path.join(OUT_DIR, "panel_agent_80k_stata.csv")
    panel_disk = pd.read_csv(stata_path)

    pd.testing.assert_frame_equal(panel_new, panel_disk, check_exact=False, atol=1e-12, rtol=1e-12)
    print(
        f"[Verify-Only OK] In-memory Run 1 (80,000 rows) matches '{stata_path}' identically "
        f"(no files modified).",
        flush=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Chapter 6 Web2 ABM pipeline (BCTC + Olist + Mesa 3.x).")
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Run BCTC+Olist calibration verification and Run 1 consistency check without overwriting outputs.",
    )
    args = parser.parse_args()

    os.makedirs(OUT_DIR, exist_ok=True)
    calib, sellers_df, bootstrap_df = load_calibration_and_data(DATA_PATH)
    load_and_verify_bctc_calibration(BCTC_PATH, calib, sellers_df)

    if args.verify_only:
        verify_pipeline_without_overwrite(calib, sellers_df, bootstrap_df)
        return

    scenarios = build_scenarios(calib)

    results: dict[str, dict[str, Any]] = {}
    for cfg in scenarios:
        print(f"Running {cfg['id']} ({N_RUNS} runs x {N_STEPS} steps)...", flush=True)
        results[cfg["id"]] = run_scenario(cfg, sellers_df, bootstrap_df)

    kb1 = results["KB1_Baseline"]

    # Export formatted Excel tables (table6_1.xlsx, table6_2.xlsx, table6_4.xlsx)
    t61 = compute_table6_1(kb1)
    t62 = compute_table6_2(kb1, sellers_df)
    t64 = compute_table6_4(results)
    export_excel_tables(t61, t62, t64, OUT_DIR)

    # Export 80,000-row Stata panel
    panel = export_stata_panel(kb1, os.path.join(OUT_DIR, "panel_agent_80k_stata.csv"))

    # Generate 4 figures
    plot_fig6_1(kb1, os.path.join(OUT_DIR, "fig6_1_convergence.png"))
    plot_fig6_2(kb1, os.path.join(OUT_DIR, "fig6_2_spatial_heatmaps.png"))
    plot_fig6_3(kb1, os.path.join(OUT_DIR, "fig6_3_tier_bankruptcy_capital.png"))
    plot_fig6_4(t64, os.path.join(OUT_DIR, "fig6_4_sensitivity_6scenarios.png"))

    # Print verification summary
    print("\n=== STATA PANEL VERIFICATION ===")
    print(f"Shape: {panel.shape} | Nulls total: {int(panel.isna().sum().sum())}")
    print(
        f"strategy_hawk sum: {int(panel['strategy_hawk'].sum())} | "
        f"lag_strategy_h sum: {int(panel['lag_strategy_h'].sum())} | "
        f"bankrupt sum: {int(panel['bankrupt'].sum())}"
    )

    print("\n=== TABLE 6.1 SUMMARY ===")
    print(t61[["Chi_Tieu", "Gia_Tri", "p_value", "Ghi_Chu"]].to_string(index=False))

    print("\n=== TABLE 6.2 SUMMARY ===")
    print(t62.to_string(index=False))

    print("\n=== TABLE 6.4 SUMMARY ===")
    print(t64.to_string(index=False))


if __name__ == "__main__":
    main()
