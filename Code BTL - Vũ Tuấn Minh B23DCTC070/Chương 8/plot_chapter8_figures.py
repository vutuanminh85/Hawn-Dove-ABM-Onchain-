import numpy as np
import matplotlib.pyplot as plt

plt.rcParams["font.sans-serif"] = "DejaVu Sans"
plt.rcParams["axes.unicode_minus"] = False

# ==============================================================================
# BIỂU ĐỒ 8.1: SO SÁNH DỊCH CHUYỂN CÂN BẰNG CHIẾN LƯỢC (WEB2 OLIST VS WEB3 DEX)
# ==============================================================================
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.8), dpi=300)

# Panel A: Tỷ lệ Diều hâu (%)
categories = ["Web2 Retail\n(Olist, C/V = 2.63x)", "Web3 DeFi\n(DEX, C/V = 6.51x)"]
p_star_vals = [38.00, 15.36]
p_mesa_vals = [49.86, 33.15]
p_obs_vals = [38.00, 45.00]

x = np.arange(len(categories))
width = 0.25

rects1 = ax1.bar(x - width, p_star_vals, width, label="Cân bằng lý thuyết p* = V/C", color="#2b5c8f")
rects2 = ax1.bar(x, p_mesa_vals, width, label="Cân bằng không gian Mesa (λ = 0.50)", color="#d95f02")
rects3 = ax1.bar(x + width, p_obs_vals, width, label="Tỷ lệ quan sát thực tế (p_obs)", color="#7570b3")

ax1.set_ylabel("Tỷ lệ chiến lược Diều hâu (%)")
ax1.set_title("A. Dịch chuyển tỷ lệ Diều hâu: Lý thuyết vs. Thực nghiệm")
ax1.set_xticks(x)
ax1.set_xticklabels(categories)
ax1.set_ylim(0, 62)
ax1.grid(axis="y", linestyle="--", alpha=0.4)
ax1.legend(loc="upper right", fontsize=8.5)

for rects in (rects1, rects2, rects3):
    for r in rects:
        h = r.get_height()
        ax1.annotate(f"{h:.2f}%", xy=(r.get_x() + r.get_width() / 2, h),
                     xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=8.5, fontweight="bold")

# Panel B: Tổn thất phúc lợi toàn ngành (%)
welfare_labels = ["Web2 Olist\n(λ = 0.50)", "Web3 DEX\n(λ = 0.50)", "Web3 DEX\n(λ = 1.00)"]
welfare_vals = [62.69, 88.60, 116.88]
colors_b = ["#4daf4a", "#ff7f00", "#e41a1c"]

bars_b = ax2.bar(welfare_labels, welfare_vals, width=0.48, color=colors_b)
ax2.axhline(100, color="black", linestyle=":", linewidth=1.2, label="Ngưỡng triệt tiêu 100% thặng dư")
ax2.set_ylabel("Tỷ lệ tổn thất phúc lợi (%)")
ax2.set_title("B. Mức độ bào mòn phúc lợi ngành theo tốc độ học")
ax2.set_ylim(0, 135)
ax2.grid(axis="y", linestyle="--", alpha=0.4)
ax2.legend(loc="upper left", fontsize=8.5)

for b in bars_b:
    h = b.get_height()
    ax2.annotate(f"{h:.2f}%", xy=(b.get_x() + b.get_width() / 2, h),
                 xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=9, fontweight="bold")

plt.tight_layout()
plt.savefig("Hinh_8_1_Doi_chieu_Web2_Web3.png", dpi=300)
plt.close()

# ==============================================================================
# BIỂU ĐỒ 8.2: CẠM BẪY PHẢN ỨNG TỨC THỜI (λ = 1.00) & PHÂN TẦNG PHÁ SẢN DEX
# ==============================================================================
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.8), dpi=300)

# Panel A: Phân tầng phá sản trên DEX (Baseline vs Fast-Learning)
tiers = ["Nhóm Nhỏ\n(Small_Bottom25)", "Nhóm Vừa\n(Mid_50)", "Nhóm Lớn\n(Large_Top25)"]
b_lam05 = [1.50, 0.67, 0.00]
b_lam10 = [70.73, 24.33, 0.57]

x_t = np.arange(len(tiers))
w_t = 0.34

r_05 = ax1.bar(x_t - w_t / 2, b_lam05, w_t, label="DEX Baseline (λ = 0.50 | Tổng: 2.17)", color="#377eb8")
r_10 = ax1.bar(x_t + w_t / 2, b_lam10, w_t, label="DEX Fast-Learning (λ = 1.00 | Tổng: 95.63)", color="#e41a1c")

ax1.set_ylabel("Số vụ phá sản trung bình / lần chạy")
ax1.set_title("A. Bùng nổ phá sản phân tầng trên DEX khi λ = 1.00")
ax1.set_xticks(x_t)
ax1.set_xticklabels(tiers)
ax1.set_ylim(0, 82)
ax1.grid(axis="y", linestyle="--", alpha=0.4)
ax1.legend(loc="upper right", fontsize=8.5)

for rects in (r_05, r_10):
    for r in rects:
        h = r.get_height()
        ax1.annotate(f"{h:.2f}", xy=(r.get_x() + r.get_width() / 2, h),
                     xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=8.5, fontweight="bold")

# Panel B: Biến động tỷ lệ Diều hâu thực nghiệm On-chain trên Base Sepolia (Vòng 4 - 11)
rounds = ["R4\n(9 ô)", "R5\n(8 ô)", "R6\n(8 ô)", "R7\n(8 ô)", "R8\n(8 ô)", "R9\n(8 ô)", "R10\n(8 ô)", "R11\n(8 ô)"]
hawk_pct_onchain = [4/9*100, 2/8*100, 5/8*100, 2/8*100, 5/8*100, 4/8*100, 2/8*100, 6/8*100]

ax2.plot(rounds, hawk_pct_onchain, marker="o", linewidth=2.2, color="#1b9e77", label="Tỷ lệ Diều hâu On-chain (Base Sepolia)")
ax2.axhline(45.00, color="#7570b3", linestyle="--", linewidth=1.2, label="Thực tế DefiLlama (45.00%)")
ax2.axhline(33.15, color="#d95f02", linestyle="-.", linewidth=1.2, label="Cân bằng Mesa λ=0.50 (33.15%)")
ax2.axhline(15.36, color="#2b5c8f", linestyle=":", linewidth=1.2, label="Lý thuyết p* = V/C (15.36%)")

ax2.set_ylabel("Tỷ lệ Diều hâu (%)")
ax2.set_title("B. Quỹ đạo chiến lược thực nghiệm trên DApp Base Sepolia")
ax2.set_ylim(0, 88)
ax2.grid(True, linestyle="--", alpha=0.4)
ax2.legend(loc="upper left", fontsize=8)

plt.tight_layout()
plt.savefig("Hinh_8_2_Sup_do_va_Onchain_Base_Sepolia.png", dpi=300)
plt.close()

print("Đã xuất xong 2 biểu đồ: Hinh_8_1_Doi_chieu_Web2_Web3.png và Hinh_8_2_Sup_do_va_Onchain_Base_Sepolia.png")