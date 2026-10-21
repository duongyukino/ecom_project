# Tóm tắt EDA và ETL — Olist

- Số file CSV: **9**
- Tổng số dòng nguồn: **1,550,922**
- Tổng số ô null: **153,259**
- Vi phạm rule được ghi nhận: **1,696** (một dòng có thể vi phạm nhiều rule)
- Dòng trùng chính xác được loại khỏi clean: **261,831**

## Quyết định xử lý

- Missing values: giữ nguyên null, không điền giá trị giả. Thiếu dữ liệu được phản ánh ở profile và xử lý tùy mục đích phân tích.
- Duplicates: chỉ loại các dòng trùng toàn bộ cột; các khóa có nhiều bản ghi hợp lệ (review, payment, item) không bị xóa theo khóa.
- Datatype: ID và zip prefix là chuỗi; timestamp chuyển sang datetime; số tiền/số lượng giữ kiểu số.
- Invalid/outlier: ghi nhận trong business_rules_result.csv/outlier_report.csv; không xóa giao dịch hợp lệ có đuôi phân phối dài.
- Standardization: trim khoảng trắng; city/category/payment/status viết thường; state viết hoa; category được bổ sung nhãn tiếng Anh nếu mapping có sẵn.
- Load: Parquet curated trong data/clean và DuckDB tại data/olist_dwh.duckdb; báo cáo EDA trong reports/tables; hình trong reports/figures.

## Các giới hạn cần lưu ý

- Geolocation có nhiều tọa độ cho cùng zip prefix; không ép thành một tọa độ duy nhất.
- So sánh tổng thanh toán với tổng item + freight có thể lệch do voucher, hoàn tiền, nhiều lần thanh toán và đặc tính dữ liệu nguồn.
- Cramer's V chỉ đo liên hệ giữa biến phân loại; correlation dimension–fact với dimension danh nghĩa được trình bày bằng bảng tổng hợp theo nhóm, không mã hóa tùy tiện.

## File báo cáo

Xem `reports/tables/` để đọc các bảng profile, missing, duplicate, rule, outlier, Pareto, correlation và ETL log. Báo cáo Before–After sau lần chạy kế tiếp được ghi tại `reports/before_after_report.csv`.
