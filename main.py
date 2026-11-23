"""Orchestrate the complete EDA + ETL pipeline for Olist.

Run full pipeline: python main.py
Run ETL only (skip regenerating EDA charts): python main.py --skip-eda
"""
from __future__ import annotations

import argparse
import os
import time

from src.clean import clean
from src.config import FIGURES_DIR, RAW_DIR, TABLES_DIR
from src.extract import extract
from src.load import DEFAULT_DB_URL, DW_LOAD_ORDER, STAGING_TABLES, load_outputs
from src.profile import build_issue_log, run_eda
from src.standardize import standardize
from src.validate import validate


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Olist EDA + ETL Pipeline")
    parser.add_argument(
        "--skip-eda",
        action="store_true",
        help="Bỏ qua bước chạy lại biểu đồ EDA để chỉ thực thi nhanh luồng ETL -> PostgreSQL",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    started = time.time()
    db_url = os.getenv("DB_URL", DEFAULT_DB_URL)

    for folder in (FIGURES_DIR, TABLES_DIR):
        folder.mkdir(parents=True, exist_ok=True)
    if len(list(RAW_DIR.glob("*.csv"))) != 9:
        raise FileNotFoundError(f"Cần 9 CSV trong {RAW_DIR}")

    # 1. Extract: immutable source CSV -> staging DataFrames
    staged, extract_log = extract()

    # 2. Validate: configured YAML rules and referential/temporal checks
    rule_results, row_flags = validate(staged)
    rule_results.to_csv(TABLES_DIR / "business_rules_result.csv", index=False)
    missing_schema = rule_results[
        rule_results["severity"].eq("error") & rule_results["description"].eq("Thiếu cột")
    ]
    if not missing_schema.empty:
        details = ", ".join(f"{r.table}.{r.column}" for r in missing_schema.itertuples(index=False))
        raise ValueError(f"Dừng pipeline: thiếu cột bắt buộc trong schema: {details}")

    # 3. Transform: reject structural records; standardize 9 source tables & build 7 Star Schema tables
    cleaned, transform_log, rejected = clean(staged, row_flags)
    if not transform_log.empty:
        transform_log["batch_id"] = extract_log["batch_id"].iloc[0]
        violations = rule_results.groupby("table").violations.sum()
        transform_log["business_rule_violations"] = transform_log["table"].map(violations).fillna(0).astype(int)
    cleaned, transform_log = standardize(cleaned, transform_log)

    # 4. Load: PostgreSQL (staging, dw, mart) + Parquet exports + audit trail
    transform_log = load_outputs(cleaned, transform_log, rejected, started, db_url=db_url)
    extract_log.to_csv(TABLES_DIR / "extract_log.csv", index=False)

    # 5. EDA & Issue Log (chạy trên dữ liệu gốc trước khi làm sạch)
    if not args.skip_eda:
        run_eda(staged)
    issue_log = build_issue_log(rule_results, rejected)

    # 6. Đối soát nhanh kết quả Star Schema sau khi nạp
    loaded_staging = sum(1 for t in STAGING_TABLES if t in cleaned)
    loaded_dw = sum(1 for t in DW_LOAD_ORDER if t in cleaned)
    orders_cnt = len(cleaned["fact_orders"]) if "fact_orders" in cleaned else 0
    items_cnt = len(cleaned["fact_order_items"]) if "fact_order_items" in cleaned else 0

    print("-" * 65)
    print(f"Hoàn tất {'ETL' if args.skip_eda else 'EDA + ETL'} trong {time.time() - started:.1f}s")
    print(f"Raw (read-only) : {RAW_DIR}")
    print(f"Staging Parquet : data/staging/ ({loaded_staging}/9 bảng)")
    print(f"Power BI Parquet: powerbi/exports/ ({loaded_dw}/7 bảng Star Schema)")
    print("PostgreSQL      : schemas [staging, dw, mart] (đã gắn PK & FK)")
    print(f"Star Schema Rows: fact_orders = {orders_cnt:,} | fact_order_items = {items_cnt:,}")
    print(f"Rejected rows   : {len(rejected):,} -> data/rejected/rejected_records.parquet")
    print(f"Issue Log       : {len(issue_log):,} issues")
    print("-" * 65)


if __name__ == "__main__":
    main()