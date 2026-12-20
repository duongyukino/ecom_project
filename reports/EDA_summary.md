# EDA Summary — Olist

- Số bảng nguồn: **9**; tổng dòng trước ETL: **1,550,922**.
- Số cột có missing: **13**; thiếu được phân loại theo status/optional/clustered/needs review.
- Số dòng reject: **261,831**; xem `data/rejected/` và `reports/etl_issue_log.csv`.
- Raw giữ nguyên; chỉ exact duplicate và lỗi khóa chính cấu trúc bị reject. Business outlier được flag, không xóa tự động.

## Pareto doanh thu

- **category**: 24.32% entities đầu tiên tạo 80% doanh thu (top entity: `health_beauty`, share 9.26%).
- **category_group**: 41.67% entities đầu tiên tạo 80% doanh thu (top entity: `Nhà cửa & Đời sống`, share 27.39%).
- **seller**: 17.58% entities đầu tiên tạo 80% doanh thu (top entity: `4869f7a5dfa277a7dca6462dcf3b52b2`, share 1.69%).
- **customer**: 44.89% entities đầu tiên tạo 80% doanh thu (top entity: `0a0a92112bd4c708ca5fde585afaa872`, share 0.10%).
- **state**: 25.93% entities đầu tiên tạo 80% doanh thu (top entity: `SP`, share 38.28%).

## Correlation / inference

- Biến phân loại được so sánh bằng Cramer's V; biến chiều với measure số dùng Kruskal-Wallis và eta-squared xấp xỉ.
- Kết quả là liên hệ thống kê, không khẳng định quan hệ nhân quả. Dùng p-value cùng effect size và kích thước mẫu.

## Hạn chế diễn giải

- Null trong review comment và ngày giao phụ thuộc trạng thái không đồng nghĩa lỗi dữ liệu.
- IQR/Isolation Forest chỉ gắn cờ; các giá trị doanh thu/phí lệch phải được kiểm tra ngữ cảnh nghiệp vụ.
- Bounding box địa lý là quy tắc gần đúng, có thể gắn cờ điểm biên ngoài Brazil.

## Báo cáo

Các bảng CSV nằm trong `reports/tables/`; hình trong `reports/figures/`; profiling HTML là `reports/profiling.html`.
Issue Log và quyết định ETL: `reports/etl_issue_log.csv` và `reports/EDA_to_ETL_decisions.md`.