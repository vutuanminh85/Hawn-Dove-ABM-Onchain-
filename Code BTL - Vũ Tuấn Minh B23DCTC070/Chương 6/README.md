# Chương 6 — Mô phỏng Tác tử (ABM): Động lực học Tiến hóa trong Chiến tranh Giá cả Thị trường Bán lẻ

Thư mục này chứa toàn bộ mã nguồn, dữ liệu gốc Olist, dữ liệu đã làm sạch và quy trình chạy mô phỏng tác tử (Mesa 3.x), kiểm định kinh tế lượng và xuất biểu đồ học thuật cho **Chương 6**.

---

## 1. Cấu trúc thư mục

```text
Chương 6/
├── .olist_data/                              # 9 tệp CSV dữ liệu thô từ Olist (nguồn gốc)
│   ├── olist_orders_dataset.csv
│   ├── olist_order_items_dataset.csv
│   ├── olist_products_dataset.csv
│   ├── product_category_name_translation.csv
│   ├── olist_sellers_dataset.csv
│   ├── olist_order_reviews_dataset.csv
│   ├── olist_order_payments_dataset.csv
│   ├── olist_customers_dataset.csv
│   └── olist_geolocation_dataset.csv
│
├── cleandata/                                # Giai đoạn 1: Lọc, gán nhãn & chuẩn hóa dữ liệu
│   ├── prepare_olist_cosmetics_400.py        # Script ETL lọc 400 seller & hiệu chỉnh tham số
│   └── Data_Olist_CosmeticsBeauty_400_Clean2.xlsx  # Dữ liệu đầu vào sạch cho mô hình Mesa
│
├── model.py                                  # Lõi mô hình Mesa (RetailFirmAgent, RetailFirmMarketModel)
├── run_chapter6_simulation.py                # Chạy mô phỏng Monte Carlo (6 kịch bản × 30 runs × 200 chu kỳ)
├── run_econometrics.py                       # Kiểm định chuỗi thời gian, phân tầng vốn & Panel Logit
├── generate_charts.py                        # Xuất 4 biểu đồ 300 DPI tiếng Việt có dấu
│
├── outputs/                                  # Toàn bộ kết quả đầu ra
│   ├── mesa_macro_timeseries.csv             # 6.000 dòng vĩ mô (Baseline_p25, 30 runs × 200 steps)
│   ├── mesa_micro_panel.csv                  # 80.000 dòng bảng vi mô (Run 1, 400 agents × 200 steps)
│   ├── mesa_scenarios_timeseries.csv         # 36.000 dòng so sánh 6 kịch bản
│   ├── spatial_snapshots_run1.npz            # Ma trận không gian 20×20 tại t = 0, 50, 200 (Run 1)
│   ├── chapter6_tables.xlsx                  # 4 bảng kết quả Chương 6 (6.1 → 6.4)
│   ├── chapter6_stata.do                     # Script đối chứng Panel Logit trên Stata 17
│   └── figures/                              # 4 biểu đồ PNG (300 DPI)
│       ├── fig6_1_hawk_trajectory.png
│       ├── fig6_2_spatial_snapshots.png
│       ├── fig6_3_bankruptcy_and_capital.png
│       └── fig6_4_sensitivity_comparison.png
│
└── README.md
```

---

## 2. Yêu cầu môi trường & Cài đặt

- **Phiên bản Python khuyến nghị:** Python 3.11 (trên máy hiện tại: `C:\Users\PC\AppData\Local\Programs\Python\Python311\python.exe`).
  > **Lưu ý trên Windows:** Không nên chạy bằng Python 3.14 (`AppData\Local\Python\bin\python.exe`) nếu chính sách *Application Control* của Windows chặn file DLL `_pcg64` của `numpy`.
- **Cài đặt các thư viện cần thiết (nếu chạy trên máy mới):**
  ```powershell
  C:\Users\PC\AppData\Local\Programs\Python\Python311\python.exe -m pip install "mesa>=3.0" pandas numpy scipy statsmodels matplotlib openpyxl
  ```

---

## 3. Quy trình 1 — Chạy lọc, gán nhãn và chuẩn hóa dữ liệu (`cleandata/`)

> **Lưu ý:** Nếu đã có sẵn tệp `cleandata/Data_Olist_CosmeticsBeauty_400_Clean2.xlsx`, bạn có thể bỏ qua bước này và đi thẳng sang **Quy trình 2**.

