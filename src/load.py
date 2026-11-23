from __future__ import annotations

import json
import platform
import time
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

from src.config import CLEAN_DIR, FIGURES_DIR, REJECTED_DIR, REPORT_DIR, TABLES_DIR
from src.utils import write_table

# Đặt chuỗi kết nối PostgreSQL tại đây (cục bộ MacBook hoặc Cloud Neon/Supabase)
DEFAULT_DB_URL = "postgresql+psycopg2://havanduong@localhost:5432/postgres"

STAGING_TABLES = [
    "olist_customers_dataset",
    "olist_sellers_dataset",
    "olist_products_dataset",
    "product_category_name_translation",
    "olist_geolocation_dataset",
    "olist_orders_dataset",
    "olist_order_items_dataset",
    "olist_order_payments_dataset",
    "olist_order_reviews_dataset",
]

DW_LOAD_ORDER = [
    "dim_date",
    "dim_geolocation",
    "dim_customer",
    "dim_seller",
    "dim_product",
    "fact_orders",
    "fact_order_items",
]

DW_CONSTRAINTS_SQL = """
ALTER TABLE dw.dim_date ADD PRIMARY KEY (date_key);
ALTER TABLE dw.dim_geolocation ADD PRIMARY KEY (zip_code_prefix);
ALTER TABLE dw.dim_customer ADD PRIMARY KEY (customer_key);
ALTER TABLE dw.dim_seller ADD PRIMARY KEY (seller_key);
ALTER TABLE dw.dim_product ADD PRIMARY KEY (product_key);
ALTER TABLE dw.fact_orders ADD PRIMARY KEY (order_id);
ALTER TABLE dw.fact_order_items ADD PRIMARY KEY (order_id, order_item_id);

ALTER TABLE dw.fact_orders
    ADD CONSTRAINT fk_orders_customer FOREIGN KEY (customer_key) REFERENCES dw.dim_customer (customer_key),
    ADD CONSTRAINT fk_orders_date FOREIGN KEY (purchase_date_key) REFERENCES dw.dim_date (date_key);

ALTER TABLE dw.fact_order_items
    ADD CONSTRAINT fk_items_order FOREIGN KEY (order_id) REFERENCES dw.fact_orders (order_id),
    ADD CONSTRAINT fk_items_customer FOREIGN KEY (customer_key) REFERENCES dw.dim_customer (customer_key),
    ADD CONSTRAINT fk_items_seller FOREIGN KEY (seller_key) REFERENCES dw.dim_seller (seller_key),
    ADD CONSTRAINT fk_items_product FOREIGN KEY (product_key) REFERENCES dw.dim_product (product_key),
    ADD CONSTRAINT fk_items_date FOREIGN KEY (purchase_date_key) REFERENCES dw.dim_date (date_key);
"""


