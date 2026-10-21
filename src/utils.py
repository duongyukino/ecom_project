from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
from src.config import CLEAN_DIR, FIGURES_DIR, RAW_DIR, REJECTED_DIR, REPORT_DIR, RULES_PATH, STAGING_DIR, TABLES_DIR, WAREHOUSE_PATH, load_rules


def write_table(df: pd.DataFrame, base: Path, name: str) -> Path:
    """Write Parquet when a Parquet engine exists; CSV fallback keeps local runs usable."""
    base.mkdir(parents=True, exist_ok=True)
    try:
        path = base / f"{name}.parquet"
        df.to_parquet(path, index=False)
        (base / f"{name}.csv").unlink(missing_ok=True)
    except (ImportError, ModuleNotFoundError):
        path = base / f"{name}.csv"
        df.to_csv(path, index=False, date_format="%Y-%m-%d %H:%M:%S")
        (base / f"{name}.parquet").unlink(missing_ok=True)
    return path


def read_table(base: Path, name: str) -> pd.DataFrame:
    parquet, csv = base / f"{name}.parquet", base / f"{name}.csv"
    if parquet.exists():
        return pd.read_parquet(parquet)
    if csv.exists():
        return pd.read_csv(csv, low_memory=False)
    raise FileNotFoundError(f"Không tìm thấy {name} ở {base}")


def write_json(payload: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
