"""Orchestrate the complete EDA + ETL pipeline for Olist (Kimball 9 Dim + 4 Fact -> MySQL).

Run full pipeline + MySQL load:
    set DB_URL=mysql+pymysql://root:YOUR_PASSWORD@localhost:3306
    python main.py --skip-eda

Run ETL & export Parquet/CSV/SQL without touching MySQL yet:
    python main.py --skip-eda --skip-db
"""
from __future__ import annotations

import argparse
import os
import time

from src.clean import clean
from src.config import FIGURES_DIR, RAW_DIR, TABLES_DIR
from src.extract import extract
from src.load import DEFAULT_DB_URL, DIM_TABLES, FACT_TABLES, STAGING_TABLES, load_outputs
from src.profile import build_issue_log, run_eda
from src.standardize import standardize
from src.validate import validate


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Olist EDA + ETL Pipeline (9 Dim + 4 Fact -> MySQL)")
    parser.add_argument(
        "--skip-eda",
        action="store_true",
        help="Bỏ qua bước sinh lại biểu đồ EDA để chạy nhanh luồng ETL -> MySQL",
    )
    parser.add_argument(
        "--skip-db",
        action="store_true",
        help="Chỉ xuất Parquet/CSV/DDL SQL + đối soát meta_audit, bỏ qua nạp MySQL",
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

    # 1. Extract
    staged, extract_log = extract()

    # 2. Validate
    rule_results, row_flags = validate(staged)
    rule_results.to_csv(TABLES_DIR / "business_rules_result.csv", index=False)
    missing_schema = rule_results[
        rule_results["severity"].eq("error") & rule_results["description"].eq("Thiếu cột")
    ]
    if not missing_schema.empty:
        details = ", ".join(f"{r.table}.{r.column}" for r in missing_schema.itertuples(index=False))
        raise ValueError(f"Dừng pipeline: thiếu cột bắt buộc trong schema: {details}")

    # 3. Transform (Clean + Standardize -> 9 Dim + 4 Fact)
    cleaned, transform_log, rejected = clean(staged, row_flags)
    if not transform_log.empty:
        transform_log["batch_id"] = extract_log["batch_id"].iloc[0]
        violations = rule_results.groupby("table").violations.sum()
        transform_log["business_rule_violations"] = transform_log["table"].map(violations).fillna(0).astype(int)
    cleaned, transform_log = standardize(cleaned, transform_log)

    # 4. Load (Parquet + CSV + MySQL DDL + optional MySQL load + meta_audit)
    transform_log, meta_audit = load_outputs(
        cleaned, transform_log, rejected, started, db_url=db_url, skip_db=args.skip_db
    )
    extract_log.to_csv(TABLES_DIR / "extract_log.csv", index=False)

    # 5. EDA & Issue Log
    if not args.skip_eda:
        run_eda(staged)
    issue_log = build_issue_log(rule_results, rejected)

    # 6. Print clean reconciliation summary
    passed = int((meta_audit["status"] == "PASS").sum())
    print("=" * 72)
    print(f"HOÀN TẤT {'ETL' if args.skip_eda else 'EDA + ETL'} (KIMBALL 9 DIM + 4 FACT) TRONG {time.time() - started:.1f}s")
    print(f"  Staging Parquet : data/staging/ ({sum(t in cleaned for t in STAGING_TABLES)}/9 bảng)")
    print(f"  Power BI Exports: powerbi/exports/ (Parquet) & exports_csv/ (CSV) — 9 Dim + 4 Fact")
    print(f"  MySQL DDL       : sql/dw_schema_mysql.sql | Nạp MySQL: {'ĐÃ NẠP' if not args.skip_db else 'BỎ QUA (--skip-db)'}")
    print(f"  Meta Audit      : {passed}/{len(meta_audit)} phép đối soát PASS")
    print(f"  Rejected rows   : {len(rejected):,} -> data/rejected/rejected_records.parquet")
    print("  --- Dimensions (9 bảng) ---")
    for t in DIM_TABLES:
        print(f"    {t:22s}: {len(cleaned[t]):>8,d} dòng × {cleaned[t].shape[1]:>2d} cột")
    print("  --- Facts (4 bảng) ---")
    for t in FACT_TABLES:
        print(f"    {t:22s}: {len(cleaned[t]):>8,d} dòng × {cleaned[t].shape[1]:>2d} cột")
    print("=" * 72)


if __name__ == "__main__":
    main()
