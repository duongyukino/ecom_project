"""Orchestrate the complete EDA + ETL pipeline for Olist.

Run from the project root: python main.py
The raw CSV files are read-only inputs and are never modified.
"""
from __future__ import annotations

import time

from src.clean import clean
from src.config import FIGURES_DIR, RAW_DIR, TABLES_DIR, WAREHOUSE_PATH
from src.extract import extract
from src.load import load_outputs
from src.profile import build_issue_log, run_eda
from src.standardize import standardize
from src.validate import validate


def main() -> None:
    started = time.time()
    for folder in (FIGURES_DIR, TABLES_DIR):
        folder.mkdir(parents=True, exist_ok=True)
    if len(list(RAW_DIR.glob("*.csv"))) != 9:
        raise FileNotFoundError(f"Cần 9 CSV trong {RAW_DIR}")

    # Extract: immutable source CSV -> staging (Parquet when engine is installed).
    staged, extract_log = extract()

    # Validate: configured YAML rules and referential/temporal checks.
    rule_results, row_flags = validate(staged)
    rule_results.to_csv(TABLES_DIR / "business_rules_result.csv", index=False)
    missing_schema = rule_results[
        rule_results["severity"].eq("error") & rule_results["description"].eq("Thiếu cột")
    ]
    if not missing_schema.empty:
        details = ", ".join(f"{r.table}.{r.column}" for r in missing_schema.itertuples(index=False))
        raise ValueError(f"Dừng pipeline: thiếu cột bắt buộc trong schema: {details}")

    # Transform: reject structural records with reasons; standardize the accepted rows.
    cleaned, transform_log, rejected = clean(staged, row_flags)
    if not transform_log.empty:
        transform_log["batch_id"] = extract_log["batch_id"].iloc[0]
        violations = rule_results.groupby("table").violations.sum()
        transform_log["business_rule_violations"] = transform_log["table"].map(violations).fillna(0).astype(int)
    cleaned, transform_log = standardize(cleaned, transform_log)

    # Load + audit trail.
    transform_log = load_outputs(cleaned, transform_log, rejected, started)
    extract_log.to_csv(TABLES_DIR / "extract_log.csv", index=False)
    # EDA is performed on extracted source values before cleaning, preserving the before state.
    run_eda(staged)
    issue_log = build_issue_log(rule_results, rejected)

    print(f"EDA + ETL hoàn tất trong {time.time()-started:.1f}s")
    print(f"Raw (read-only): {RAW_DIR}")
    print("Staging: data/staging | Clean: data/clean | Rejected: data/rejected")
    print(f"DuckDB: {WAREHOUSE_PATH}")
    print("Reports: reports/ (tables/, figures/, profiling.html, EDA_summary.md, EDA_to_ETL_decisions.md)")
    print(f"Số issue trong Issue Log: {len(issue_log):,}")
    print(f"Số dòng rejected: {len(rejected):,}")


if __name__ == "__main__":
    main()
