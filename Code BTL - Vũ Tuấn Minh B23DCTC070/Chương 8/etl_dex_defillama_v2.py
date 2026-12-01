import json
import requests
import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import adfuller, kpss


# ==============================================================================
# CẤU HÌNH THAM SỐ (CÁCH 2: USD THẬT + TÍNH ĐỘC LẬP V & C)
# ==============================================================================
TOP_N_DEX = 100
MIN_TVL_USD = 100_000
MIN_DAILY_FEES_USD = 100
BENCHMARK_AMM_FEE = 0.0030      # Bậc phí chuẩn AMM (0.30% - Uniswap v2)
HAWK_FEE_RATE_CUTOFF = 0.0010   # Phá giá phí: <= 0.10%
MUSDC_DECIMALS = 6              # 1 mUSDC = 10^6 units trên Smart Contract


def fetch_json(url: str, timeout: int = 30) -> dict | list:
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()
    return resp.json()


def run_stationarity_check_180d(dex_vol_raw: dict, fees_raw: dict) -> dict:
    """
    Kiểm định tính dừng (ADF & KPSS) trên chuỗi tỷ lệ phí thực tế toàn thị trường DEX
    trong 180 ngày gần nhất để xác nhận thị trường có đang ở trạng thái ổn định không.
    """
    vol_chart = dex_vol_raw.get("totalDataChart", [])
    fee_chart = fees_raw.get("totalDataChart", [])
    if not vol_chart or not fee_chart:
        return {"status": "no_chart_data"}

    df_v = pd.DataFrame(vol_chart, columns=["ts", "total_vol_usd"])
    df_f = pd.DataFrame(fee_chart, columns=["ts", "total_fees_usd"])
    df_ts = df_v.merge(df_f, on="ts", how="inner").tail(180).copy()
    df_ts["market_fee_rate_bps"] = (df_ts["total_fees_usd"] / df_ts["total_vol_usd"].replace(0, np.nan)) * 10_000
    series = df_ts["market_fee_rate_bps"].dropna()

    if len(series) < 30:
        return {"status": "insufficient_obs", "n_days": len(series)}

    adf_stat, adf_p, *_ = adfuller(series, autolag="AIC")
    try:
        kpss_stat, kpss_p, *_ = kpss(series, regression="c", nlags="auto")
    except Exception:
        kpss_stat, kpss_p = np.nan, np.nan

    return {
        "n_days": int(len(series)),
        "mean_fee_rate_bps": round(float(series.mean()), 2),
        "sd_fee_rate_bps": round(float(series.std()), 2),
        "adf_stat": round(float(adf_stat), 4),
        "adf_pvalue": round(float(adf_p), 4),
        "kpss_stat": round(float(kpss_stat), 4) if pd.notna(kpss_stat) else None,
        "kpss_pvalue": round(float(kpss_p), 4) if pd.notna(kpss_p) else None,
        "is_stationary_5pct": bool(adf_p < 0.05),
    }


