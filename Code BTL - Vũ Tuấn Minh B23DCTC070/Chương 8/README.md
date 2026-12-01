# Chương 8 — Đối chiếu Web2 vs. Web3 DEX (DefiLlama API, ABM & Smart Contract DApp trên Base Sepolia)

Thư mục này chứa toàn bộ quy trình **thu thập dữ liệu thực từ DefiLlama**, **mô phỏng không gian Hawk–Dove**, **xuất biểu đồ Chương 8**, và **triển khai/vận hành DApp On-chain (Solidity + Bot Service + Next.js Frontend)** trên mạng thử nghiệm **Base Sepolia** (Chain ID: `84532`).

---

## 1. Cấu trúc thư mục

```text
Chương 8/
├── etl_dex_defillama_v2.py                   # [Chính thức] Cào API DefiLlama, đo độc lập V & C, kiểm định 180 ngày
├── etl_dex_defillama_usd.py                  # [Bản v1] Cào API DefiLlama (tính C = V / p_emp)
├── Data_DEX_Independent_VC.xlsx              # Dữ liệu sạch 100 DEX từ v2 (đầu vào cho run_mesa_dex.py)
├── Data_DEX_RealUSD_Clean.xlsx               # Dữ liệu sạch 100 DEX từ v1
├── dex_dapp_params_usd_v2.json               # Bộ tham số quy đổi đơn vị mUSDC (6 decimals) từ v2
├── dex_dapp_params_usd.json                  # Bộ tham số quy đổi đơn vị mUSDC từ v1
│
├── run_mesa_dex.py                           # Chạy mô phỏng không gian 10×10 (N = 100 DEX, 30 runs × 200 chu kỳ)
├── dex_mesa_summary.xlsx                     # Bảng tổng hợp kết quả mô phỏng (λ = 0.50 và λ = 1.00)
├── plot_chapter8_figures.py                  # Xuất 2 biểu đồ 300 DPI của Chương 8
├── Hinh_8_1_Doi_chieu_Web2_Web3.png          # Hình 8.1: Đối chiếu dịch chuyển cân bằng Web2 Olist vs. Web3 DEX
├── Hinh_8_2_Sup_do_va_Onchain_Base_Sepolia.png # Hình 8.2: Phân tầng phá sản DEX & kết quả On-chain Base Sepolia
├── bao_cao_chuong8_tong_hop.tex              # Báo cáo LaTeX tổng hợp Chương 8
│
├── Dapp/                                     # Hệ thống Web3 DApp On-chain (Hardhat + Foundry + Bot + Next.js)
│   ├── contracts/
│   │   ├── MockUSDC.sol                      # Token ERC-20 giả lập USDC (6 decimals)
│   │   └── HawkDoveArena.sol                 # Smart Contract đấu trường lưới 3×3 (Commit–Reveal & Tái gia nhập)
│   ├── scripts/deploy.js                     # Script triển khai Hardhat
│   ├── script/Deploy.s.sol                   # Script triển khai Foundry
│   ├── test/                                 # Bộ test Solidity (Foundry) & JS (Hardhat)
│   ├── deployments/                          # Địa chỉ contract đã deploy & nhật ký vòng đấu (base_sepolia.json, round_logs.json)
│   ├── bot_service/
│   │   ├── bot_runner.py                     # Dịch vụ bot Python điều khiển 8 ô đối thủ tự động trên Base Sepolia
│   │   └── requirements.txt                  # Thư viện Python cho bot (web3, eth-account, python-dotenv)
│   ├── frontend/                             # Giao diện web Next.js 14 + Tailwind CSS + Ethers.js v6
│   ├── .env.example                          # Mẫu cấu hình RPC & PRIVATE_KEY
│   ├── hardhat.config.js
│   ├── foundry.toml
│   └── package.json
│
└── README.md
```

---

## 2. Yêu cầu môi trường & Cài đặt

### a) Môi trường Python (ETL, Mô phỏng & Bot Web3)
- Khuyến nghị dùng **Python 3.11** (`C:\Users\PC\AppData\Local\Programs\Python\Python311\python.exe`) để tránh lỗi Windows Application Control chặn DLL `numpy` trên Python 3.14.
- Cài thư viện cho phần phân tích & mô phỏng (tại `Chương 8/`):
  ```powershell
  C:\Users\PC\AppData\Local\Programs\Python\Python311\python.exe -m pip install requests pandas numpy scipy statsmodels matplotlib openpyxl
  ```
- Cài thư viện cho dịch vụ Bot On-chain (nếu chạy `Dapp/bot_service/bot_runner.py`):
  ```powershell
  C:\Users\PC\AppData\Local\Programs\Python\Python311\python.exe -m pip install -r Dapp/bot_service/requirements.txt
  ```