1. Mở terminal tại thư mục gốc **`Chương 6`** (bắt buộc đứng ở `Chương 6` vì script đọc dữ liệu từ đường dẫn tương đối `./.olist_data`):
   ```powershell
   cd "c:\PTIT - Năm 4\Tiền số bitcoin\Code BTL - Vũ Tuấn Minh B23DCTC070\Chương 6"
   ```
2. Chạy script lọc dữ liệu:
   ```powershell
   C:\Users\PC\AppData\Local\Programs\Python\Python311\python.exe cleandata/prepare_olist_cosmetics_400.py
   ```

### Tóm tắt logic xử lý & gán nhãn trong `prepare_olist_cosmetics_400.py`
1. **Kiểm tra dữ liệu nguồn:** Nếu thư mục `./.olist_data` thiếu tệp CSV, hàm `ensure_olist_files` sẽ tự gọi `kaggle datasets download -d olistbr/brazilian-ecommerce --unzip` (yêu cầu đã cài Kaggle CLI và cấu hình `kaggle.json`).
2. **Lọc giao dịch hợp lệ:** Chỉ giữ đơn hàng `order_status == "delivered"` thuộc 2 ngành `health_beauty` và `perfumery` (`12.805` dòng giao dịch), nối `review_score` và cờ thanh toán `voucher`.
3. **Gán nhãn cấp giao dịch (`is_hawk_tx`):** Giao dịch bị gắn cờ Diều hâu (`1`) nếu thỏa mãn ít nhất 1 trong 2 điều kiện:
   - Phá giá so với giá trung vị cùng SKU (`sku_seller_count >= 2`): `price_disc_vs_sku > 0.15` (> 15%).
   - Trợ giá vận chuyển so với mức cước trung vị của 5 phân vị trọng lượng (`product_weight_g`): `freight_subsidy > 0.25` (> 25%).
4. **Tổng hợp & gán nhãn cấp nhà bán hàng:** Lọc shop bán tối thiểu 2 sản phẩm (`449` active sellers), lấy top **400** shop theo doanh thu giảm dần, gán `Strategy_Hawk = 1` nếu `hawk_tx_share > 0.25` (và biến kiểm tra độ nhạy `Strategy_Hawk_30` với ngưỡng `> 0.30`).
5. **Hiệu chỉnh tham số & phân tầng:** Chia 3 tầng quy mô (`Small_Bottom25`, `Mid_50`, `Large_Top25`), chuẩn hóa đệm vốn `Initial_Capital_K0` (Winsorize 5%–95%) và xuất bảng tổng hợp tham số (`V = 1.0`, `p_emp = 0.38`, `C = 2.6316`).

---

## 4. Quy trình 2 — Chạy mô phỏng, kiểm định kinh tế lượng & vẽ biểu đồ

### ⚠️ Lưu ý quan trọng về đường dẫn tệp Excel trước khi chạy
Trong `model.py`, biến `DEFAULT_EXCEL_PATH` đang đặt mặc định là `"Data_Olist_CosmeticsBeauty_400_Clean2.xlsx"` (tìm ngay ở thư mục gốc `Chương 6/`), trong khi tệp Excel hiện được cất trong `cleandata/`. Trước khi chạy bước dưới đây, hãy chọn **1 trong 2 cách**:
- **Cách A (khuyến nghị nếu giữ nguyên code):** Copy tệp `cleandata\Data_Olist_CosmeticsBeauty_400_Clean2.xlsx` ra ngoài thư mục `Chương 6\`.
- **Cách B:** Mở `model.py` (dòng 14) và sửa thành:
  ```python
  DEFAULT_EXCEL_PATH = "cleandata/Data_Olist_CosmeticsBeauty_400_Clean2.xlsx"
  ```

### Thứ tự chạy chương trình (từ thư mục `Chương 6/`)

```powershell
# Di chuyển vào thư mục Chương 6
cd "c:\PTIT - Năm 4\Tiền số bitcoin\Code BTL - Vũ Tuấn Minh B23DCTC070\Chương 6"

# Bước 1: Chạy mô phỏng Monte Carlo 6 kịch bản (30 runs × 200 chu kỳ)
C:\Users\PC\AppData\Local\Programs\Python\Python311\python.exe run_chapter6_simulation.py

