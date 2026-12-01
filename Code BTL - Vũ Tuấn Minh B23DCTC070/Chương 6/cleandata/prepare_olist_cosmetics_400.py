import os
import subprocess
import numpy as np
import pandas as pd
from scipy import stats


def ensure_olist_files(data_dir: str = "./.olist_data") -> None:
    """
    Kiểm tra các tệp CSV của Olist trong thư mục data_dir.
    Nếu chưa có sẵn, tự động tải về từ Kaggle (yêu cầu đã cấu hình kaggle.json).
    """
    required_files = [
        "olist_orders_dataset.csv",
        "olist_order_items_dataset.csv",
        "olist_products_dataset.csv",
        "product_category_name_translation.csv",
        "olist_sellers_dataset.csv",
        "olist_order_reviews_dataset.csv",
        "olist_order_payments_dataset.csv",
    ]
    missing = [f for f in required_files if not os.path.exists(os.path.join(data_dir, f))]
    if not missing:
        return

    os.makedirs(data_dir, exist_ok=True)
    print(f"Thiếu {len(missing)} tệp Olist. Đang tải từ Kaggle về '{data_dir}'...")
    subprocess.run(
        [
            "kaggle", "datasets", "download",
            "-d", "olistbr/brazilian-ecommerce",
            "--unzip", "-p", data_dir
        ],
        check=True
    )


