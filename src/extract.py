from __future__ import annotations

import hashlib
from pathlib import Path
from datetime import datetime, timezone
import uuid

import pandas as pd

from src.config import RAW_DIR, STAGING_DIR, load_rules
from src.utils import write_table


def extract(raw_dir: Path = RAW_DIR) -> tuple[dict[str, pd.DataFrame], pd.DataFrame]:
    rules = load_rules()
    files = sorted(raw_dir.glob("*.csv"))
    if len(files) != 9:
        raise FileNotFoundError(f"Cần đúng 9 CSV trong {raw_dir}, tìm thấy {len(files)}")
    tables, log = {}, []
    batch_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    extracted_at = datetime.now(timezone.utc).isoformat()
    identifiers = rules["identifier_columns"]
    for path in files:
        name = path.stem
        cols = pd.read_csv(path, nrows=0).columns
        string_cols = {c: "string" for c in cols if "zip" in c.lower() or c in identifiers.get(name, [])}
        df = pd.read_csv(path, dtype=string_cols, low_memory=False)
        df["_source_file"] = path.name
        df["_source_row"] = range(2, len(df) + 2)  # physical CSV line, header is line 1
        tables[name] = df
        output = write_table(df, STAGING_DIR, name)
        digest = hashlib.sha256()
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
        log.append({"stage": "extract", "batch_id": batch_id, "extracted_at_utc": extracted_at,
                    "table": name, "input_file": path.name, "rows": len(df), "columns": len(cols),
                    "sha256": digest.hexdigest(), "staged_path": str(output.relative_to(raw_dir.parent.parent)),
                    "format": output.suffix.removeprefix(".")})
    return tables, pd.DataFrame(log)
