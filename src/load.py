from __future__ import annotations

import json
import platform
import time
from pathlib import Path

import pandas as pd

from src.config import CLEAN_DIR, FIGURES_DIR, REJECTED_DIR, REPORT_DIR, TABLES_DIR
from src.utils import write_table

# Chuỗi kết nối MySQL mặc định (đổi mật khẩu hoặc truyền qua biến môi trường DB_URL)
DEFAULT_DB_URL = "mysql+pymysql://root:root@localhost:3306"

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

DIM_TABLES = [
    "dim_date",
    "dim_time",
    "dim_geography",
    "dim_customer",
    "dim_seller",
    "dim_product",
    "dim_order_status",
    "dim_payment_type",
    "dim_review_score",
]

FACT_TABLES = [
    "fact_order_items",
    "fact_order_fulfillment",
    "fact_payments",
    "fact_reviews",
]

DW_LOAD_ORDER = DIM_TABLES + FACT_TABLES

# Chuẩn Kimball 3rd Ed.: Đầy đủ PK & FK từ Fact -> Dimension, KHÔNG nối trực tiếp Fact -> Fact (p.97, p.222)
MYSQL_DDL_SQL = """-- =============================================================================
-- OLIST DATA WAREHOUSE DDL (MySQL 8.0+) — GALAXY SCHEMA (9 DIMENSION + 4 FACT)
-- Chuẩn Kimball 3rd Ed.: Surrogate Key số nguyên, Smart Date Key YYYYMMDD (+ -1),
-- Accumulating Snapshot (5 mốc date_key), KHÔNG nối trực tiếp Fact-to-Fact.
-- =============================================================================

CREATE DATABASE IF NOT EXISTS olist_staging CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS olist_dw      CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS olist_mart    CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

USE olist_dw;

SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS fact_reviews;
DROP TABLE IF EXISTS fact_payments;
DROP TABLE IF EXISTS fact_order_fulfillment;
DROP TABLE IF EXISTS fact_order_items;
DROP TABLE IF EXISTS dim_review_score;
DROP TABLE IF EXISTS dim_payment_type;
DROP TABLE IF EXISTS dim_order_status;
DROP TABLE IF EXISTS dim_product;
DROP TABLE IF EXISTS dim_seller;
DROP TABLE IF EXISTS dim_customer;
DROP TABLE IF EXISTS dim_geography;
DROP TABLE IF EXISTS dim_time;
DROP TABLE IF EXISTS dim_date;
SET FOREIGN_KEY_CHECKS = 1;

CREATE TABLE dim_date (
    date_key      INT PRIMARY KEY,
    full_date     DATE NULL,
    year          SMALLINT NOT NULL,
    quarter       TINYINT NOT NULL,
    quarter_name  VARCHAR(12) NOT NULL,
    month         TINYINT NOT NULL,
    month_name    VARCHAR(20) NOT NULL,
    `year_month`  VARCHAR(10) NOT NULL,
    week_of_year  TINYINT NOT NULL,
    day           TINYINT NOT NULL,
    day_of_week   TINYINT NOT NULL,
    day_name      VARCHAR(20) NOT NULL,
    is_weekend    TINYINT NOT NULL
);

CREATE TABLE dim_time (
    time_key      SMALLINT PRIMARY KEY,
    hour_24       SMALLINT NOT NULL,
    hour_label    VARCHAR(12) NOT NULL,
    time_slot     VARCHAR(30) NOT NULL,
    is_peak_hour  TINYINT NOT NULL,
    is_etl_window TINYINT NOT NULL
);

CREATE TABLE dim_geography (
    geo_key         INT PRIMARY KEY,
    zip_code_prefix VARCHAR(5) NOT NULL,
    latitude        DOUBLE NULL,
    longitude       DOUBLE NULL,
    city            VARCHAR(100) NULL,
    state           VARCHAR(5) NULL,
    country         VARCHAR(30) NOT NULL,
    region          VARCHAR(30) NOT NULL,
    INDEX idx_geo_zip (zip_code_prefix)
);

CREATE TABLE dim_customer (
    customer_key             INT PRIMARY KEY,
    customer_unique_id       VARCHAR(36) NOT NULL,
    customer_zip_code_prefix VARCHAR(5) NOT NULL,
    customer_city            VARCHAR(100) NULL,
    customer_state           VARCHAR(5) NULL,
    customer_region          VARCHAR(30) NULL,
    geo_key                  INT NOT NULL,
    first_order_month        VARCHAR(10) NULL,
    total_orders             SMALLINT NOT NULL,
    customer_type            VARCHAR(30) NOT NULL,
    INDEX idx_cust_uid (customer_unique_id),
    CONSTRAINT fk_cust_geo FOREIGN KEY (geo_key) REFERENCES dim_geography (geo_key)
);

CREATE TABLE dim_seller (
    seller_key             INT PRIMARY KEY,
    seller_id              VARCHAR(36) NOT NULL,
    seller_zip_code_prefix VARCHAR(5) NOT NULL,
    seller_city            VARCHAR(100) NULL,
    seller_state           VARCHAR(5) NULL,
    seller_total_revenue   DECIMAL(14, 2) NOT NULL,
    seller_abc_tier        VARCHAR(30) NOT NULL,
    seller_region          VARCHAR(30) NULL,
    geo_key                INT NOT NULL,
    INDEX idx_sell_id (seller_id),
    CONSTRAINT fk_sell_geo FOREIGN KEY (geo_key) REFERENCES dim_geography (geo_key)
);

CREATE TABLE dim_product (
    product_key                   INT PRIMARY KEY,
    product_id                    VARCHAR(36) NOT NULL,
    product_category_name         VARCHAR(100) NOT NULL,
    product_category_name_english VARCHAR(100) NOT NULL,
    product_name_length           INT NOT NULL,
    product_description_length    INT NOT NULL,
    product_photos_qty            INT NOT NULL,
    product_weight_g              DOUBLE NULL,
    product_length_cm             DOUBLE NULL,
    product_height_cm             DOUBLE NULL,
    product_width_cm              DOUBLE NULL,
    category_group                VARCHAR(50) NOT NULL,
    volume_cm3                    DOUBLE NULL,
    weight_band                   VARCHAR(30) NOT NULL,
    dq_invalid_weight             TINYINT NOT NULL,
    INDEX idx_prod_id (product_id)
);

CREATE TABLE dim_order_status (
    status_key          SMALLINT PRIMARY KEY,
    order_status        VARCHAR(30) NOT NULL,
    status_group        VARCHAR(30) NOT NULL,
    is_completed_status TINYINT NOT NULL
);

CREATE TABLE dim_payment_type (
    payment_type_key  SMALLINT PRIMARY KEY,
    payment_type      VARCHAR(30) NOT NULL,
    payment_group     VARCHAR(40) NOT NULL,
    allow_installment TINYINT NOT NULL
);

CREATE TABLE dim_review_score (
    review_score_key   SMALLINT PRIMARY KEY,
    review_score_value SMALLINT NOT NULL,
    score_label        VARCHAR(30) NOT NULL,
    sentiment_group    VARCHAR(30) NOT NULL
);

-- FACT 1: Transaction Fact (Grain: 1 dòng sản phẩm trong 1 đơn hàng)
CREATE TABLE fact_order_items (
    order_id          VARCHAR(36) NOT NULL,
    order_item_id     INT NOT NULL,
    purchase_date_key INT NOT NULL,
    purchase_time_key SMALLINT NOT NULL,
    customer_key      INT NOT NULL,
    customer_geo_key  INT NOT NULL,
    seller_key        INT NOT NULL,
    seller_geo_key    INT NOT NULL,
    product_key       INT NOT NULL,
    status_key        SMALLINT NOT NULL,
    item_qty          TINYINT NOT NULL,
    price             DECIMAL(12, 2) NOT NULL,
    freight_value     DECIMAL(12, 2) NOT NULL,
    total_item_value  DECIMAL(12, 2) NOT NULL,
    freight_ratio     DECIMAL(6, 4) NOT NULL,
    distance_km       DOUBLE NULL,
    is_same_state     TINYINT NOT NULL,
    is_seller_late    TINYINT NOT NULL,
    PRIMARY KEY (order_id, order_item_id),
    CONSTRAINT fk_fi_date     FOREIGN KEY (purchase_date_key) REFERENCES dim_date (date_key),
    CONSTRAINT fk_fi_time     FOREIGN KEY (purchase_time_key) REFERENCES dim_time (time_key),
    CONSTRAINT fk_fi_cust     FOREIGN KEY (customer_key)      REFERENCES dim_customer (customer_key),
    CONSTRAINT fk_fi_cgeo     FOREIGN KEY (customer_geo_key)  REFERENCES dim_geography (geo_key),
    CONSTRAINT fk_fi_sell     FOREIGN KEY (seller_key)        REFERENCES dim_seller (seller_key),
    CONSTRAINT fk_fi_sgeo     FOREIGN KEY (seller_geo_key)    REFERENCES dim_geography (geo_key),
    CONSTRAINT fk_fi_prod     FOREIGN KEY (product_key)       REFERENCES dim_product (product_key),
    CONSTRAINT fk_fi_status   FOREIGN KEY (status_key)        REFERENCES dim_order_status (status_key)
);

-- FACT 2: Accumulating Snapshot Fact (Grain: 1 đơn hàng với 5 mốc date_key)
CREATE TABLE fact_order_fulfillment (
    order_id                    VARCHAR(36) PRIMARY KEY,
    customer_key                INT NOT NULL,
    customer_geo_key            INT NOT NULL,
    status_key                  SMALLINT NOT NULL,
    purchase_date_key           INT NOT NULL,
    approved_date_key           INT NOT NULL,
    carrier_date_key            INT NOT NULL,
    delivered_date_key          INT NOT NULL,
    estimated_date_key          INT NOT NULL,
    purchase_time_key           SMALLINT NOT NULL,
    item_count                  SMALLINT NOT NULL,
    order_items_price           DECIMAL(12, 2) NOT NULL,
    order_freight_value         DECIMAL(12, 2) NOT NULL,
    order_gmv                   DECIMAL(12, 2) NOT NULL,
    order_payment_total         DECIMAL(12, 2) NOT NULL,
    payment_reconciliation_diff DECIMAL(12, 2) NOT NULL,
    approval_hours              DOUBLE NULL,
    seller_handling_days        DOUBLE NULL,
    carrier_transit_days        DOUBLE NULL,
    actual_delivery_days        DOUBLE NULL,
    estimated_delivery_days     DOUBLE NULL,
    delivery_delay_days         DOUBLE NULL,
    is_delivered                TINYINT NOT NULL,
    is_late_delivery            TINYINT NOT NULL,
    is_canceled                 TINYINT NOT NULL,
    is_seller_late              TINYINT NOT NULL,
    dq_timeline_error           TINYINT NOT NULL,
    dq_payment_mismatch         TINYINT NOT NULL,
    CONSTRAINT fk_fo_cust   FOREIGN KEY (customer_key)       REFERENCES dim_customer (customer_key),
    CONSTRAINT fk_fo_cgeo   FOREIGN KEY (customer_geo_key)   REFERENCES dim_geography (geo_key),
    CONSTRAINT fk_fo_status FOREIGN KEY (status_key)         REFERENCES dim_order_status (status_key),
    CONSTRAINT fk_fo_pdate  FOREIGN KEY (purchase_date_key)  REFERENCES dim_date (date_key),
    CONSTRAINT fk_fo_adate  FOREIGN KEY (approved_date_key)  REFERENCES dim_date (date_key),
    CONSTRAINT fk_fo_cdate  FOREIGN KEY (carrier_date_key)   REFERENCES dim_date (date_key),
    CONSTRAINT fk_fo_ddate  FOREIGN KEY (delivered_date_key) REFERENCES dim_date (date_key),
    CONSTRAINT fk_fo_edate  FOREIGN KEY (estimated_date_key) REFERENCES dim_date (date_key),
    CONSTRAINT fk_fo_time   FOREIGN KEY (purchase_time_key)  REFERENCES dim_time (time_key)
);

-- FACT 3: Transaction Fact (Grain: 1 lượt thanh toán)
CREATE TABLE fact_payments (
    order_id             VARCHAR(36) NOT NULL,
    payment_sequential   SMALLINT NOT NULL,
    purchase_date_key    INT NOT NULL,
    customer_key         INT NOT NULL,
    customer_geo_key     INT NOT NULL,
    status_key           SMALLINT NOT NULL,
    payment_type_key     SMALLINT NOT NULL,
    payment_installments SMALLINT NOT NULL,
    is_installment       TINYINT NOT NULL,
    payment_value        DECIMAL(12, 2) NOT NULL,
    dq_payment_flag      TINYINT NOT NULL,
    PRIMARY KEY (order_id, payment_sequential),
    CONSTRAINT fk_fp_date   FOREIGN KEY (purchase_date_key) REFERENCES dim_date (date_key),
    CONSTRAINT fk_fp_cust   FOREIGN KEY (customer_key)      REFERENCES dim_customer (customer_key),
    CONSTRAINT fk_fp_cgeo   FOREIGN KEY (customer_geo_key)  REFERENCES dim_geography (geo_key),
    CONSTRAINT fk_fp_status FOREIGN KEY (status_key)        REFERENCES dim_order_status (status_key),
    CONSTRAINT fk_fp_ptype  FOREIGN KEY (payment_type_key)  REFERENCES dim_payment_type (payment_type_key)
);

-- FACT 4: Transaction Fact (Grain: 1 lượt đánh giá, dùng surrogate review_key)
CREATE TABLE fact_reviews (
    review_key         INT PRIMARY KEY,
    review_id          VARCHAR(36) NOT NULL,
    order_id           VARCHAR(36) NOT NULL,
    creation_date_key  INT NOT NULL,
    answer_date_key    INT NOT NULL,
    customer_key       INT NOT NULL,
    customer_geo_key   INT NOT NULL,
    status_key         SMALLINT NOT NULL,
    review_score_key   SMALLINT NOT NULL,
    review_score       TINYINT NOT NULL,
    has_title          TINYINT NOT NULL,
    has_comment        TINYINT NOT NULL,
    comment_length     INT NOT NULL,
    response_hours     DOUBLE NULL,
    is_negative_review TINYINT NOT NULL,
    INDEX idx_fr_order (order_id),
    CONSTRAINT fk_fr_cdate  FOREIGN KEY (creation_date_key) REFERENCES dim_date (date_key),
    CONSTRAINT fk_fr_adate  FOREIGN KEY (answer_date_key)   REFERENCES dim_date (date_key),
    CONSTRAINT fk_fr_cust   FOREIGN KEY (customer_key)      REFERENCES dim_customer (customer_key),
    CONSTRAINT fk_fr_cgeo   FOREIGN KEY (customer_geo_key)  REFERENCES dim_geography (geo_key),
    CONSTRAINT fk_fr_status FOREIGN KEY (status_key)        REFERENCES dim_order_status (status_key),
    CONSTRAINT fk_fr_score  FOREIGN KEY (review_score_key)  REFERENCES dim_review_score (review_score_key)
);
"""


