# Brazilian E-Commerce (Olist): EDA + ETL

Project phân tích và xử lý 9 CSV Olist. File trong `data/raw/` chỉ đọc; ETL chỉ ghi vào staging, clean/rejected, DuckDB và reports.

## Cấu trúc

```text
ecommerce_project/
├── README.md
├── requirements.txt
├── main.py
├── config/rules.yaml
├── data/
│   ├── raw/                 # CSV nguồn, read-only
│   ├── staging/             # Parquet sau Extract
│   ├── clean/               # Parquet sau Clean/Standardize
│   ├── rejected/            # Parquet bị loại, có rule_id/reason/lineage
│   └── olist_dwh.duckdb    # DWH cục bộ DuckDB
├── notebooks/               # EDA theo chủ đề và tổng kết
├── src/
│   ├── config.py            # đường dẫn và đọc cấu hình
│   ├── extract.py
│   ├── profile.py           # profiling, EDA, Issue Log
│   ├── validate.py
│   ├── clean.py
│   ├── standardize.py
│   ├── load.py              # Parquet + DuckDB + audit log
│   └── utils.py
├── sql/
│   ├── schema.sql
│   ├── quality_checks.sql
│   └── analytics.sql
├── docs/
│   ├── Issue_Log.xlsx
│   ├── Data_Dictionary.xlsx
│   ├── Business_Rules.xlsx
│   └── diagrams/
├── powerbi/                 # chỗ lưu dashboard .pbix khi hoàn thiện
└── reports/
    ├── tables/
    ├── figures/
    └── before_after_report.csv
```

## Cài đặt và chạy

```bash
python -m pip install -r requirements.txt
python main.py
```

Pipeline chạy Extract → Validate → Clean → Standardize → Load → EDA/Issue Log. Parquet được lưu ở `data/staging/`, `data/clean/`, `data/rejected/`; database DuckDB nằm ở `data/olist_dwh.duckdb`. Có thể truy vấn database bằng DuckDB CLI hoặc Python. SQL mẫu trong `sql/`.

Validate dừng pipeline nếu thiếu cột bắt buộc trong schema. Lỗi khóa theo từng dòng và duplicate được cách ly, giữ `rule_id`, `reason`, `reject_reason`, `_source_file` và `_source_row`. Báo cáo `reports/rejected_schema.csv` mô tả schema của quarantine; `reports/tables/rejected_summary.csv` đếm bản ghi theo bảng và rule. Đối soát tiền được tính ở cấp đơn hàng theo centavo trước khi áp dụng ngưỡng cảnh báo 1 BRL; chênh lệch được giữ để điều tra, không tự sửa hoặc loại.

## Đầu ra chính

- `reports/profiling.html`, `reports/EDA_summary.md`, `reports/EDA_to_ETL_decisions.md`.
- `reports/etl_issue_log.csv` và `docs/Issue_Log.xlsx`.
- `docs/Data_Dictionary.xlsx`, `docs/Business_Rules.xlsx`.
- `reports/tables/`: profiling, missing, duplicate, business rules, anomalies, Pareto, correlation và extract log; `reports/before_after_report.csv` là bảng Before–After.
- `reports/figures/`: biểu đồ EDA.
- DuckDB có các bảng nguồn đã chuẩn hóa, `dim_customer`, `dim_seller`, `dim_product`, `dim_date`, `fact_orders_star`, `fact_order_items_star` và `etl_audit_log`.
- `powerbi/README.md`, `powerbi/measures.dax` và `sql/powerbi_views.sql` là bộ hướng dẫn dựng dashboard; file `powerbi/ecommerce_dashboard.pbix` cần được lưu sau khi tạo trong Power BI.

## Chính sách dữ liệu

- Không sửa CSV gốc; mỗi bản ghi staging giữ `_source_file` và `_source_row` để truy vết.
- Exact duplicate và lỗi PK cấu trúc được đưa vào rejected; missing hợp lệ, orphan và outlier không tự động bị xóa.
- Giá trị ngoài business rules được báo cáo/gắn cờ theo quyết định trong Issue Log; không tự sửa khi chưa có quy tắc có căn cứ.
