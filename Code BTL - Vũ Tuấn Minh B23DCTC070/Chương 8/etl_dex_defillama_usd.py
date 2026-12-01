import json
import requests
import numpy as np
import pandas as pd


# ==============================================================================
# CẤU HÌNH THAM SỐ LỌC DỮ LIỆU DEX (CÁCH 2: GIÁ TRỊ USD THẬT)
# ==============================================================================
TOP_N_DEX = 100                 # Quy mô mẫu (100 DEX = lưới 10x10; có thể đổi thành 225)
MIN_TVL_USD = 100_000           # Loại các sàn quá nhỏ / đã chết (TVL < $100,000)
MIN_DAILY_FEES_USD = 100        # Loại các sàn không phát sinh phí giao dịch
HAWK_FEE_RATE_CUTOFF = 0.0010   # Phá giá phí: mức phí thực tế <= 0.10% (chuẩn AMM là 0.25% - 0.30%)
MUSDC_DECIMALS = 6              # Chuẩn token mUSDC trên Smart Contract (1 mUSDC = 10^6 units)


def fetch_json(url: str) -> dict | list:
    """Gọi API công khai của DefiLlama (không cần API key)."""
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    return resp.json()


def run_dex_etl_real_usd(
    excel_out: str = "Data_DEX_RealUSD_Clean.xlsx",
    json_out: str = "dex_dapp_params_usd.json",
):
    print("1. Đang tải dữ liệu thật từ DefiLlama API...")
    protocols_raw = fetch_json("https://api.llama.fi/protocols")
    dex_vol_raw = fetch_json(
        "https://api.llama.fi/overview/dexs?excludeTotalDataChart=true&excludeTotalDataChartBreakdown=true&dataType=dailyVolume"
    )
    fees_raw = fetch_json(
        "https://api.llama.fi/overview/fees?excludeTotalDataChart=true&excludeTotalDataChartBreakdown=true&dataType=dailyFees"
    )
    rev_raw = fetch_json(
        "https://api.llama.fi/overview/fees?excludeTotalDataChart=true&excludeTotalDataChartBreakdown=true&dataType=dailyRevenue"
    )

    # ------------------------------------------------------------------
    # BƯỚC 1: LỌC DANH SÁCH GIAO THỨC DEX & TVL (ĐỆM VỐN THẬT BẰNG USD)
    # ------------------------------------------------------------------
    df_tvl = pd.DataFrame([
        {
            "slug": str(p.get("slug", "")).lower().strip(),
            "name": p.get("name", ""),
            "category": p.get("category", ""),
            "chain_primary": p.get("chain", ""),
            "n_chains": len(p.get("chains", []) or []),
            "tvl_usd": float(p.get("tvl") or 0.0),
        }
        for p in protocols_raw
        if p.get("category") == "Dexs" and (p.get("tvl") or 0) >= MIN_TVL_USD
    ])

    # ------------------------------------------------------------------
    # BƯỚC 2: NỐI DỮ LIỆU KHỐI LƯỢNG (VOLUME), PHÍ (FEES) & DOANH THU (REVENUE)
    # ------------------------------------------------------------------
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

    # Dùng trung bình ngày trong 30 ngày (ổn định hơn số liệu 24h đơn lẻ)
    df["daily_volume_usd"] = np.where(df["volume_30d_usd"] > 0, df["volume_30d_usd"] / 30.0, df["volume_24h_usd"])
    df["daily_fees_usd"] = np.where(df["fees_30d_usd"] > 0, df["fees_30d_usd"] / 30.0, df["fees_24h_usd"])
    df["daily_revenue_usd"] = np.where(df["revenue_30d_usd"] > 0, df["revenue_30d_usd"] / 30.0, df["revenue_24h_usd"])

    # Lọc các sàn có hoạt động thực và lấy Top N theo TVL
    df = df[(df["daily_volume_usd"] > 0) & (df["daily_fees_usd"] >= MIN_DAILY_FEES_USD)].copy()
    df = df.sort_values("tvl_usd", ascending=False).head(TOP_N_DEX).reset_index(drop=True)
    df.insert(0, "Agent_ID", np.arange(1, len(df) + 1))

    # ------------------------------------------------------------------
    # BƯỚC 3: ĐO LƯỜNG HÀNH VI DIỀU HÂU (H = 1) TRÊN THỊ TRƯỜNG DEX
    # ------------------------------------------------------------------
    # Tỷ lệ phí thực tế = Fees / Volume; Tỷ lệ giữ lại của giao thức = Revenue / Fees
    df["effective_fee_rate"] = df["daily_fees_usd"] / df["daily_volume_usd"]
    df["protocol_take_rate"] = np.where(df["daily_fees_usd"] > 0, df["daily_revenue_usd"] / df["daily_fees_usd"], 0.0)

    # Gắn cờ Diều hâu (H = 1): phá giá bậc phí (<= 0.10%) HOẶC hoàn 100% phí cho LP để hút thanh khoản (take_rate == 0)
    df["Strategy_Hawk"] = np.where(
        (df["effective_fee_rate"] <= HAWK_FEE_RATE_CUTOFF) | (df["protocol_take_rate"] <= 0.0001),
        1,
        0,
    )

    # Phân tầng quy mô theo tứ phân vị TVL (25% Nhỏ - 50% Vừa - 25% Lớn)
    q25_tvl, q75_tvl = df["tvl_usd"].quantile([0.25, 0.75])
    df["DEX_Tier"] = np.where(
        df["tvl_usd"] >= q75_tvl, "Large_Top25",
        np.where(df["tvl_usd"] >= q25_tvl, "Mid_50", "Small_Bottom25"),
    )

    # ------------------------------------------------------------------
    # BƯỚC 4: HIỆU CHỈNH BỘ THAM SỐ BẰNG USD THẬT (CÁCH 2)
    # ------------------------------------------------------------------
    p_emp_dex = float(df["Strategy_Hawk"].mean())
    V_usd = float(df["daily_fees_usd"].median())       # Thặng dư V = Trung vị phí giao dịch/ngày (USD)
    C_usd = V_usd / p_emp_dex                          # Chi phí xung đột C (USD/ngày)

    u_HH_usd = (V_usd - C_usd) / 2.0
    u_HD_usd = V_usd
    u_DH_usd = 0.0
    u_DD_usd = V_usd / 2.0

    # Đệm vốn K0 bằng USD thật (Winsorize TVL 5%-95% để tránh ngoại lai cực đoan)
    p5_tvl, p95_tvl = np.quantile(df["tvl_usd"], [0.05, 0.95])
    df["TVL_Winsor_USD"] = np.clip(df["tvl_usd"], p5_tvl, p95_tvl)

    # Quy đổi đệm vốn khả dụng cho DApp (mô phỏng ngân quỹ hoạt động = 5% TVL hoặc tối thiểu 2x C_usd)
    # Giúp các vòng đấu trên DApp có thể chứng kiến phá sản trong 5-15 vòng chơi thay vì hàng nghìn vòng
    df["Operating_Treasury_USD"] = np.maximum(df["TVL_Winsor_USD"] * 0.005, 2.0 * C_usd)

    tier_k0_real_tvl = df.groupby("DEX_Tier")["TVL_Winsor_USD"].median().to_dict()
    tier_k0_dapp_usd = df.groupby("DEX_Tier")["Operating_Treasury_USD"].median().to_dict()

    # Quỹ mẫu Cơ chế 3 (Empirical Bootstrap từ nhóm DEX nhỏ)
    df_m3 = df[df["DEX_Tier"] == "Small_Bottom25"].copy().reset_index(drop=True)
    df_m3.insert(0, "Bootstrap_Pool_ID", np.arange(1, len(df_m3) + 1))
    df_m3["Sampling_Weight"] = 1.0 / len(df_m3)

    # ------------------------------------------------------------------
    # BƯỚC 5: XUẤT EXCEL (CHƯƠNG 8) & JSON (NẠP THẲNG VÀO SMART CONTRACT)
    # ------------------------------------------------------------------
    summary_df = pd.DataFrame({
        "Metric": [
            "Sample_Size_N_DEXs",
            "p_Empirical_Hawk_DEX",
            "V_Daily_Fees_Median_USD",
            "C_Conflict_Cost_USD",
            "Payoff_HH_USD",
            "Payoff_HD_USD",
            "Payoff_DH_USD",
            "Payoff_DD_USD",
            "TVL_Median_Small_USD",
            "TVL_Median_Mid_USD",
            "TVL_Median_Large_USD",
            "DApp_Capital_Small_USD",
            "DApp_Capital_Mid_USD",
            "DApp_Capital_Large_USD",
        ],
        "Value": [
            len(df),
            round(p_emp_dex, 4),
            round(V_usd, 2),
            round(C_usd, 2),
            round(u_HH_usd, 2),
            round(u_HD_usd, 2),
            round(u_DH_usd, 2),
            round(u_DD_usd, 2),
            round(tier_k0_real_tvl.get("Small_Bottom25", 0), 2),
            round(tier_k0_real_tvl.get("Mid_50", 0), 2),
            round(tier_k0_real_tvl.get("Large_Top25", 0), 2),
            round(tier_k0_dapp_usd.get("Small_Bottom25", 0), 2),
            round(tier_k0_dapp_usd.get("Mid_50", 0), 2),
            round(tier_k0_dapp_usd.get("Large_Top25", 0), 2),
        ],
    })

    with pd.ExcelWriter(excel_out, engine="openpyxl") as writer:
        summary_df.to_excel(writer, sheet_name="Calibration_Summary", index=False)
        df.to_excel(writer, sheet_name="Clean_DEX_Protocols", index=False)
        df_m3.to_excel(writer, sheet_name="Mechanism3_Bootstrap_Pool", index=False)

    # Quy đổi sang đơn vị số nguyên của token mUSDC (decimals = 6) cho Solidity
    scale = 10 ** MUSDC_DECIMALS
    dapp_params = {
        "source": "DefiLlama Public API (Real USD - Method 2)",
        "sample_size": len(df),
        "token_symbol": "mUSDC",
        "token_decimals": MUSDC_DECIMALS,
        "p_empirical_hawk": round(p_emp_dex, 4),
        "usd_values": {
            "V_daily_fees_usd": round(V_usd, 2),
            "C_conflict_cost_usd": round(C_usd, 2),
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
            "C_units": int(round(C_usd * scale)),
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

    print("\n=== KẾT QUẢ HIỆU CHỈNH DỮ LIỆU DEX THẬT (USD) ===")
    print(summary_df.to_string(index=False))
    print(f"\nĐã xuất 2 tệp:\n - Excel (Chương 8): {excel_out}\n - JSON (Smart Contract): {json_out}")


if __name__ == "__main__":
    run_dex_etl_real_usd()