def _build_meta_audit(cleaned: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Đối soát tự động nguồn (Staging) <-> đích (DW 9 Dim + 4 Fact)."""
    raw_orders = cleaned["olist_orders_dataset"]
    raw_items = cleaned["olist_order_items_dataset"]
    raw_pays = cleaned["olist_order_payments_dataset"]
    raw_revs = cleaned["olist_order_reviews_dataset"]
    raw_cust = cleaned["olist_customers_dataset"]
    raw_sell = cleaned["olist_sellers_dataset"]
    raw_prod = cleaned["olist_products_dataset"]

    f_items = cleaned["fact_order_items"]
    f_ord = cleaned["fact_order_fulfillment"]
    f_pay = cleaned["fact_payments"]
    f_rev = cleaned["fact_reviews"]

    checks = [
        ("Số dòng đơn hàng (orders -> fact_order_fulfillment)", len(raw_orders), len(f_ord)),
        ("Số dòng sản phẩm (order_items -> fact_order_items)", len(raw_items), len(f_items)),
        ("Số lượt thanh toán (order_payments -> fact_payments)", len(raw_pays), len(f_pay)),
        ("Số lượt đánh giá (order_reviews -> fact_reviews)", len(raw_revs), len(f_rev)),
        ("Số khách hàng thực (customer_unique_id -> dim_customer - Unknown)", int(raw_cust["customer_unique_id"].nunique()), len(cleaned["dim_customer"]) - 1),
        ("Số người bán (sellers -> dim_seller - Unknown)", len(raw_sell), len(cleaned["dim_seller"]) - 1),
        ("Số sản phẩm (products -> dim_product - Unknown)", len(raw_prod), len(cleaned["dim_product"]) - 1),
        ("Tổng tiền hàng BRL (order_items -> fact_order_items)", round(float(raw_items["price"].sum()), 2), round(float(f_items["price"].sum()), 2)),
        ("Tổng tiền hàng BRL (order_items -> fact_order_fulfillment)", round(float(raw_items["price"].sum()), 2), round(float(f_ord["order_items_price"].sum()), 2)),
        ("Tổng phí vận chuyển BRL (order_items -> fact_order_items)", round(float(raw_items["freight_value"].sum()), 2), round(float(f_items["freight_value"].sum()), 2)),
        ("Tổng thanh toán BRL (order_payments -> fact_payments)", round(float(raw_pays["payment_value"].sum()), 2), round(float(f_pay["payment_value"].sum()), 2)),
        ("Điểm đánh giá TB (order_reviews -> fact_reviews)", round(float(raw_revs["review_score"].mean()), 4), round(float(f_rev["review_score"].mean()), 4)),
    ]
    rows = []
    for name, src_val, dst_val in checks:
        diff = round(dst_val - src_val, 4)
        rows.append({
            "check_name": name,
            "source_value": src_val,
            "dw_value": dst_val,
            "diff": diff,
            "status": "PASS" if abs(diff) < 0.01 else "FAIL",
        })
    return pd.DataFrame(rows)


def _prep_mysql_df(df: pd.DataFrame) -> pd.DataFrame:
    """Chuyển toàn bộ chuỗi pandas/pyarrow và giá trị NaN/NaT/pd.NA về kiểu chuẩn tương thích PyMySQL."""
    out = df.copy()
    for col in out.columns:
        if pd.api.types.is_string_dtype(out[col]) or out[col].dtype == object:
            out[col] = out[col].astype(object).where(pd.notna(out[col]), None)
        elif pd.api.types.is_float_dtype(out[col]):
            out[col] = out[col].astype(object).where(pd.notna(out[col]), None)
        elif pd.api.types.is_datetime64_any_dtype(out[col]):
            out[col] = out[col].astype(object).where(pd.notna(out[col]), None)
    return out


def _load_to_mysql(cleaned: dict[str, pd.DataFrame], etl_log: pd.DataFrame, meta_audit: pd.DataFrame, db_url: str, started: float) -> None:
    from sqlalchemy import create_engine, text

    base_url = db_url.rstrip("/")
    if base_url.count("/") >= 3:
        server_url = base_url.rsplit("/", 1)[0]
    else:
        server_url = base_url

    print("  [MySQL] Đang khởi tạo 3 database & 13 bảng DDL (9 Dim + 4 Fact)...")
    server_engine = create_engine(server_url)
    with server_engine.begin() as conn:
        for stmt in MYSQL_DDL_SQL.split(";"):
            lines = [ln for ln in stmt.splitlines() if not ln.strip().startswith("--")]
            sql_clean = "\n".join(lines).strip()
            if sql_clean:
                conn.execute(text(sql_clean))

    stg_engine = create_engine(f"{server_url}/olist_staging")
    with stg_engine.begin() as conn:
        for tbl in STAGING_TABLES:
            if tbl in cleaned:
                print(f"  [MySQL olist_staging] Nạp {tbl} ({len(cleaned[tbl]):,} dòng)...")
                _prep_mysql_df(cleaned[tbl]).to_sql(
                    name=tbl, con=conn, if_exists="replace",
                    index=False, method="multi", chunksize=1500,
                )

    dw_engine = create_engine(f"{server_url}/olist_dw")
    with dw_engine.begin() as conn:
        for tbl in DW_LOAD_ORDER:
            if tbl in cleaned:
                print(f"  [MySQL olist_dw]      Nạp {tbl} ({len(cleaned[tbl]):,} dòng)...")
                _prep_mysql_df(cleaned[tbl]).to_sql(
                    name=tbl, con=conn, if_exists="append",
                    index=False, method="multi", chunksize=1500,
                )
        audit = _prep_mysql_df(etl_log.copy())
        if "batch_id" not in audit:
            audit["batch_id"] = str(started)
        audit["run_status"] = "success"
        audit.to_sql(name="etl_audit_log", con=conn, if_exists="append", index=False, method="multi")
        _prep_mysql_df(meta_audit).to_sql(name="meta_audit", con=conn, if_exists="replace", index=False, method="multi")
    print("  [MySQL] Hoàn tất nạp toàn bộ olist_staging & olist_dw!")


def load_outputs(
    cleaned: dict[str, pd.DataFrame],
    etl_log: pd.DataFrame,
    rejected: pd.DataFrame,
    started: float,
    db_url: str = DEFAULT_DB_URL,
    skip_db: bool = False,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    root_dir = CLEAN_DIR.parent.parent
    staging_dir = root_dir / "data" / "staging"
    pbi_export_dir = root_dir / "powerbi" / "exports"
    pbi_csv_dir = root_dir / "powerbi" / "exports_csv"
    sql_dir = root_dir / "sql"

    for folder in [REPORT_DIR, TABLES_DIR, FIGURES_DIR, REJECTED_DIR, staging_dir, pbi_export_dir, pbi_csv_dir, sql_dir]:
        folder.mkdir(parents=True, exist_ok=True)

    # 1. Xuất 9 bảng Staging (Parquet) và 13 bảng Galaxy Schema (Parquet + CSV cho Power BI)
    for name, df in cleaned.items():
        if name in DW_LOAD_ORDER:
            path = write_table(df, pbi_export_dir, name)
            df.to_csv(pbi_csv_dir / f"{name}.csv", index=False, encoding="utf-8-sig")
        else:
            path = write_table(df, staging_dir, name)
            if name in set(etl_log.table):
                etl_log.loc[etl_log.table.eq(name), "clean_path"] = str(path.relative_to(root_dir))

    # 2. Xuất file DDL MySQL hoàn chỉnh
    (sql_dir / "dw_schema_mysql.sql").write_text(MYSQL_DDL_SQL, encoding="utf-8")

    # 3. Lưu bảng đối soát tự động meta_audit & thống kê số dòng 9 Dim + 4 Fact
    meta_audit = _build_meta_audit(cleaned)
    meta_audit.to_csv(TABLES_DIR / "meta_audit.csv", index=False, encoding="utf-8-sig")

    dw_summary = pd.DataFrame([
        {
            "table_name": t,
            "table_type": "DIMENSION" if t in DIM_TABLES else "FACT",
            "rows": len(cleaned[t]),
            "columns": cleaned[t].shape[1],
            "null_cells": int(cleaned[t].isna().sum().sum()),
        }
        for t in DW_LOAD_ORDER if t in cleaned
    ])
    dw_summary.to_csv(TABLES_DIR / "dw_table_summary.csv", index=False, encoding="utf-8-sig")

    # 4. Lưu dữ liệu bị cách ly (Rejected / Quarantine)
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
            .size().rename("rows").reset_index().sort_values("rows", ascending=False)
        )
    else:
        rejected_summary = pd.DataFrame(columns=["reject_table", "rule_id", "rows"])
    rejected_summary.to_csv(TABLES_DIR / "rejected_summary.csv", index=False)

    # 5. Nạp vào MySQL (nếu không truyền --skip-db)
    db_loaded = False
    if not skip_db:
        _load_to_mysql(cleaned, etl_log, meta_audit, db_url, started)
        db_loaded = True

    # 6. Báo cáo Before-After & Metadata
    etl_log.to_csv(TABLES_DIR / "before_after_etl.csv", index=False)
    etl_log.to_csv(REPORT_DIR / "before_after_report.csv", index=False)
    metadata = {
        "dataset": "Brazilian E-Commerce Public Dataset by Olist",
        "architecture": "Kimball Galaxy Schema (9 Dimensions + 4 Facts)",
        "warehouse_engine": "MySQL 8.0+ (olist_staging, olist_dw, olist_mart)",
        "db_loaded": db_loaded,
        "staging_tables_loaded": [t for t in STAGING_TABLES if t in cleaned],
        "dim_tables": [t for t in DIM_TABLES if t in cleaned],
        "fact_tables": [t for t in FACT_TABLES if t in cleaned],
        "audit_passed": int((meta_audit["status"] == "PASS").sum()),
        "audit_total": len(meta_audit),
        "rejected_rows": len(rejected),
        "rejected_path": str(rejected_path.relative_to(root_dir)),
        "run_seconds_before_eda": round(time.time() - started, 2),
        "python": platform.python_version(),
        "pandas": pd.__version__,
    }
    (TABLES_DIR / "run_metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    return etl_log, meta_audit