def run_dex_etl_independent_vc(
    excel_out: str = "Data_DEX_Independent_VC.xlsx",
    json_out: str = "dex_dapp_params_usd_v2.json",
):
    print("1. Đang tải dữ liệu thật từ DefiLlama API (kèm chuỗi lịch sử 180 ngày)...")
    protocols_raw = fetch_json("https://api.llama.fi/protocols")
    dex_vol_raw = fetch_json(
        "https://api.llama.fi/overview/dexs?excludeTotalDataChart=false&excludeTotalDataChartBreakdown=true&dataType=dailyVolume"
    )
    fees_raw = fetch_json(
        "https://api.llama.fi/overview/fees?excludeTotalDataChart=false&excludeTotalDataChartBreakdown=true&dataType=dailyFees"
    )
    rev_raw = fetch_json(
        "https://api.llama.fi/overview/fees?excludeTotalDataChart=true&excludeTotalDataChartBreakdown=true&dataType=dailyRevenue"
    )

    # Kiểm định tính dừng 180 ngày
    stationarity_180d = run_stationarity_check_180d(dex_vol_raw, fees_raw)

    # ------------------------------------------------------------------
    # BƯỚC 1: LỌC DANH SÁCH GIAO THỨC DEX & TVL
    # ------------------------------------------------------------------
    df_tvl = pd.DataFrame([
        {
            "slug": str(p.get("slug", "")).lower().strip(),
            "name": p.get("name", ""),
            "chain_primary": p.get("chain", ""),
            "n_chains": len(p.get("chains", []) or []),
            "tvl_usd": float(p.get("tvl") or 0.0),
        }
        for p in protocols_raw
        if p.get("category") == "Dexs" and (p.get("tvl") or 0) >= MIN_TVL_USD
    ])

    def extract_metric(raw_obj: dict, col_24h: str, col_30d: str) -> pd.DataFrame:
        rows = []
        for p in raw_obj.get("protocols", []):
            slug = str(p.get("slug") or p.get("module") or "").lower().strip()
            if not slug:
                continue
            rows.append({
                "slug": slug,
                col_24h: float(p.get("total24h") or 0.0),
                col_30d: float(p.get("total30d") or 0.0),
            })
        return pd.DataFrame(rows).groupby("slug", as_index=False).max()

    df_vol = extract_metric(dex_vol_raw, "volume_24h_usd", "volume_30d_usd")
    df_fees = extract_metric(fees_raw, "fees_24h_usd", "fees_30d_usd")
    df_rev = extract_metric(rev_raw, "revenue_24h_usd", "revenue_30d_usd")

    df = (
        df_tvl
        .merge(df_vol, on="slug", how="inner")
        .merge(df_fees, on="slug", how="inner")
        .merge(df_rev, on="slug", how="left")
    )
    df["revenue_24h_usd"] = df["revenue_24h_usd"].fillna(0.0)
    df["revenue_30d_usd"] = df["revenue_30d_usd"].fillna(0.0)

    df["daily_volume_usd"] = np.where(df["volume_30d_usd"] > 0, df["volume_30d_usd"] / 30.0, df["volume_24h_usd"])
    df["daily_fees_usd"] = np.where(df["fees_30d_usd"] > 0, df["fees_30d_usd"] / 30.0, df["fees_24h_usd"])
    df["daily_revenue_usd"] = np.where(df["revenue_30d_usd"] > 0, df["revenue_30d_usd"] / 30.0, df["revenue_24h_usd"])

    df = df[(df["daily_volume_usd"] > 0) & (df["daily_fees_usd"] >= MIN_DAILY_FEES_USD)].copy()
    df = df.sort_values("tvl_usd", ascending=False).head(TOP_N_DEX).reset_index(drop=True)
    df.insert(0, "Agent_ID", np.arange(1, len(df) + 1))

    # ------------------------------------------------------------------
    # BƯỚC 2: PHÂN LOẠI CHIẾN LƯỢC THỰC TẾ (p_observed)
    # ------------------------------------------------------------------
    df["effective_fee_rate"] = df["daily_fees_usd"] / df["daily_volume_usd"]
    df["protocol_take_rate"] = np.where(df["daily_fees_usd"] > 0, df["daily_revenue_usd"] / df["daily_fees_usd"], 0.0)

    df["Strategy_Hawk"] = np.where(
        (df["effective_fee_rate"] <= HAWK_FEE_RATE_CUTOFF) | (df["protocol_take_rate"] <= 0.0001),
        1,
        0,
    )
    p_observed = float(df["Strategy_Hawk"].mean())

    # ------------------------------------------------------------------
    # BƯỚC 3: ĐO ĐỘC LẬP V VÀ C TỪ DỮ LIỆU THẬT (KHÔNG GIẢ ĐỊNH p_obs == p*)
    # ------------------------------------------------------------------
    # 1) Thặng dư V_i: Tổng phí giao dịch tạo ra mỗi ngày (USD)
    # 2) Chi phí xung đột trực tiếp C_i của các sàn tham gia chiến tranh phí:
    #    - LP_Fee_Rebate_USD: phần phí giao thức nhường lại 100% cho LP để hút thanh khoản
    #    - Foregone_Fee_USD: phần doanh thu phí mất đi do cắt phí thấp hơn chuẩn AMM 0.30%
    df["lp_fee_rebate_usd"] = np.maximum(0.0, df["daily_fees_usd"] - df["daily_revenue_usd"])
    df["foregone_fee_usd"] = np.maximum(0.0, BENCHMARK_AMM_FEE * df["daily_volume_usd"] - df["daily_fees_usd"])
    df["direct_conflict_cost_usd"] = df["lp_fee_rebate_usd"] + df["foregone_fee_usd"]

    V_usd = float(df["daily_fees_usd"].median())
    hawks_df = df[df["Strategy_Hawk"] == 1]
    C_direct_usd = float(hawks_df["direct_conflict_cost_usd"].median())

    # Tính p* lý thuyết ĐỘC LẬP từ V và C_direct
    p_star_theoretical = V_usd / C_direct_usd if C_direct_usd > 0 else np.nan
    equilibrium_gap = p_observed - p_star_theoretical

    if equilibrium_gap > 0.05:
        market_regime = "QUA_NONG (p_observed > p* ly thuyet: dang dot tro gia vuot muc can bang)"
    elif equilibrium_gap < -0.05:
        market_regime = "ON_HOA (p_observed < p* ly thuyet: canh tranh thap hon muc can bang)"
    else:
        market_regime = "CAN_BANG (p_observed ~ p* ly thuyet: thi truong van hanh gan ESS)"

    # Ma trận lợi ích từ (V_usd, C_direct_usd)
    u_HH_usd = (V_usd - C_direct_usd) / 2.0
    u_HD_usd = V_usd
    u_DH_usd = 0.0
    u_DD_usd = V_usd / 2.0

    # ------------------------------------------------------------------
    # BƯỚC 4: PHÂN TẦNG ĐỆM VỐN (TVL -> NGÂN QUỸ HOẠT ĐỘNG CHO DAPP)
    # ------------------------------------------------------------------
    q25_tvl, q75_tvl = df["tvl_usd"].quantile([0.25, 0.75])
    df["DEX_Tier"] = np.where(
        df["tvl_usd"] >= q75_tvl, "Large_Top25",
        np.where(df["tvl_usd"] >= q25_tvl, "Mid_50", "Small_Bottom25"),
    )
    p5_tvl, p95_tvl = np.quantile(df["tvl_usd"], [0.05, 0.95])
    df["TVL_Winsor_USD"] = np.clip(df["tvl_usd"], p5_tvl, p95_tvl)
    df["Operating_Treasury_USD"] = np.maximum(df["TVL_Winsor_USD"] * 0.005, 2.0 * C_direct_usd)

    tier_k0_dapp_usd = df.groupby("DEX_Tier")["Operating_Treasury_USD"].median().to_dict()

    # ------------------------------------------------------------------
    # BƯỚC 5: XUẤT EXCEL (CHƯƠNG 8) & JSON (NẠP VÀO SMART CONTRACT)
    # ------------------------------------------------------------------
    summary_df = pd.DataFrame({
        "Metric": [
            "Sample_Size_N_DEXs",
            "V_Daily_Fees_Median_USD",
            "C_Direct_Conflict_Cost_Median_USD",
            "p_Star_Theoretical (V / C_direct)",
            "p_Observed_Hawk_Share",
            "Equilibrium_Gap (p_obs - p_star)",
            "Market_Regime_Assessment",
            "Payoff_HH_USD",
            "Payoff_HD_USD",
            "Payoff_DD_USD",
            "DApp_Capital_Small_USD",
            "DApp_Capital_Mid_USD",
            "DApp_Capital_Large_USD",
            "Stationarity_180d_ADF_pvalue",
        ],
        "Value": [
            len(df),
            round(V_usd, 2),
            round(C_direct_usd, 2),
            round(p_star_theoretical, 4),
            round(p_observed, 4),
            round(equilibrium_gap, 4),
            market_regime,
            round(u_HH_usd, 2),
            round(u_HD_usd, 2),
            round(u_DD_usd, 2),
            round(tier_k0_dapp_usd.get("Small_Bottom25", 0), 2),
            round(tier_k0_dapp_usd.get("Mid_50", 0), 2),
            round(tier_k0_dapp_usd.get("Large_Top25", 0), 2),
            stationarity_180d.get("adf_pvalue"),
        ],
    })

    with pd.ExcelWriter(excel_out, engine="openpyxl") as writer:
        summary_df.to_excel(writer, sheet_name="Independent_VC_Summary", index=False)
        df.to_excel(writer, sheet_name="Clean_DEX_Protocols", index=False)

    scale = 10 ** MUSDC_DECIMALS
    dapp_params = {
        "source": "DefiLlama Public API (Independent V & C in Real USD)",
        "sample_size": len(df),
        "token_symbol": "mUSDC",
        "token_decimals": MUSDC_DECIMALS,
        "equilibrium_check": {
            "p_star_theoretical": round(p_star_theoretical, 4),
            "p_observed_hawk": round(p_observed, 4),
            "gap_obs_minus_star": round(equilibrium_gap, 4),
            "market_regime": market_regime,
            "stationarity_180d": stationarity_180d,
        },
        "usd_values": {
            "V_daily_fees_usd": round(V_usd, 2),
            "C_direct_conflict_cost_usd": round(C_direct_usd, 2),
            "u_HH_usd": round(u_HH_usd, 2),
            "u_HD_usd": round(u_HD_usd, 2),
            "u_DH_usd": 0.0,
            "u_DD_usd": round(u_DD_usd, 2),
            "tier_initial_capital_usd": {
                "Small_Bottom25": round(tier_k0_dapp_usd.get("Small_Bottom25", 0), 2),
                "Mid_50": round(tier_k0_dapp_usd.get("Mid_50", 0), 2),
                "Large_Top25": round(tier_k0_dapp_usd.get("Large_Top25", 0), 2),
            },
        },
        "solidity_constructor_args": {
            "V_units": int(round(V_usd * scale)),
            "C_units": int(round(C_direct_usd * scale)),
            "u_HH_units": int(round(u_HH_usd * scale)),
            "u_HD_units": int(round(u_HD_usd * scale)),
            "u_DH_units": 0,
            "u_DD_units": int(round(u_DD_usd * scale)),
            "k0_small_units": int(round(tier_k0_dapp_usd.get("Small_Bottom25", 0) * scale)),
            "k0_mid_units": int(round(tier_k0_dapp_usd.get("Mid_50", 0) * scale)),
            "k0_large_units": int(round(tier_k0_dapp_usd.get("Large_Top25", 0) * scale)),
        },
    }

    with open(json_out, "w", encoding="utf-8") as f:
        json.dump(dapp_params, f, indent=2, ensure_ascii=False)

    print("\n=== KẾT QUẢ KIỂM CHỨNG ĐỘC LẬP V & C (DEX ON-CHAIN) ===")
    print(summary_df.to_string(index=False))
    print("\n=== KIỂM ĐỊNH TÍNH DỪNG 180 NGÀY ===")
    print(json.dumps(stationarity_180d, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    run_dex_etl_independent_vc()