"""Econometric verification & table export for Chapter 6 ABM."""

from __future__ import annotations

import warnings
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import openpyxl
import pandas as pd
import statsmodels.api as sm
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from scipy import stats
from scipy.optimize import minimize
from scipy.special import expit
from statsmodels.tsa.stattools import adfuller, kpss

OUTPUT_DIR = Path("outputs")
MACRO_CSV = OUTPUT_DIR / "mesa_macro_timeseries.csv"
MICRO_CSV = OUTPUT_DIR / "mesa_micro_panel.csv"
SCEN_CSV = OUTPUT_DIR / "mesa_scenarios_timeseries.csv"
TABLES_XLSX = OUTPUT_DIR / "chapter6_tables.xlsx"
STATA_DO = OUTPUT_DIR / "chapter6_stata.do"

SCENARIO_ORDER = [
    "Baseline_p25",
    "Cutoff_p30",
    "Thin_Capital_0.3x",
    "Thick_Capital_2.0x",
    "Slow_Learning_lam0.10",
    "Fast_Learning_lam1.00",
]
TIER_ORDER = ["Small_Bottom25", "Mid_50", "Large_Top25"]


def compute_table_6_1(macro_df: pd.DataFrame) -> pd.DataFrame:
    """Mục 6.1: Stationary tests (ADF, KPSS), one-sample t-test vs 0.38, and welfare loss."""
    steady = macro_df.loc[macro_df["Step"] >= 101].copy()
    mean_ts = steady.groupby("Step")["Hawk_Share"].mean().sort_index()

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        adf_stat, adf_p, adf_lags, adf_nobs, adf_crit, _ = adfuller(
            mean_ts, regression="c", autolag="AIC"
        )
        adf_d1_stat, adf_d1_p, adf_d1_lags, _, _, _ = adfuller(
            mean_ts.diff().dropna(), regression="c", autolag="AIC"
        )
        kpss_stat, kpss_p, kpss_lags, kpss_crit = kpss(
            mean_ts, regression="c", nlags="auto"
        )
        kpss_d1_stat, kpss_d1_p, kpss_d1_lags, _ = kpss(
            mean_ts.diff().dropna(), regression="c", nlags="auto"
        )

    run_means = (
        steady.groupby("Run", as_index=False)[["Hawk_Share", "Mean_Profit"]]
        .mean()
        .sort_values("Run")
    )
    p_vals_runs = run_means["Hawk_Share"].to_numpy(dtype=float)
    prof_vals_runs = run_means["Mean_Profit"].to_numpy(dtype=float)

    p_mean = float(np.mean(p_vals_runs))
    p_sd = float(np.std(p_vals_runs, ddof=1))
    t_stat, t_p = stats.ttest_1samp(p_vals_runs, 0.3800)
    ci_low, ci_high = stats.t.interval(
        0.95, df=len(p_vals_runs) - 1, loc=p_mean, scale=stats.sem(p_vals_runs)
    )

    prof_mean = float(np.mean(prof_vals_runs))
    prof_sd = float(np.std(prof_vals_runs, ddof=1))
    pareto_profit = 0.5000
    ess_profit = 0.3100
    loss_pareto = pareto_profit - prof_mean
    loss_ess = ess_profit - prof_mean

    rows = [
        ("Steady_State_Window", "t = 101..200 (30 runs)", "Giai đoạn đo lường trạng thái dừng"),
        ("p_Mesa_Steady_Mean", round(p_mean, 4), "Tỷ lệ Diều hâu trung bình qua 30 lần lặp"),
        ("p_Mesa_Steady_SD", round(p_sd, 4), "Độ lệch chuẩn giữa 30 lần lặp"),
        ("p_Mesa_95pct_CI_Low", round(float(ci_low), 4), "Cận dưới khoảng tin cậy 95% của p_Mesa"),
        ("p_Mesa_95pct_CI_High", round(float(ci_high), 4), "Cận trên khoảng tin cậy 95% của p_Mesa"),
        ("p_Star_WellMixed_ESS", 0.3800, "Mốc cân bằng lý thuyết không gian đồng nhất (Olist p25)"),
        ("OneSample_t_Stat_vs_0.38", round(float(t_stat), 4), "Kiểm định t một mẫu (30 run means vs 0.3800)"),
        ("OneSample_p_Value_vs_0.38", float(t_p), "p-value kiểm định t một mẫu"),
        ("ADF_Stat_Level", round(float(adf_stat), 4), f"ADF trên chuỗi trung bình Hawk_Share (lags={adf_lags}, n={adf_nobs})"),
        ("ADF_p_Value_Level", round(float(adf_p), 4), "p-value ADF ở bậc gốc (crit 5% = -2.8932)"),
        ("ADF_Stat_FirstDiff", round(float(adf_d1_stat), 4), f"ADF trên sai phân bậc 1 (lags={adf_d1_lags})"),
        ("ADF_p_Value_FirstDiff", float(adf_d1_p), "p-value ADF sai phân bậc 1"),
        ("KPSS_Stat_Level", round(float(kpss_stat), 4), f"KPSS trên chuỗi trung bình Hawk_Share (lags={kpss_lags})"),
        ("KPSS_p_Value_Level", round(float(kpss_p), 4), "p-value KPSS ở bậc gốc (crit 5% = 0.4630)"),
        ("KPSS_Stat_FirstDiff", round(float(kpss_d1_stat), 4), f"KPSS trên sai phân bậc 1 (lags={kpss_d1_lags})"),
        ("KPSS_p_Value_FirstDiff", round(float(kpss_d1_p), 4), "p-value KPSS sai phân bậc 1 (>= 0.10: dừng)"),
        ("Mean_Profit_Steady", round(prof_mean, 4), "Lợi nhuận bình quân toàn ngành ở trạng thái dừng"),
        ("Mean_Profit_Steady_SD", round(prof_sd, 4), "Độ lệch chuẩn lợi nhuận bình quân qua 30 runs"),
        ("Pareto_Coop_Profit", pareto_profit, "Lợi nhuận điểm hợp tác Pareto u(D,D) = V/2"),
        ("Welfare_Loss_vs_Pareto", round(loss_pareto, 4), "Tổn thất phúc lợi tuyệt đối so với Pareto"),
        ("Welfare_Loss_vs_Pareto_Pct", round(loss_pareto / pareto_profit * 100.0, 2), "Tỷ lệ tổn thất phúc lợi so với Pareto (%)"),
        ("WellMixed_ESS_Profit", ess_profit, "Lợi nhuận cân bằng ESS đồng nhất E[u | p*=0.38]"),
        ("Welfare_Loss_vs_ESS", round(loss_ess, 4), "Tổn thất phúc lợi tuyệt đối do tương tác không gian"),
        ("Welfare_Loss_vs_ESS_Pct", round(loss_ess / ess_profit * 100.0, 2), "Tỷ lệ tổn thất phúc lợi so với ESS đồng nhất (%)"),
    ]
    return pd.DataFrame(rows, columns=["Metric", "Value", "Description"])


