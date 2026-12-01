*======================================================================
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