### b) Môi trường Node.js (Smart Contract & Frontend DApp)
- Cần **Node.js (>= 18)** và `npm` để biên dịch/test Hardhat trong `Dapp/` và chạy Next.js trong `Dapp/frontend/`.

---

## 3. Quy trình 1 — Cào, lọc & hiệu chỉnh dữ liệu thực từ DefiLlama API

> **Lưu ý:** Cần kết nối Internet để gọi DefiLlama Public API (`https://api.llama.fi`, không yêu cầu API key). Nếu đã có sẵn `Data_DEX_Independent_VC.xlsx`, bạn có thể giữ nguyên kết quả cũ hoặc chạy lại để cập nhật số liệu mới nhất theo thời gian thực.

Di chuyển vào thư mục `Chương 8/`:
```powershell
cd "c:\PTIT - Năm 4\Tiền số bitcoin\Code BTL - Vũ Tuấn Minh B23DCTC070\Chương 8"

# Chạy bản chính thức v2 (đo độc lập V và C_direct + kiểm định chuỗi 180 ngày)
C:\Users\PC\AppData\Local\Programs\Python\Python311\python.exe etl_dex_defillama_v2.py
```
*(Tùy chọn: chạy `etl_dex_defillama_usd.py` nếu muốn tạo lại bộ dữ liệu bản v1 `Data_DEX_RealUSD_Clean.xlsx`).*

### Logic lọc & gán nhãn dữ liệu trong `etl_dex_defillama_v2.py`
1. **Thu thập 4 nguồn API DefiLlama:** `protocols` (TVL), `overview/dexs` (Volume 24h/30d & chuỗi 180 ngày), `overview/fees` (`dailyFees` và `dailyRevenue`).
2. **Lọc mẫu `N = 100` sàn DEX:** Giữ `category == "Dexs"`, `tvl_usd >= $100,000`, `daily_fees_usd >= $100` (tính theo trung bình ngày `30d / 30` để giảm nhiễu), sắp xếp giảm dần theo TVL và lấy Top **100** sàn (tương ứng lưới `10 × 10`).
3. **Gán nhãn Diều hâu (`Strategy_Hawk = 1`):** Sàn bị gắn nhãn Diều hâu nếu:
   - Phá giá bậc phí: `effective_fee_rate = daily_fees / daily_volume <= 0.0010` ($\le 0{,}10\%$), **hoặc**
   - Hy sinh doanh thu giao thức để hút thanh khoản (nhường $\approx 100\%$ phí cho LP): `protocol_take_rate = daily_revenue / daily_fees <= 0.0001`.
4. **Đo lường độc lập $V$ và $C_{\text{direct}}$:**
   - Thặng dư $V$: trung vị `daily_fees_usd` toàn mẫu.
   - Chi phí xung đột trực tiếp $C_{\text{direct}}$: trung vị tổng `lp_fee_rebate_usd` (phí nhường cho LP) + `foregone_fee_usd` (phần phí thất thu so với chuẩn AMM `0.30%`) trong nhóm sàn Diều hâu.
   - Từ đó tính $p^* = V / C_{\text{direct}}$ độc lập với tỷ lệ quan sát thực tế $p_{\text{obs}}$, kèm kiểm định dừng ADF & KPSS trên chuỗi tỷ lệ phí 180 ngày.
5. **Phân tầng quy mô & xuất tham số cho Smart Contract:** Chia 3 tầng theo tứ phân vị TVL (`Small_Bottom25`, `Mid_50`, `Large_Top25`), Winsorize 5%–95%, tính ngân quỹ hoạt động (`max(0.5% * TVL_Winsor, 2 * C_direct)`), và quy đổi sang đơn vị số nguyên `mUSDC` (`10^6`) xuất ra `Data_DEX_Independent_VC.xlsx` và `dex_dapp_params_usd_v2.json`.

---

## 4. Quy trình 2 — Chạy mô phỏng ABM & vẽ biểu đồ Chương 8 (Off-chain)

Thực hiện tuần tự từ thư mục `Chương 8/`:

```powershell
# Bước 1: Chạy mô phỏng không gian 10×10 (30 runs × 200 chu kỳ cho λ=0.50 và λ=1.00)
# Đọc từ Data_DEX_Independent_VC.xlsx -> Xuất dex_mesa_summary.xlsx
C:\Users\PC\AppData\Local\Programs\Python\Python311\python.exe run_mesa_dex.py

# Bước 2: Vẽ và xuất 2 biểu đồ 300 DPI của Chương 8
# Xuất Hinh_8_1_Doi_chieu_Web2_Web3.png và Hinh_8_2_Sup_do_va_Onchain_Base_Sepolia.png
C:\Users\PC\AppData\Local\Programs\Python\Python311\python.exe plot_chapter8_figures.py
```