def compute_table_6_2(
    macro_df: pd.DataFrame, micro_df: pd.DataFrame
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Mục 6.2: Tier breakdown (bankruptcies, profit, final capital) + ANOVA & Kruskal-Wallis."""
    end_macro = macro_df.loc[macro_df["Step"] == 200].copy()

    init_step = micro_df.loc[micro_df["Step"] == 1].set_index("Agent_ID")
    step200 = micro_df.loc[micro_df["Step"] == 200].set_index("Agent_ID")
    micro_steady = micro_df.loc[micro_df["Step"] >= 101]

    agent_summary = pd.DataFrame(
        {
            "Init_Tier": init_step["Seller_Tier"],
            "End_Tier": step200["Seller_Tier"],
            "Init_Capital": init_step["Lag_Capital"],
            "End_Capital": np.where(
                step200["Bankrupt"] == 0,
                step200["Lag_Capital"] + step200["Profit"],
                0.0,
            ),
            "Mean_Profit_All200": micro_df.groupby("Agent_ID")["Profit"].mean(),
            "Mean_Profit_Steady": micro_steady.groupby("Agent_ID")["Profit"].mean(),
            "Run1_Bankruptcies": micro_df.groupby("Agent_ID")["Bankrupt"].sum(),
        }
    )

    macro_tier_col = {
        "Small_Bottom25": "Bankrupt_Small_Bottom25",
        "Mid_50": "Bankrupt_Mid_50",
        "Large_Top25": "Bankrupt_Large_Top25",
    }

    tier_rows: List[Dict[str, Any]] = []
    for tier in TIER_ORDER:
        col = macro_tier_col[tier]
        vals_30 = end_macro[col].to_numpy(dtype=float)
        sub_agents = agent_summary.loc[agent_summary["Init_Tier"] == tier]
        n_init = len(sub_agents)
        tier_rows.append(
            {
                "Seller_Tier": tier,
                "Initial_Cohort_N": n_init,
                "Total_Bankruptcies_30Runs": int(np.sum(vals_30)),
                "Mean_Bankruptcies_Per_Run": round(float(np.mean(vals_30)), 2),
                "SD_Bankruptcies_Per_Run": round(float(np.std(vals_30, ddof=1)), 2),
                "Bankruptcy_Rate_Pct_Cohort": round(float(np.mean(vals_30)) / n_init * 100.0, 2),
                "Run1_Bankruptcies": int(sub_agents["Run1_Bankruptcies"].sum()),
                "Run1_Init_Capital_Mean": round(float(sub_agents["Init_Capital"].mean()), 4),
                "Run1_End_Capital_Mean": round(float(sub_agents["End_Capital"].mean()), 4),
                "Run1_End_Capital_SD": round(float(sub_agents["End_Capital"].std(ddof=1)), 4),
                "Run1_Mean_Profit_All200": round(float(sub_agents["Mean_Profit_All200"].mean()), 4),
                "Run1_Mean_Profit_Steady": round(float(sub_agents["Mean_Profit_Steady"].mean()), 4),
            }
        )

    total_vals_30 = end_macro["Cumulative_Bankruptcies"].to_numpy(dtype=float)
    tier_rows.append(
        {
            "Seller_Tier": "Total_All_400",
            "Initial_Cohort_N": int(len(agent_summary)),
            "Total_Bankruptcies_30Runs": int(np.sum(total_vals_30)),
            "Mean_Bankruptcies_Per_Run": round(float(np.mean(total_vals_30)), 2),
            "SD_Bankruptcies_Per_Run": round(float(np.std(total_vals_30, ddof=1)), 2),
            "Bankruptcy_Rate_Pct_Cohort": round(float(np.mean(total_vals_30)) / 400.0 * 100.0, 2),
            "Run1_Bankruptcies": int(agent_summary["Run1_Bankruptcies"].sum()),
            "Run1_Init_Capital_Mean": round(float(agent_summary["Init_Capital"].mean()), 4),
            "Run1_End_Capital_Mean": round(float(agent_summary["End_Capital"].mean()), 4),
            "Run1_End_Capital_SD": round(float(agent_summary["End_Capital"].std(ddof=1)), 4),
            "Run1_Mean_Profit_All200": round(float(agent_summary["Mean_Profit_All200"].mean()), 4),
            "Run1_Mean_Profit_Steady": round(float(agent_summary["Mean_Profit_Steady"].mean()), 4),
        }
    )

    tier_df = pd.DataFrame(tier_rows)

    # ANOVA & Kruskal-Wallis across the 3 tiers
    test_rows: List[Dict[str, Any]] = []
    for label, groups in [
        (
            "Bankruptcies_Per_Run (30 runs x 3 tiers)",
            [end_macro[macro_tier_col[t]].to_numpy(dtype=float) for t in TIER_ORDER],
        ),
        (
            "Run1_End_Capital (N=400 agents)",
            [agent_summary.loc[agent_summary["Init_Tier"] == t, "End_Capital"].to_numpy() for t in TIER_ORDER],
        ),
        (
            "Run1_Mean_Profit_All200 (N=400 agents)",
            [agent_summary.loc[agent_summary["Init_Tier"] == t, "Mean_Profit_All200"].to_numpy() for t in TIER_ORDER],
        ),
        (
            "Run1_Mean_Profit_Steady (N=400 agents)",
            [agent_summary.loc[agent_summary["Init_Tier"] == t, "Mean_Profit_Steady"].to_numpy() for t in TIER_ORDER],
        ),
    ]:
        f_stat, f_p = stats.f_oneway(*groups)
        kw_stat, kw_p = stats.kruskal(*groups)
        test_rows.append(
            {
                "Test_Target": label,
                "ANOVA_F_Stat": round(float(f_stat), 4),
                "ANOVA_p_Value": float(f_p),
                "Kruskal_H_Stat": round(float(kw_stat), 4),
                "Kruskal_p_Value": float(kw_p),
            }
        )

    return tier_df, pd.DataFrame(test_rows)


def _fit_ridge_clustered_logit(
    X: np.ndarray,
    y: np.ndarray,
    groups: np.ndarray,
    var_names: List[str],
    penalty: float = 0.05,
) -> Tuple[pd.DataFrame, Dict[str, float]]:
    """Fit L2-penalized Logit for separated binary outcomes with Agent-clustered SEs & delta-method AMEs."""
    n_obs, n_vars = X.shape

    def obj(beta: np.ndarray) -> Tuple[float, np.ndarray]:
        eta = np.clip(X @ beta, -30.0, 30.0)
        p = expit(eta)
        nll = -np.sum(
            y * np.log(np.clip(p, 1e-15, 1.0))
            + (1.0 - y) * np.log(np.clip(1.0 - p, 1e-15, 1.0))
        )
        reg = 0.5 * penalty * np.sum(beta[1:] ** 2)
        grad = X.T @ (p - y)
        grad[1:] += penalty * beta[1:]
        return float(nll + reg), grad

    res = minimize(obj, np.zeros(n_vars), jac=True, method="BFGS", options={"gtol": 1e-8})
    beta = res.x
    eta = np.clip(X @ beta, -30.0, 30.0)
    p = expit(eta)
    w = np.maximum(p * (1.0 - p), 1e-12)

    hess = X.T @ (w[:, None] * X)
    hess[1:, 1:] += penalty * np.eye(n_vars - 1)
    bread = np.linalg.inv(hess)

    u_i = X * (y - p)[:, None]
    cluster_sums = pd.DataFrame(u_i).groupby(groups).sum().to_numpy()
    n_clusters = cluster_sums.shape[0]
    dfc = (n_clusters / (n_clusters - 1.0)) * ((n_obs - 1.0) / (n_obs - n_vars))
    vcov = dfc * (bread @ (cluster_sums.T @ cluster_sums) @ bread)
    se = np.sqrt(np.diag(vcov))
    z_vals = beta / se
    p_vals = 2.0 * (1.0 - stats.norm.cdf(np.abs(z_vals)))

    def compute_ames(b: np.ndarray) -> np.ndarray:
        eta_b = np.clip(X @ b, -30.0, 30.0)
        p_b = expit(eta_b)
        w_b = p_b * (1.0 - p_b)

        # 0: const (None), 1: log_Lag_Capital, 2: Lag_Strategy_H (discrete 0->1),
        # 3: Neighbor_Hawk_Share (incl interaction), 4: Lag_Strat_x_Nbr_Hawk
        ame_logk = float(np.mean(w_b * b[1]))

        X1 = X.copy()
        X1[:, 2] = 1.0
        X1[:, 4] = X[:, 3]
        X0 = X.copy()
        X0[:, 2] = 0.0
        X0[:, 4] = 0.0
        ame_strat = float(
            np.mean(
                expit(np.clip(X1 @ b, -30.0, 30.0))
                - expit(np.clip(X0 @ b, -30.0, 30.0))
            )
        )
        ame_nbr = float(np.mean(w_b * (b[3] + b[4] * X[:, 2])))
        ame_inter = float(np.mean(w_b * b[4]))
        return np.array([np.nan, ame_logk, ame_strat, ame_nbr, ame_inter], dtype=float)

    ames = compute_ames(beta)
    eps = 1e-6
    ame_se = np.full(n_vars, np.nan, dtype=float)
    ame_p = np.full(n_vars, np.nan, dtype=float)

    jac = np.zeros((n_vars, n_vars), dtype=float)
    for j in range(n_vars):
        db = np.zeros(n_vars, dtype=float)
        db[j] = eps
        jac[:, j] = (compute_ames(beta + db) - compute_ames(beta - db)) / (2.0 * eps)

    for k in range(1, n_vars):
        var_k = float(jac[k, :] @ vcov @ jac[k, :])
        se_k = np.sqrt(max(var_k, 1e-30))
        ame_se[k] = se_k
        ame_p[k] = float(2.0 * (1.0 - stats.norm.cdf(abs(ames[k] / se_k))))

    ll_full = float(
        np.sum(
            y * np.log(np.clip(p, 1e-15, 1.0))
            + (1.0 - y) * np.log(np.clip(1.0 - p, 1e-15, 1.0))
        )
    )
    p_bar = float(np.mean(y))
    ll_null = float(np.sum(y * np.log(p_bar) + (1.0 - y) * np.log(1.0 - p_bar)))
    pseudo_r2 = 1.0 - ll_full / ll_null

    out_rows = []
    for i, name in enumerate(var_names):
        out_rows.append(
            {
                "Equation": "Eq2_Bankrupt (Ridge-Logit, pen=0.05)",
                "Variable": name,
                "Coef": round(float(beta[i]), 4),
                "Clustered_SE": round(float(se[i]), 4),
                "z_stat": round(float(z_vals[i]), 4),
                "p_value": float(p_vals[i]),
                "AME_dydx": None if np.isnan(ames[i]) else float(ames[i]),
                "AME_SE": None if np.isnan(ame_se[i]) else float(ame_se[i]),
                "AME_p_value": None if np.isnan(ame_p[i]) else float(ame_p[i]),
            }
        )

    fit_info = {
        "N_obs": float(n_obs),
        "N_clusters": float(n_clusters),
        "Events_Positive": float(np.sum(y)),
        "Log_Likelihood": ll_full,
        "Pseudo_R2": pseudo_r2,
    }
    return pd.DataFrame(out_rows), fit_info


def compute_table_6_3(micro_df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Mục 6.3: Panel Logit regressions with Agent_ID clustered standard errors."""
    df = micro_df.copy()
    df["log_Lag_Capital"] = np.log(np.maximum(df["Lag_Capital"], 1e-6))
    df["Tier_Mid"] = (df["Seller_Tier"] == "Mid_50").astype(int)
    df["Tier_Large"] = (df["Seller_Tier"] == "Large_Top25").astype(int)
    df["Lag_Strat_x_Nbr_Hawk"] = df["Lag_Strategy_H"] * df["Neighbor_Hawk_Share"]

    # Equation 1: Strategy_H
    x1_cols = [
        "Lag_Strategy_H",
        "Neighbor_Hawk_Share",
        "log_Lag_Capital",
        "Tier_Mid",
        "Tier_Large",
    ]
    X1 = sm.add_constant(df[x1_cols])
    res1 = sm.Logit(df["Strategy_H"], X1).fit(
        cov_type="cluster", cov_kwds={"groups": df["Agent_ID"]}, disp=False
    )
    mfx1 = res1.get_margeff(at="overall", dummy=True).summary_frame()

    eq1_rows: List[Dict[str, Any]] = []
    for var in ["const"] + x1_cols:
        if var == "const":
            ame_val, ame_se, ame_p = None, None, None
        else:
            ame_val = float(mfx1.loc[var, "dy/dx"])
            ame_se = float(mfx1.loc[var, "Std. Err."])
            ame_p = float(mfx1.loc[var, "Pr(>|z|)"])
        eq1_rows.append(
            {
                "Equation": "Eq1_Strategy_H (Clustered Logit)",
                "Variable": var,
                "Coef": round(float(res1.params[var]), 4),
                "Clustered_SE": round(float(res1.bse[var]), 4),
                "z_stat": round(float(res1.tvalues[var]), 4),
                "p_value": float(res1.pvalues[var]),
                "AME_dydx": ame_val,
                "AME_SE": ame_se,
                "AME_p_value": ame_p,
            }
        )
    eq1_df = pd.DataFrame(eq1_rows)

    # Equation 2: Bankrupt (quasi-complete separation since Dove profit >= 0 always)
    x2_cols = [
        "log_Lag_Capital",
        "Lag_Strategy_H",
        "Neighbor_Hawk_Share",
        "Lag_Strat_x_Nbr_Hawk",
    ]
    X2 = sm.add_constant(df[x2_cols]).to_numpy(dtype=float)
    y2 = df["Bankrupt"].to_numpy(dtype=float)
    groups = df["Agent_ID"].to_numpy()
    eq2_df, eq2_fit = _fit_ridge_clustered_logit(
        X2, y2, groups, ["const"] + x2_cols, penalty=0.05
    )

    coef_table = pd.concat([eq1_df, eq2_df], ignore_index=True)

    fit_table = pd.DataFrame(
        [
            {
                "Equation": "Eq1_Strategy_H (Clustered Logit)",
                "N_obs": int(res1.nobs),
                "N_clusters": int(df["Agent_ID"].nunique()),
                "Events_Positive": int(df["Strategy_H"].sum()),
                "Log_Likelihood": round(float(res1.llf), 4),
                "Pseudo_R2": round(float(res1.prsquared), 4),
                "Note": "Standard MLE Logit with Agent_ID clustered SE; Ref tier = Small_Bottom25",
            },
            {
                "Equation": "Eq2_Bankrupt (Ridge-Logit, pen=0.05)",
                "N_obs": int(eq2_fit["N_obs"]),
                "N_clusters": int(eq2_fit["N_clusters"]),
                "Events_Positive": int(eq2_fit["Events_Positive"]),
                "Log_Likelihood": round(float(eq2_fit["Log_Likelihood"]), 4),
                "Pseudo_R2": round(float(eq2_fit["Pseudo_R2"]), 4),
                "Note": "Quasi-complete separation (0/41226 Dove vs 15/38774 Hawk); Ridge L2=0.05 + clustered SE",
            },
        ]
    )
    return coef_table, fit_table


def compute_table_6_4(scen_df: pd.DataFrame) -> pd.DataFrame:
    """Mục 6.4: Sensitivity analysis across all 6 scenarios."""
    steady = scen_df.loc[scen_df["Step"] >= 101]
    run_means = steady.groupby(["Scenario", "Run"], as_index=False)[
        ["Hawk_Share", "Mean_Profit"]
    ].mean()
    end_rows = scen_df.loc[scen_df["Step"] == 200]

    rows: List[Dict[str, Any]] = []
    for scen_name in SCENARIO_ORDER:
        rm = run_means.loc[run_means["Scenario"] == scen_name]
        er = end_rows.loc[end_rows["Scenario"] == scen_name]
        p_mean = float(rm["Hawk_Share"].mean())
        p_sd = float(rm["Hawk_Share"].std(ddof=1))
        rows.append(
            {
                "Scenario": scen_name,
                "p_Steady_Mean": round(p_mean, 4),
                "p_Steady_SD": round(p_sd, 4),
                "p_Steady_Formatted": f"{p_mean:.4f} ± {p_sd:.4f}",
                "Mean_Profit_Steady": round(float(rm["Mean_Profit"].mean()), 4),
                "Mean_Profit_SD": round(float(rm["Mean_Profit"].std(ddof=1)), 4),
                "Cum_Bankruptcies_Mean": round(float(er["Cumulative_Bankruptcies"].mean()), 2),
                "Cum_Bankruptcies_SD": round(float(er["Cumulative_Bankruptcies"].std(ddof=1)), 2),
                "Bankrupt_Small_Bottom25": round(float(er["Bankrupt_Small_Bottom25"].mean()), 2),
                "Bankrupt_Mid_50": round(float(er["Bankrupt_Mid_50"].mean()), 2),
                "Bankrupt_Large_Top25": round(float(er["Bankrupt_Large_Top25"].mean()), 2),
            }
        )
    return pd.DataFrame(rows)


def export_formatted_excel(
    t61: pd.DataFrame,
    t62_tiers: pd.DataFrame,
    t62_tests: pd.DataFrame,
    t63_coefs: pd.DataFrame,
    t63_fit: pd.DataFrame,
    t64: pd.DataFrame,
    out_path: Path,
) -> None:
    """Export all 4 Chapter 6 tables to a clean, publication-formatted Excel workbook."""
    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        t61.to_excel(writer, sheet_name="Table_6_1_Equilibrium", index=False, startrow=2)
        t62_tiers.to_excel(writer, sheet_name="Table_6_2_Capital_Tiers", index=False, startrow=2)
        t62_tests.to_excel(
            writer,
            sheet_name="Table_6_2_Capital_Tiers",
            index=False,
            startrow=len(t62_tiers) + 5,
        )
        t63_coefs.to_excel(writer, sheet_name="Table_6_3_Panel_Logit", index=False, startrow=2)
        t63_fit.to_excel(
            writer,
            sheet_name="Table_6_3_Panel_Logit",
            index=False,
            startrow=len(t63_coefs) + 5,
        )
        t64.to_excel(writer, sheet_name="Table_6_4_Sensitivity", index=False, startrow=2)

    wb = openpyxl.load_workbook(out_path)
    navy_fill = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
    sub_fill = PatternFill(start_color="EAF0F6", end_color="EAF0F6", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    title_font = Font(name="Calibri", size=13, bold=True, color="1E3A5F")
    body_font = Font(name="Calibri", size=10, color="111827")
    bold_font = Font(name="Calibri", size=10, bold=True, color="111827")
    thin_side = Side(style="thin", color="D1D5DB")
    border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    titles = {
        "Table_6_1_Equilibrium": "Bảng 6.1: Kiểm định tính dừng, cân bằng không gian và tổn thất phúc lợi (Baseline p25, t = 101..200)",
        "Table_6_2_Capital_Tiers": "Bảng 6.2: Phân tích phân tầng quy mô vốn, tỷ lệ phá sản và kiểm định ANOVA / Kruskal-Wallis",
        "Table_6_3_Panel_Logit": "Bảng 6.3: Hồi quy Panel Logit (N = 80.000, sai số chuẩn cụm theo Agent_ID)",
        "Table_6_4_Sensitivity": "Bảng 6.4: Tổng hợp phân tích độ nhạy đa kịch bản (30 runs × 200 chu kỳ)",
    }

    header_rows_map = {
        "Table_6_1_Equilibrium": [3],
        "Table_6_2_Capital_Tiers": [3, len(t62_tiers) + 6],
        "Table_6_3_Panel_Logit": [3, len(t63_coefs) + 6],
        "Table_6_4_Sensitivity": [3],
    }

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        ws["A1"] = titles[sheet_name]
        ws["A1"].font = title_font
        hdr_rows = set(header_rows_map[sheet_name])

        for row in ws.iter_rows(min_row=3, max_row=ws.max_row):
            r_idx = row[0].row
            is_hdr = r_idx in hdr_rows
            if all(cell.value is None for cell in row):
                continue
            for cell in row:
                if cell.value is None:
                    continue
                cell.border = border
                if is_hdr:
                    cell.fill = navy_fill
                    cell.font = header_font
                    cell.alignment = Alignment(horizontal="center", vertical="center")
                else:
                    cell.font = body_font
                    if r_idx % 2 == 0:
                        cell.fill = sub_fill
                    if isinstance(cell.value, float):
                        if abs(cell.value) > 0 and abs(cell.value) < 0.001:
                            cell.number_format = "0.00E+00"
                        else:
                            cell.number_format = "0.0000"
                        cell.alignment = Alignment(horizontal="right", vertical="center")
                    elif isinstance(cell.value, int):
                        cell.number_format = "#,##0"
                        cell.alignment = Alignment(horizontal="right", vertical="center")
                    else:
                        cell.alignment = Alignment(horizontal="left", vertical="center")

        if sheet_name == "Table_6_2_Capital_Tiers":
            ws["A" + str(len(t62_tiers) + 5)] = "Kiểm định phi tham số & tham số theo 3 tầng quy mô:"
            ws["A" + str(len(t62_tiers) + 5)].font = bold_font
        if sheet_name == "Table_6_3_Panel_Logit":
            ws["A" + str(len(t63_coefs) + 5)] = "Tóm tắt độ phù hợp mô hình (Model Fit):"
            ws["A" + str(len(t63_coefs) + 5)].font = bold_font

        for col_idx in range(1, ws.max_column + 1):
            col_letter = get_column_letter(col_idx)
            max_len = 0
            for r_idx in range(3, ws.max_row + 1):
                val = ws.cell(row=r_idx, column=col_idx).value
                if val is not None:
                    max_len = max(max_len, len(str(val)))
            ws.column_dimensions[col_letter].width = min(max(max_len + 4, 14), 52)

    wb.save(out_path)


def write_stata_do_file(out_path: Path) -> None:
    """Generate Stata 17 .do script for cross-verification of Panel Logit models."""
    do_script = """*======================================================================
* Chương 6 - Đối chiếu hồi quy Panel Logit trên Stata 17
* Dữ liệu đầu vào: outputs/mesa_micro_panel.csv (N = 80,000; 400 tác tử x 200 chu kỳ)
*======================================================================
clear all
set more off

import delimited "mesa_micro_panel.csv", clear

* Khai báo dữ liệu bảng (Panel Data)
xtset agent_id step

* Tạo biến độc lập theo đặc tả Mục 6.3
gen double log_lag_capital = ln(max(lag_capital, 1e-6))
gen byte tier_mid = (seller_tier == "Mid_50")
gen byte tier_large = (seller_tier == "Large_Top25")
gen double lag_strat_x_nbr_hawk = lag_strategy_h * neighbor_hawk_share

label variable log_lag_capital "ln(Lag Capital)"
label variable tier_mid "Mid_50 (Ref: Small_Bottom25)"
label variable tier_large "Large_Top25 (Ref: Small_Bottom25)"
label variable lag_strat_x_nbr_hawk "Lag_Strategy_H x Neighbor_Hawk_Share"

*----------------------------------------------------------------------
* PHƯƠNG TRÌNH 1: Xác suất lựa chọn chiến lược Diều hâu (Strategy_H)
*----------------------------------------------------------------------
* 1a. Pooled Panel Logit với sai số chuẩn cụm theo agent_id (khớp statsmodels)
logit strategy_h lag_strategy_h neighbor_hawk_share log_lag_capital tier_mid tier_large, vce(cluster agent_id)
margins, dydx(*)

* 1b. Đối chiếu Panel Logit Random Effects (xtlogit, re)
xtlogit strategy_h lag_strategy_h neighbor_hawk_share log_lag_capital tier_mid tier_large, re vce(robust)

*----------------------------------------------------------------------
* PHƯƠNG TRÌNH 2: Xác suất phá sản (Bankrupt)
* Lưu ý kinh tế lượng: Trong trò chơi Hawk-Dove (u(D,H)=0, u(D,D)=0.5),
* tác tử Bồ câu (lag_strategy_h == 0) không bao giờ có lợi nhuận âm nên có
* 0 ca phá sản trên 41,226 quan sát (hiện tượng tách hoàn toàn / quasi-complete separation).
*----------------------------------------------------------------------
tab lag_strategy_h bankrupt

* 2a. Nếu đã cài gói firthlogit (ssc install firthlogit), chạy Firth Penalized Logit:
capture which firthlogit
if _rc == 0 {
    firthlogit bankrupt log_lag_capital lag_strategy_h neighbor_hawk_share lag_strat_x_nbr_hawk
}
else {
    display "Cài đặt firthlogit qua 'ssc install firthlogit' hoặc chạy trên tập con Hawk bên dưới:"
}

* 2b. Kiểm tra trên tập con Hawk (lag_strategy_h == 1) để đánh giá hướng tác động nội bộ nhóm Diều hâu:
logit bankrupt log_lag_capital neighbor_hawk_share if lag_strategy_h == 1, vce(cluster agent_id) asis

* Kết thúc script đối chiếu
"""
    out_path.write_text(do_script, encoding="utf-8")


def main() -> None:
    macro_df = pd.read_csv(MACRO_CSV)
    micro_df = pd.read_csv(MICRO_CSV)
    scen_df = pd.read_csv(SCEN_CSV)

    t61 = compute_table_6_1(macro_df)
    t62_tiers, t62_tests = compute_table_6_2(macro_df, micro_df)
    t63_coefs, t63_fit = compute_table_6_3(micro_df)
    t64 = compute_table_6_4(scen_df)

    export_formatted_excel(t61, t62_tiers, t62_tests, t63_coefs, t63_fit, t64, TABLES_XLSX)
    write_stata_do_file(STATA_DO)

    print("=== HOÀN TẤT KIỂM ĐỊNH KINH TẾ LƯỢNG CHƯƠNG 6 ===")
    print(f"Đã xuất bảng Excel: {TABLES_XLSX}")
    print(f"Đã xuất script Stata: {STATA_DO}\n")
    print("--- Bảng 6.1 (Cân bằng & Phúc lợi) ---")
    print(t61[["Metric", "Value"]].to_string(index=False))
    print("\n--- Bảng 6.2 (Phân tầng quy mô vốn) ---")
    print(t62_tiers.to_string(index=False))
    print(t62_tests.to_string(index=False))
    print("\n--- Bảng 6.3 (Panel Logit) ---")
    print(t63_coefs.to_string(index=False))
    print(t63_fit.to_string(index=False))
    print("\n--- Bảng 6.4 (Độ nhạy 6 kịch bản) ---")
    print(t64.to_string(index=False))


if __name__ == "__main__":
    main()
