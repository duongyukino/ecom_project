from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
STAGING_DIR = ROOT / "data" / "staging"
CLEAN_DIR = ROOT / "data" / "clean"
REJECTED_DIR = ROOT / "data" / "rejected"
WAREHOUSE_PATH = ROOT / "data" / "olist_dwh.duckdb"
REPORT_DIR = ROOT / "reports"
TABLES_DIR = REPORT_DIR / "tables"
FIGURES_DIR = REPORT_DIR / "figures"
RULES_PATH = ROOT / "config" / "rules.yaml"


def load_rules() -> dict[str, Any]:
    with RULES_PATH.open(encoding="utf-8") as f:
        return yaml.safe_load(f)