# Bước 2: Chạy kiểm định kinh tế lượng & xuất bảng Excel + file Stata
C:\Users\PC\AppData\Local\Programs\Python\Python311\python.exe run_econometrics.py

# Bước 3: Vẽ và xuất 4 biểu đồ 300 DPI vào outputs/figures/
C:\Users\PC\AppData\Local\Programs\Python\Python311\python.exe generate_charts.py
```

*(Lưu ý: Bắt buộc chạy theo đúng thứ tự **Bước 1 → Bước 2** và **Bước 1 → Bước 3** vì `run_econometrics.py` và `generate_charts.py` đọc dữ liệu đầu ra từ `outputs/` do `run_chapter6_simulation.py` sinh ra).*

---

## 5. Đối chiếu kết quả hồi quy trên Stata 17 (Tùy chọn)

Sau khi chạy xong Bước 2, mở **Stata 17** và chạy:
```stata
cd "c:\PTIT - Năm 4\Tiền số bitcoin\Code BTL - Vũ Tuấn Minh B23DCTC070\Chương 6\outputs"
do chapter6_stata.do
```
File `chapter6_stata.do` sẽ tự động nạp `mesa_micro_panel.csv`, khai báo `xtset agent_id step`, ước lượng Phương trình 1 (`logit` với `vce(cluster agent_id)`, `margins, dydx(*)`, `xtlogit ..., re`) và kiểm tra hiện tượng tách hoàn toàn (*quasi-complete separation*) ở Phương trình 2 (`Bankrupt`).

---

## 6. Diễn giải nhanh các tệp đầu ra (`outputs/`)

| Tệp đầu ra | Nội dung chính |
| :--- | :--- |
| `mesa_macro_timeseries.csv` | Chuỗi thời gian 30 runs × 200 bước của kịch bản cơ sở `Baseline_p25` (`Hawk_Share`, `Mean_Profit`, `Mean_Capital`, phá sản theo tầng). |
| `mesa_micro_panel.csv` | Dữ liệu bảng 400 tác tử × 200 bước = 80.000 quan sát từ Run 1 dùng cho hồi quy Panel Logit. |
| `mesa_scenarios_timeseries.csv` | Chuỗi thời gian 6 kịch bản × 30 runs × 200 bước = 36.000 dòng phục vụ phân tích độ nhạy. |
| `spatial_snapshots_run1.npz` | Ma trận chiến lược & tầng quy mô 20×20 tại các mốc `t = 0`, `t = 50`, `t = 200` của Run 1. |
| `chapter6_tables.xlsx` | 4 sheet kết quả: `Table_6_1_Equilibrium`, `Table_6_2_Capital_Tiers`, `Table_6_3_Panel_Logit`, `Table_6_4_Sensitivity`. |
| `figures/fig6_1_hawk_trajectory.png` | Hình 6.1: Quỹ đạo hội tụ tỷ lệ chiến tranh giá $p_t$ (`Burn-in` vs `Steady State`). |
| `figures/fig6_2_spatial_snapshots.png` | Hình 6.2: Tiến hóa cụm không gian lưới 20×20 tại `t = 0, 50, 200`. |
| `figures/fig6_3_bankruptcy_and_capital.png` | Hình 6.3: Tích lũy phá sản và quỹ đạo đệm vốn theo 3 tầng quy mô. |
| `figures/fig6_4_sensitivity_comparison.png` | Hình 6.4: So sánh tỷ lệ Diều hâu dừng và tổng số vụ phá sản qua 6 kịch bản. |

---

## 7. Xử lý sự cố thường gặp

- **Lỗi `FileNotFoundError: Data_Olist_CosmeticsBeauty_400_Clean2.xlsx`:** Chưa copy tệp Excel từ `cleandata/` ra `Chương 6/` hoặc chưa chỉnh `DEFAULT_EXCEL_PATH` trong `model.py` (xem Mục 4).
- **Lỗi `ImportError: DLL load failed while importing _pcg64`:** Đang chạy nhầm bằng Python 3.14; cần chuyển sang Python 3.11 (`C:\Users\PC\AppData\Local\Programs\Python\Python311\python.exe`).
- **Lỗi `FileNotFoundError: [WinError 2]` khi chạy `prepare_olist_cosmetics_400.py`:** Script không tìm thấy thư mục `.olist_data` tại thư mục hiện hành (cần `cd` vào `Chương 6/` trước khi chạy).