def run_olist_etl_and_calibration(
    data_dir: str = "./.olist_data",
    target_categories: tuple = ("health_beauty", "perfumery"),
    min_items_sold: int = 2,
    n_agents: int = 400,
    sku_discount_threshold: float = 0.15,
    freight_subsidy_threshold: float = 0.25,
    seller_hawk_cutoff: float = 0.25,
    output_excel: str = "Data_Olist_CosmeticsBeauty_400_Clean.xlsx"
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Pipeline thu thập, làm sạch và hiệu chỉnh tham số từ 1 nguồn Olist duy nhất.
    """
    ensure_olist_files(data_dir)

    # ------------------------------------------------------------------
    # BƯỚC 1: ĐỌC 7 BẢNG QUAN HỆ TỪ BỘ DỮ LIỆU OLIST
    # ------------------------------------------------------------------
    orders = pd.read_csv(os.path.join(data_dir, "olist_orders_dataset.csv"))
    items = pd.read_csv(os.path.join(data_dir, "olist_order_items_dataset.csv"))
    products = pd.read_csv(os.path.join(data_dir, "olist_products_dataset.csv"))
    trans = pd.read_csv(os.path.join(data_dir, "product_category_name_translation.csv"))
    sellers_tbl = pd.read_csv(os.path.join(data_dir, "olist_sellers_dataset.csv"))
    reviews = pd.read_csv(os.path.join(data_dir, "olist_order_reviews_dataset.csv"))
    payments = pd.read_csv(os.path.join(data_dir, "olist_order_payments_dataset.csv"))

    # ------------------------------------------------------------------
    # BƯỚC 2: LỌC ĐƠN HÀNG GIAO THÀNH CÔNG & NGÀNH MỸ PHẨM - LÀM ĐẸP
    # ------------------------------------------------------------------
    valid_orders = orders.loc[
        orders["order_status"] == "delivered",
        ["order_id", "order_purchase_timestamp"]
    ].copy()
    df = items.merge(valid_orders, on="order_id", how="inner")

    prod_en = products.merge(trans, on="product_category_name", how="left")
    df = df.merge(
        prod_en[["product_id", "product_category_name", "product_category_name_english", "product_weight_g"]],
        on="product_id",
        how="inner"
    )
    df = df[df["product_category_name_english"].isin(target_categories)].copy()
    n_raw_items = len(df)

    # Nối điểm đánh giá trung bình và cờ sử dụng voucher theo đơn hàng
    rev_order = reviews.groupby("order_id", as_index=False)["review_score"].mean()
    pay_voucher = (
        payments.assign(is_voucher=(payments["payment_type"] == "voucher").astype(int))
        .groupby("order_id", as_index=False)["is_voucher"]
        .max()
    )
    df = df.merge(rev_order, on="order_id", how="left").merge(pay_voucher, on="order_id", how="left")
    df["is_voucher"] = df["is_voucher"].fillna(0).astype(int)

    # ------------------------------------------------------------------
    # BƯỚC 3: ĐO LƯỜNG HÀNH VI PHÁ GIÁ & TRỢ GIÁ VẬN CHUYỂN CẤP GIAO DỊCH
    # ------------------------------------------------------------------
    # 3a. Chiết khấu so với giá trung vị thị trường của cùng mã SKU (product_id)
    df["sku_median_price"] = df.groupby("product_id")["price"].transform("median")
    df["sku_seller_count"] = df.groupby("product_id")["seller_id"].transform("nunique")
    df["price_disc_vs_sku"] = np.where(
        df["sku_seller_count"] >= 2,
        (df["sku_median_price"] - df["price"]) / df["sku_median_price"],
        0.0
    )

    # 3b. Trợ giá vận chuyển so với mức cước chuẩn theo 5 phân vị trọng lượng
    med_weight = df["product_weight_g"].median()
    df["w_clean"] = df["product_weight_g"].fillna(med_weight).clip(lower=10)
    df["weight_bin"] = pd.qcut(df["w_clean"], q=5, duplicates="drop")
    df["expected_freight"] = df.groupby("weight_bin", observed=False)["freight_value"].transform("median")
    df["freight_subsidy"] = np.where(
        df["expected_freight"] > 0,
        (df["expected_freight"] - df["freight_value"]) / df["expected_freight"],
        0.0
    )

    # Gắn cờ giao dịch mang tính chất Diều hâu (H)
    df["is_hawk_tx"] = np.where(
        (df["price_disc_vs_sku"] > sku_discount_threshold) | (df["freight_subsidy"] > freight_subsidy_threshold),
        1, 0
    )

    # ------------------------------------------------------------------
    # BƯỚC 4: TỔNG HỢP THEO NHÀ BÁN HÀNG (seller_id) & LỌC TOP 400
    # ------------------------------------------------------------------
    sellers = df.groupby("seller_id", as_index=False).agg(
        total_orders=("order_id", "nunique"),
        total_items_sold=("order_item_id", "count"),
        unique_skus=("product_id", "nunique"),
        total_revenue=("price", "sum"),
        total_freight=("freight_value", "sum"),
        avg_price=("price", "mean"),
        avg_freight=("freight_value", "mean"),
        avg_rating=("review_score", "mean"),
        voucher_order_share=("is_voucher", "mean"),
        sku_disc_mean=("price_disc_vs_sku", "mean"),
        freight_sub_mean=("freight_subsidy", "mean"),
        hawk_tx_share=("is_hawk_tx", "mean"),
        primary_category=("product_category_name_english", lambda s: s.mode().iloc[0])
    )
    sellers = sellers.merge(
        sellers_tbl[["seller_id", "seller_city", "seller_state"]],
        on="seller_id",
        how="left"
    )
    n_raw_sellers = len(sellers)

    # Loại shop vãng lai (< 2 sản phẩm bán ra), sắp xếp theo doanh thu giảm dần và lấy 400 shop
    sellers_active = (
        sellers[sellers["total_items_sold"] >= min_items_sold]
        .sort_values("total_revenue", ascending=False)
        .copy()
    )
    n_active_sellers = len(sellers_active)

    sellers_400 = sellers_active.head(n_agents).copy().reset_index(drop=True)
    sellers_400["Agent_ID"] = np.arange(1, len(sellers_400) + 1)
    sellers_400["Grid_X"] = sellers_400.index // 20
    sellers_400["Grid_Y"] = sellers_400.index % 20

    # Phân tầng quy mô theo tứ phân vị doanh thu (25% Nhỏ - 50% Vừa - 25% Lớn)
    q25_rev, q75_rev = sellers_400["total_revenue"].quantile([0.25, 0.75])
    sellers_400["Seller_Tier"] = np.where(
        sellers_400["total_revenue"] >= q75_rev, "Large_Top25",
        np.where(sellers_400["total_revenue"] >= q25_rev, "Mid_50", "Small_Bottom25")
    )

    # ------------------------------------------------------------------
    # BƯỚC 5: SUY LUẬN THAM SỐ ĐẦU VÀO MESA (V, C_hat, K_i(0)) & KIỂM ĐỊNH
    # ------------------------------------------------------------------
    sellers_400["Strategy_Hawk"] = (sellers_400["hawk_tx_share"] > seller_hawk_cutoff).astype(int)
    sellers_400["Strategy_Hawk_30"] = (sellers_400["hawk_tx_share"] > 0.30).astype(int)

    p_emp = float(sellers_400["Strategy_Hawk"].mean())
    V_cal = 1.00
    C_cal = round(V_cal / p_emp, 6)

    # Đệm vốn dị biệt K_i(0) chuẩn hóa từ doanh thu thực thu (Winsorize 5%-95%)
    rel_rev = sellers_400["total_revenue"] / sellers_400["total_revenue"].median()
    p5, p95 = np.quantile(rel_rev, [0.05, 0.95])
    sellers_400["Rel_Scale_Winsor"] = np.clip(rel_rev, p5, p95)
    sellers_400["Initial_Capital_K0"] = sellers_400["Rel_Scale_Winsor"] * (10.0 * C_cal / 2.0)

    # Kiểm định t một mẫu đối chiếu với nghiệm lý thuyết p* = 0.40
    t_stat, p_val = stats.ttest_1samp(sellers_400["Strategy_Hawk"], 0.40)

    summary_df = pd.DataFrame({
        "Metric": [
            "Target_Categories",
            "Raw_Delivered_Items",
            "Raw_Unique_Sellers",
            "Active_Sellers_Ge2",
            "Final_Clean_Agents_N",
            "p_empirical_Hawk_25",
            "p_empirical_Hawk_30",
            "V_calibrated",
            "C_calibrated",
            "K0_Median",
            "K0_Mean",
            "K0_Min_P5",
            "K0_Max_P95",
            "T_Stat_vs_ESS_40pct",
            "P_Value_vs_ESS_40pct"
        ],
        "Value": [
            " + ".join(target_categories),
            n_raw_items,
            n_raw_sellers,
            n_active_sellers,
            len(sellers_400),
            round(p_emp, 4),
            round(float(sellers_400["Strategy_Hawk_30"].mean()), 4),
            V_cal,
            round(C_cal, 4),
            round(float(sellers_400["Initial_Capital_K0"].median()), 4),
            round(float(sellers_400["Initial_Capital_K0"].mean()), 4),
            round(float(sellers_400["Initial_Capital_K0"].min()), 4),
            round(float(sellers_400["Initial_Capital_K0"].max()), 4),
            round(float(t_stat), 4),
            round(float(p_val), 4)
        ]
    })

    # ------------------------------------------------------------------
    # BƯỚC 6: XUẤT DỮ LIỆU SẠCH RA EXCEL
    # ------------------------------------------------------------------
    with pd.ExcelWriter(output_excel, engine="openpyxl") as writer:
        summary_df.to_excel(writer, sheet_name="Calibration_Summary", index=False)
        sellers_400.to_excel(writer, sheet_name="Clean_400_Sellers", index=False)

    print("=== KẾT QUẢ THU THẬP & CHUẨN HÓA DỮ LIỆU OLIST (N = 400) ===")
    print(summary_df.to_string(index=False))
    print(f"\nĐã xuất tệp chuẩn hóa: {output_excel}")
    return sellers_400, summary_df


if __name__ == "__main__":
    run_olist_etl_and_calibration(data_dir="./.olist_data")