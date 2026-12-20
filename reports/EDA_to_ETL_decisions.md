# Tổng kết EDA chuyển sang ETL

Issue Log có **45 phát hiện**; **1 nhóm issue** dẫn tới reject. Số dòng bị reject thực tế: **261,831**.
Mỗi dòng trong `reports/etl_issue_log.csv` ghi evidence, mức độ, nguyên nhân/ngữ cảnh, quyết định, hành động ETL và vị trí đầu ra.

## Chính sách xử lý

| Phát hiện | Quyết định ETL | Đầu ra |
|---|---|---|
| Missing ở comment/status-dependent | Giữ null; không điền giả; diễn giải theo nghiệp vụ | `data/clean/`, `missing_values.csv` |
| Trùng toàn dòng / trùng PK | Reject bản sao; lưu reason và lineage | `data/rejected/rejected_records.*` |
| Vi phạm FK, format, miền giá trị, timestamp | Giữ và flag; không tự sửa/mapping không có căn cứ | Issue Log và quality reports |
| Outlier/anomaly | Giữ; chỉ gắn cờ chờ xem xét | `anomaly_records.csv` |
| Payment reconciliation lệch | Giữ chênh lệch thành measure; không ép bằng nhau | `fact_orders.payment_reconciliation_diff` |

## Chi tiết phát hiện