> **Lưu ý về `plot_chapter8_figures.py`:** File này sử dụng trực tiếp các số liệu tổng hợp đối chiếu Web2–Web3 và chuỗi kết quả thực nghiệm các vòng `R4–R11` trên Base Sepolia để dựng biểu đồ; nếu bạn thay đổi bộ số liệu mô phỏng mới, cần cập nhật các mảng giá trị trong `plot_chapter8_figures.py` tương ứng.

---

## 5. Quy trình 3 — Vận hành hệ thống Web3 DApp On-chain (`Dapp/`)

Hệ thống DApp đã được triển khai sẵn trên **Base Sepolia Testnet** (`deployments/base_sepolia.json`):
- **Chain ID:** `84532` (`https://sepolia.base.org`)
- **MockUSDC:** `0xCF2bb46D7167D92e70230B57e232Cf5ae75530B6`
- **HawkDoveArena:** `0x31A0e2a86445a98DBFD05cE8393d16518C87dd96`

### Bước 3.1: Kiểm tra biến môi trường (chỉ bắt buộc khi tự Deploy lại hoặc chạy Bot)
Trong `Dapp/`, tạo/kiểm tra tệp `.env` dựa trên `.env.example`:
```env
SEPOLIA_RPC_URL=https://ethereum-sepolia-rpc.publicnode.com
BASE_SEPOLIA_RPC_URL=https://sepolia.base.org
PRIVATE_KEY=0xYOUR_TESTNET_PRIVATE_KEY
ETHERSCAN_API_KEY=YOUR_ETHERSCAN_API_KEY
BASESCAN_API_KEY=YOUR_BASESCAN_API_KEY
```

### Bước 3.2: Biên dịch, kiểm thử & triển khai lại Smart Contract (Tùy chọn)
```powershell
cd "c:\PTIT - Năm 4\Tiền số bitcoin\Code BTL - Vũ Tuấn Minh B23DCTC070\Chương 8\Dapp"

# Nếu chưa có node_modules thì chạy: npm install
npm run compile
npm test

# (Tùy chọn) Deploy lại lên Base Sepolia nếu cần tạo đấu trường mới:
# npm run deploy:base-sepolia
```
*(Nếu dùng Foundry có thể chạy `forge test` trực tiếp trong `Dapp/`).*

### Bước 3.3: Chạy Bot Service tự động 8 ô (Mở 1 terminal riêng)
Bot sẽ tự quản lý 8 ví bot (địa chỉ trong `bot_wallets.json`), tự nạp gas ETH/mUSDC từ ví deployer trong `.env`, chừa **Slot #0** cho người chơi thật trên trình duyệt và tự thực hiện Commit–Reveal mỗi vòng đấu:
```powershell
cd "c:\PTIT - Năm 4\Tiền số bitcoin\Code BTL - Vũ Tuấn Minh B23DCTC070\Chương 8\Dapp\bot_service"
C:\Users\PC\AppData\Local\Programs\Python\Python311\python.exe bot_runner.py
```

### Bước 3.4: Khởi chạy giao diện Frontend Next.js (Mở 1 terminal riêng)
```powershell
cd "c:\PTIT - Năm 4\Tiền số bitcoin\Code BTL - Vũ Tuấn Minh B23DCTC070\Chương 8\Dapp\frontend"

# Nếu chưa cài packages: npm install
npm run dev
```
Sau đó mở trình duyệt tại **`http://localhost:3000`**, kết nối ví **MetaMask** chuyển sang mạng **Base Sepolia (84532)** để tham gia đặt cược Commit–Reveal trực tiếp trên lưới `3 × 3`.

*(Lưu ý: Nếu bạn vừa deploy lại contract ở Bước 3.2, hãy cập nhật `NEXT_PUBLIC_MOCK_USDC_ADDRESS` / `NEXT_PUBLIC_ARENA_ADDRESS` trong `.env.local` của `frontend/` hoặc sửa trực tiếp trong `Dapp/frontend/src/lib/contracts.ts` và `Dapp/bot_service/bot_runner.py`).*

---

## 6. Xử lý sự cố thường gặp

- **Lỗi `requests.exceptions.ConnectionError` / `SSLError` khi chạy `etl_dex_defillama_v2.py`:** Mất kết nối Internet hoặc API DefiLlama bị giới hạn tạm thời; có thể dùng lại ngay tệp `Data_DEX_Independent_VC.xlsx` đã có sẵn để chạy `run_mesa_dex.py`.
- **Lỗi `ImportError: DLL load failed while importing _pcg64`:** Đang dùng Python 3.14; hãy đổi sang Python 3.11 (`C:\Users\PC\AppData\Local\Programs\Python\Python311\python.exe`).
- **Bot báo lỗi thiếu `PRIVATE_KEY` hoặc không đủ gas Base Sepolia ETH:** Kiểm tra biến `PRIVATE_KEY` trong `Dapp/.env` và đảm bảo ví deployer có đủ ETH testnet trên Base Sepolia để bơm gas cho 8 ví bot.
