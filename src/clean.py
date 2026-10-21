from __future__ import annotations

import pandas as pd

from src.config import load_rules


def clean(tables: dict[str, pd.DataFrame], row_flags: dict[str, pd.Series]) -> tuple[dict[str, pd.DataFrame], pd.DataFrame, pd.DataFrame]:
    """Remove exact duplicates and structurally invalid key rows; preserve rejects with lineage."""
    config = load_rules()
    cleaned, rejected_frames, logs = {}, [], []
    for name, source in tables.items():
        business_cols = [c for c in source.columns if c not in {"_source_file", "_source_row"}]
        exact_dup = source[business_cols].duplicated(keep="first")
        flagged = row_flags.get(name, pd.Series(False, index=source.index)).reindex(source.index, fill_value=False)
        keys = config["primary_keys"].get(name, [])
        keys_available = bool(keys) and all(key in source.columns for key in keys)
        if keys_available:
            missing_key = source[keys].isna().any(axis=1)
            duplicate_key = source.duplicated(keys, keep="first") & ~missing_key
        else:
            missing_key = pd.Series(False, index=source.index)
            duplicate_key = pd.Series(False, index=source.index)
        reject_mask = exact_dup | flagged | missing_key | duplicate_key
        reject = source.loc[reject_mask].copy()
        if len(reject):
            rule_ids, reason_texts = [], []
            for idx in reject.index:
                codes, explanations = [], []
                if bool(exact_dup.loc[idx]):
                    codes.append("DUPLICATE_FULL_ROW")
                    explanations.append("Dòng trùng toàn bộ business columns; giữ bản xuất hiện đầu tiên.")
                if bool(missing_key.loc[idx]):
                    codes.append("MISSING_PRIMARY_KEY")
                    explanations.append(f"Thiếu giá trị khóa chính ({', '.join(keys)}).")
                if bool(duplicate_key.loc[idx]):
                    codes.append("DUPLICATE_PRIMARY_KEY")
                    explanations.append(f"Khóa chính ({', '.join(keys)}) đã xuất hiện ở dòng trước.")
                if bool(flagged.loc[idx]) and not (missing_key.loc[idx] or duplicate_key.loc[idx]):
                    codes.append("INVALID_PRIMARY_KEY")
                    explanations.append("Bản ghi vi phạm kiểm tra khóa chính cấu trúc.")
                rule_ids.append(";".join(codes) or "INVALID_RECORD")
                reason_texts.append(" ".join(explanations) or "Bản ghi bị cách ly theo kiểm tra cấu trúc.")
            reject["reject_reason"] = rule_ids  # Preserve the existing machine-readable column.
            reject["reason"] = reason_texts
            reject["reject_table"] = name
            reject["rule_id"] = rule_ids
            rejected_frames.append(reject)
        keep = source.loc[~reject_mask].copy()
        cleaned[name] = keep
        logs.append({
            "table": name, "rows_before": len(source), "rows_after": len(keep),
            "rows_in": len(source), "rows_out": len(keep),
            "rows_deduped": int(exact_dup.sum()),
            "rows_rejected": int((reject_mask & ~exact_dup).sum()),
            "exact_duplicates_removed": int(exact_dup.sum()),
            "pk_or_required_rejects": int(flagged.sum()),
            "columns_before": len(business_cols),
            "columns_after": len(keep.columns) - sum(c in {"_source_file", "_source_row"} for c in keep.columns),
            "null_cells_before": int(source[business_cols].isna().sum().sum()),
            "null_cells_after": int(keep[business_cols].isna().sum().sum()),
            "null_pct_before": round(100 * source[business_cols].isna().sum().sum() / max(1, source[business_cols].size), 4),
            "null_pct_after": round(100 * keep[business_cols].isna().sum().sum() / max(1, keep[business_cols].size), 4),
            "accounting_check": len(source) == len(keep) + int(exact_dup.sum()) + int((reject_mask & ~exact_dup).sum()),
            "clean_path": "", "actions": "remove exact duplicates and invalid PK rows; retain reject reason and source lineage",
        })
    rejected = pd.concat(rejected_frames, ignore_index=True) if rejected_frames else pd.DataFrame(
        columns=["reject_table", "rule_id", "reason", "reject_reason", "_source_file", "_source_row"]
    )
    return cleaned, pd.DataFrame(logs), rejected
