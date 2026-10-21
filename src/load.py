from __future__ import annotations

import json
import platform
import time
from pathlib import Path

import pandas as pd

from src.config import CLEAN_DIR, FIGURES_DIR, REJECTED_DIR, REPORT_DIR, TABLES_DIR, WAREHOUSE_PATH
from src.utils import write_table


def load_outputs(cleaned: dict[str, pd.DataFrame], etl_log: pd.DataFrame, rejected: pd.DataFrame, started: float) -> pd.DataFrame:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    # Load is the only stage that persists transformed or rejected rows.
    for name, df in cleaned.items():
        path=write_table(df,CLEAN_DIR,name)
        if name in set(etl_log.table):
            etl_log.loc[etl_log.table.eq(name),"clean_path"]=str(path.relative_to(CLEAN_DIR.parent.parent))
    required_reject_columns = {"reject_table", "rule_id", "reason", "_source_file", "_source_row"}
    missing_reject_columns = required_reject_columns - set(rejected.columns)
    if missing_reject_columns:
        raise ValueError(f"Rejected output thiếu cột bắt buộc: {sorted(missing_reject_columns)}")
    rejected_path=write_table(rejected,REJECTED_DIR,"rejected_records")
    rejected_schema = pd.DataFrame({
        "column_name": rejected.columns,
        "dtype": [str(rejected[column].dtype) for column in rejected.columns],
        "null_count": [int(rejected[column].isna().sum()) for column in rejected.columns],
        "null_pct": [round(100 * rejected[column].isna().mean(), 4) if len(rejected) else 0.0 for column in rejected.columns],
    })
    rejected_schema.to_csv(REPORT_DIR / "rejected_schema.csv", index=False)
    if len(rejected):
        rejected_summary = (rejected.groupby(["reject_table", "rule_id"], dropna=False)
                            .size().rename("rows").reset_index()
                            .sort_values("rows", ascending=False))
    else:
        rejected_summary = pd.DataFrame(columns=["reject_table", "rule_id", "rows"])
    rejected_summary.to_csv(TABLES_DIR / "rejected_summary.csv", index=False)
    import duckdb
    connection = duckdb.connect(str(WAREHOUSE_PATH))
    try:
        for name, df in cleaned.items():
            connection.register("_incoming_table", df)
            connection.execute(f'CREATE OR REPLACE TABLE "{name}" AS SELECT * FROM _incoming_table')
            connection.unregister("_incoming_table")
        schema_sql = (WAREHOUSE_PATH.parent.parent / "sql" / "schema.sql").read_text(encoding="utf-8")
        for statement in schema_sql.split(";"):
            if statement.strip():
                connection.execute(statement)
        audit = etl_log.copy()
        if "batch_id" not in audit:
            audit["batch_id"] = str(started)
        audit["run_status"] = "success"
        connection.register("_etl_audit", audit)
        connection.execute("CREATE TABLE IF NOT EXISTS etl_audit_log AS SELECT * FROM _etl_audit WHERE 1=0")
        connection.execute("INSERT INTO etl_audit_log SELECT * FROM _etl_audit")
        connection.unregister("_etl_audit")
    finally:
        connection.close()
    etl_log.to_csv(TABLES_DIR / "before_after_etl.csv", index=False)
    etl_log.to_csv(REPORT_DIR / "before_after_report.csv", index=False)
    metadata = {"dataset": "Brazilian E-Commerce Public Dataset by Olist", "tables_loaded": sorted(cleaned),
                "clean_directory": str(CLEAN_DIR), "rejected_rows": len(rejected), "rejected_path": str(rejected_path.relative_to(CLEAN_DIR.parent.parent)),
                "run_seconds_before_eda": round(time.time() - started, 2), "python": platform.python_version(),
                "pandas": pd.__version__, "output_formats": ".parquet if pyarrow is installed, otherwise .csv fallback"}
    (TABLES_DIR / "run_metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    return etl_log