def load_outputs(
    cleaned: dict[str, pd.DataFrame],
    etl_log: pd.DataFrame,
    rejected: pd.DataFrame,
    started: float,
    db_url: str = DEFAULT_DB_URL,
) -> pd.DataFrame:
    root_dir = CLEAN_DIR.parent.parent
    staging_dir = root_dir / "data" / "staging"
    pbi_export_dir = root_dir / "powerbi" / "exports"

    for folder in [REPORT_DIR, TABLES_DIR, FIGURES_DIR, REJECTED_DIR, staging_dir, pbi_export_dir]:
        folder.mkdir(parents=True, exist_ok=True)

    # 1. Xuất 9 bảng nguồn ra data/staging/ và 7 bảng Star Schema ra powerbi/exports/
    for name, df in cleaned.items():
        target_dir = pbi_export_dir if name in DW_LOAD_ORDER else staging_dir
        path = write_table(df, target_dir, name)
        if name in set(etl_log.table):
            etl_log.loc[etl_log.table.eq(name), "clean_path"] = str(path.relative_to(root_dir))

    # 2. Kiểm tra và lưu dữ liệu bị cách ly (Rejected / Quarantine)
    required_reject_columns = {"reject_table", "rule_id", "reason", "_source_file", "_source_row"}
    missing_reject_columns = required_reject_columns - set(rejected.columns)
    if missing_reject_columns:
        raise ValueError(f"Rejected output thiếu cột bắt buộc: {sorted(missing_reject_columns)}")

    rejected_path = write_table(rejected, REJECTED_DIR, "rejected_records")
    rejected_schema = pd.DataFrame({
        "column_name": rejected.columns,
        "dtype": [str(rejected[column].dtype) for column in rejected.columns],
        "null_count": [int(rejected[column].isna().sum()) for column in rejected.columns],
        "null_pct": [round(100 * rejected[column].isna().mean(), 4) if len(rejected) else 0.0 for column in rejected.columns],
    })
    rejected_schema.to_csv(REPORT_DIR / "rejected_schema.csv", index=False)

    if len(rejected):
        rejected_summary = (
            rejected.groupby(["reject_table", "rule_id"], dropna=False)
            .size()
            .rename("rows")
            .reset_index()
            .sort_values("rows", ascending=False)
        )
    else:
        rejected_summary = pd.DataFrame(columns=["reject_table", "rule_id", "rows"])
    rejected_summary.to_csv(TABLES_DIR / "rejected_summary.csv", index=False)

    # 3. Nạp dữ liệu vào PostgreSQL (thay thế hoàn toàn DuckDB)
    engine = create_engine(db_url)
    with engine.begin() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS staging;"))
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS dw;"))
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS mart;"))

        # Xóa bảng Star Schema cũ theo thứ tự Fact -> Dimension để tránh vướng khóa ngoại
        for tbl in reversed(DW_LOAD_ORDER):
            conn.execute(text(f"DROP TABLE IF EXISTS dw.{tbl} CASCADE;"))

        # Nạp 9 bảng nguồn vào schema staging
        for tbl in STAGING_TABLES:
            if tbl in cleaned:
                cleaned[tbl].to_sql(
                    name=tbl,
                    con=conn,
                    schema="staging",
                    if_exists="replace",
                    index=False,
                    method="multi",
                    chunksize=5000,
                )

        # Nạp 7 bảng Star Schema vào schema dw (Dimension trước, Fact sau)
        for tbl in DW_LOAD_ORDER:
            if tbl in cleaned:
                cleaned[tbl].to_sql(
                    name=tbl,
                    con=conn,
                    schema="dw",
                    if_exists="replace",
                    index=False,
                    method="multi",
                    chunksize=5000,
                )

        # Gắn khóa chính và khóa ngoại để Power BI & DBeaver tự nhận diện quan hệ ERD
        for stmt in DW_CONSTRAINTS_SQL.strip().split(";"):
            if stmt.strip():
                conn.execute(text(stmt))

        # Lưu lịch sử chạy ETL vào bảng dw.etl_audit_log
        audit = etl_log.copy()
        if "batch_id" not in audit:
            audit["batch_id"] = str(started)
        audit["run_status"] = "success"
        audit.to_sql(
            name="etl_audit_log",
            con=conn,
            schema="dw",
            if_exists="append",
            index=False,
            method="multi",
        )

    # 4. Xuất báo cáo đối soát Before - After và Metadata
    etl_log.to_csv(TABLES_DIR / "before_after_etl.csv", index=False)
    etl_log.to_csv(REPORT_DIR / "before_after_report.csv", index=False)
    metadata = {
        "dataset": "Brazilian E-Commerce Public Dataset by Olist",
        "staging_tables_loaded": [t for t in STAGING_TABLES if t in cleaned],
        "dw_tables_loaded": [t for t in DW_LOAD_ORDER if t in cleaned],
        "staging_directory": str(staging_dir),
        "powerbi_export_directory": str(pbi_export_dir),
        "rejected_rows": len(rejected),
        "rejected_path": str(rejected_path.relative_to(root_dir)),
        "run_seconds_before_eda": round(time.time() - started, 2),
        "python": platform.python_version(),
        "pandas": pd.__version__,
        "warehouse_engine": "PostgreSQL",
    }
    (TABLES_DIR / "run_metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    return etl_log