| ID | Mức | Bảng/trường | Bằng chứng | Quyết định | Hành động ETL |
|---|---|---|---:|---|---|
| ISS-001 | info | `olist_customers_dataset.customer_unique_id` | 3,345 (3.364%) | Không gộp; dùng customer_unique_id làm grain phân tích khách hàng. | Giữ các customer_id riêng biệt |
| ISS-002 | info | `olist_order_reviews_dataset.review_comment_message` | 58,247 (58.703%) | Giữ null; không điền nội dung giả | Không impute |
| ISS-003 | info | `olist_order_reviews_dataset.review_comment_title` | 87,656 (88.341%) | Giữ null; không điền nội dung giả | Không impute |
| ISS-004 | medium | `olist_geolocation_dataset.all business columns` | 261,831 (26.179%) | Reject bản sao sau lần xuất hiện đầu; giữ dòng rejected để audit. | drop_duplicates toàn dòng; lưu _source_file/_source_row |
| ISS-005 | review | `olist_orders_dataset.order_approved_at` | 160 (0.161%) | Giữ null và đối chiếu trạng thái | Không impute; dùng crosstab |
| ISS-006 | review | `olist_orders_dataset.order_delivered_carrier_date` | 1,783 (1.793%) | Giữ null và đối chiếu trạng thái | Không impute; dùng crosstab |
| ISS-007 | review | `olist_orders_dataset.order_delivered_customer_date` | 2,965 (2.982%) | Giữ null và đối chiếu trạng thái | Không impute; dùng crosstab |
| ISS-008 | review | `olist_products_dataset.product_category_name` | 610 (1.851%) | Giữ sản phẩm; không loại vì thiếu mô tả | Giữ null; category unknown khi phân tích |
| ISS-009 | review | `olist_products_dataset.product_description_lenght` | 610 (1.851%) | Giữ sản phẩm; không loại vì thiếu mô tả | Giữ null; category unknown khi phân tích |
| ISS-010 | review | `olist_products_dataset.product_height_cm` | 2 (0.006%) | Giữ null và theo dõi | Không impute tự động |
| ISS-011 | review | `olist_products_dataset.product_length_cm` | 2 (0.006%) | Giữ null và theo dõi | Không impute tự động |
| ISS-012 | review | `olist_products_dataset.product_name_lenght` | 610 (1.851%) | Giữ sản phẩm; không loại vì thiếu mô tả | Giữ null; category unknown khi phân tích |
| ISS-013 | review | `olist_products_dataset.product_photos_qty` | 610 (1.851%) | Giữ sản phẩm; không loại vì thiếu mô tả | Giữ null; category unknown khi phân tích |
| ISS-014 | review | `olist_products_dataset.product_weight_g` | 2 (0.006%) | Giữ null và theo dõi | Không impute tự động |
| ISS-015 | review | `olist_products_dataset.product_width_cm` | 2 (0.006%) | Giữ null và theo dõi | Không impute tự động |
| ISS-016 | review | `olist_geolocation_dataset.geolocation_lat` | 168,240 (16.821%) | Giữ dòng; chỉ gắn cờ để analyst kiểm tra. | reports/tables/outlier_report.csv; business_anomaly_report.csv; anomaly_records.csv |
| ISS-017 | review | `olist_geolocation_dataset.geolocation_lng` | 42,348 (4.234%) | Giữ dòng; chỉ gắn cờ để analyst kiểm tra. | reports/tables/outlier_report.csv; business_anomaly_report.csv; anomaly_records.csv |
| ISS-018 | review | `olist_order_items_dataset.freight > 3x price` | 146 (0.130%) | Giữ dòng; chỉ gắn cờ để analyst kiểm tra. | reports/tables/outlier_report.csv; business_anomaly_report.csv; anomaly_records.csv |
| ISS-019 | review | `olist_order_items_dataset.freight_value` | 12,134 (10.771%) | Giữ dòng; chỉ gắn cờ để analyst kiểm tra. | reports/tables/outlier_report.csv; business_anomaly_report.csv; anomaly_records.csv |
| ISS-020 | review | `olist_order_items_dataset.order has >= 20 items` | 3 (0.003%) | Giữ dòng; chỉ gắn cờ để analyst kiểm tra. | reports/tables/outlier_report.csv; business_anomaly_report.csv; anomaly_records.csv |
| ISS-021 | review | `olist_order_items_dataset.order_item_id` | 13,984 (12.414%) | Giữ dòng; chỉ gắn cờ để analyst kiểm tra. | reports/tables/outlier_report.csv; business_anomaly_report.csv; anomaly_records.csv |
| ISS-022 | review | `olist_order_items_dataset.price` | 8,427 (7.481%) | Giữ dòng; chỉ gắn cờ để analyst kiểm tra. | reports/tables/outlier_report.csv; business_anomaly_report.csv; anomaly_records.csv |
| ISS-023 | review | `olist_order_items_dataset + products.price,freight_value,product_weight_g,volume_cm3` | 11,613 (11.613%) | Giữ dòng; chỉ gắn cờ để analyst kiểm tra. | reports/tables/outlier_report.csv; business_anomaly_report.csv; anomaly_records.csv |
| ISS-024 | review | `olist_order_payments_dataset.payment_installments` | 6,313 (6.077%) | Giữ dòng; chỉ gắn cờ để analyst kiểm tra. | reports/tables/outlier_report.csv; business_anomaly_report.csv; anomaly_records.csv |
| ISS-025 | review | `olist_order_payments_dataset.payment_sequential` | 4,526 (4.357%) | Giữ dòng; chỉ gắn cờ để analyst kiểm tra. | reports/tables/outlier_report.csv; business_anomaly_report.csv; anomaly_records.csv |
| ISS-026 | review | `olist_order_payments_dataset.payment_value` | 7,981 (7.683%) | Giữ dòng; chỉ gắn cờ để analyst kiểm tra. | reports/tables/outlier_report.csv; business_anomaly_report.csv; anomaly_records.csv |
| ISS-027 | review | `olist_order_reviews_dataset.review_score` | 14,575 (14.689%) | Giữ dòng; chỉ gắn cờ để analyst kiểm tra. | reports/tables/outlier_report.csv; business_anomaly_report.csv; anomaly_records.csv |
| ISS-028 | review | `olist_orders_dataset.daily order volume robust z > 3.5` | 2 (0.316%) | Giữ dòng; chỉ gắn cờ để analyst kiểm tra. | reports/tables/outlier_report.csv; business_anomaly_report.csv; anomaly_records.csv |
| ISS-029 | review | `olist_orders_dataset.delivery duration < 0 or > 200 days` | 2 (0.002%) | Giữ dòng; chỉ gắn cờ để analyst kiểm tra. | reports/tables/outlier_report.csv; business_anomaly_report.csv; anomaly_records.csv |
| ISS-030 | review | `olist_products_dataset.product_description_lenght` | 2,078 (6.425%) | Giữ dòng; chỉ gắn cờ để analyst kiểm tra. | reports/tables/outlier_report.csv; business_anomaly_report.csv; anomaly_records.csv |
| ISS-031 | review | `olist_products_dataset.product_height_cm` | 1,892 (5.742%) | Giữ dòng; chỉ gắn cờ để analyst kiểm tra. | reports/tables/outlier_report.csv; business_anomaly_report.csv; anomaly_records.csv |
| ISS-032 | review | `olist_products_dataset.product_length_cm` | 1,380 (4.188%) | Giữ dòng; chỉ gắn cờ để analyst kiểm tra. | reports/tables/outlier_report.csv; business_anomaly_report.csv; anomaly_records.csv |
| ISS-033 | review | `olist_products_dataset.product_name_lenght` | 290 (0.897%) | Giữ dòng; chỉ gắn cờ để analyst kiểm tra. | reports/tables/outlier_report.csv; business_anomaly_report.csv; anomaly_records.csv |
| ISS-034 | review | `olist_products_dataset.product_photos_qty` | 849 (2.625%) | Giữ dòng; chỉ gắn cờ để analyst kiểm tra. | reports/tables/outlier_report.csv; business_anomaly_report.csv; anomaly_records.csv |
| ISS-035 | review | `olist_products_dataset.product_weight_g` | 4,551 (13.812%) | Giữ dòng; chỉ gắn cờ để analyst kiểm tra. | reports/tables/outlier_report.csv; business_anomaly_report.csv; anomaly_records.csv |
| ISS-036 | review | `olist_products_dataset.product_width_cm` | 912 (2.768%) | Giữ dòng; chỉ gắn cờ để analyst kiểm tra. | reports/tables/outlier_report.csv; business_anomaly_report.csv; anomaly_records.csv |
| ISS-037 | warning | `olist_geolocation_dataset.geolocation_lat/geolocation_lng` | 42 (0.004%) | Chỉ flag; bounding box gần đúng không đủ căn cứ reject. | Giữ tọa độ để rà soát địa lý. |
| ISS-038 | warning | `olist_order_payments_dataset.payment_installments` | 2 (0.002%) | Flag vi phạm; không tự xóa giao dịch. | Giữ dòng và ghi quality report. |
| ISS-039 | warning | `olist_order_payments_dataset.payment_type` | 3 (0.003%) | Flag vi phạm; không tự xóa giao dịch. | Giữ dòng và ghi quality report. |
| ISS-040 | warning | `olist_orders_dataset.order_delivered_carrier_date` | 1,359 (1.367%) | Flag thứ tự timestamp bất thường. | Parse ngày; không tự hoán đổi mốc. |
| ISS-041 | warning | `olist_orders_dataset.order_delivered_customer_date` | 23 (0.023%) | Flag thứ tự timestamp bất thường. | Parse ngày; không tự hoán đổi mốc. |
| ISS-042 | warning | `olist_orders_dataset.order_delivered_customer_date` | 8 (0.008%) | Không điền ngày giao giả. | Giữ null; phân loại theo order_status. |
| ISS-043 | warning | `olist_orders_dataset.order_delivered_customer_date` | 6 (0.006%) | Flag status/timestamp bất thường; giữ nguồn. | Không tự đổi status hoặc xóa ngày. |
| ISS-044 | warning | `olist_products_dataset.product_weight_g` | 4 (0.012%) | Flag vi phạm; không tự xóa giao dịch. | Giữ dòng và ghi quality report. |
| ISS-045 | warning | `orders.payment_value vs price+freight` | 249 (0.250%) | Không ép tổng payment bằng item + freight. | Giữ payment_reconciliation_diff; flag lệch > 1 BRL. |

## Nguyên tắc chuyển đổi

- `data/raw/` luôn read-only; record có `_source_file` và `_source_row` để truy vết.
- Chỉ lỗi cấu trúc khóa và duplicate theo grain cấu hình bị reject tự động.
- Missing hợp lệ, orphan, anomaly và outlier không bị xóa/impute tự động.
- Rule và quyết định xử lý được cấu hình/ghi log để có thể rà soát lại.
