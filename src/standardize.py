from __future__ import annotations

import pandas as pd

from src.config import load_rules

TYPO_RENAMES = {
    "product_name_lenght": "product_name_length",
    "product_description_lenght": "product_description_length",
}


def _standardize_table(df: pd.DataFrame, table: str, config: dict) -> pd.DataFrame:
    df = df.rename(columns=TYPO_RENAMES).copy()
    identifiers = set(config["identifier_columns"].get(table, []))
    for col in df.select_dtypes(include=["object", "string"]).columns:
        s = df[col].astype("string").str.replace(r"\s+", " ", regex=True).str.strip()
        if col in identifiers or "zip" in col.lower():
            df[col] = s
        elif col.endswith("_state"):
            df[col] = s.str.upper()
        elif col.endswith("_city") or "category_name" in col or col in {"payment_type", "order_status"}:
            df[col] = s.str.lower()
        else:
            df[col] = s
    for col in config["date_columns"].get(table, []):
        if col in df:
            df[col] = pd.to_datetime(df[col], errors="coerce")
    return df


def standardize(tables: dict[str, pd.DataFrame], etl_log: pd.DataFrame) -> tuple[dict[str, pd.DataFrame], pd.DataFrame]:
    """Normalize column names, text, dates and derive analysis fact tables."""
    config = load_rules()
    standardized = {name: _standardize_table(df, name, config) for name, df in tables.items()}
    products = standardized.get("olist_products_dataset")
    translation = standardized.get("product_category_name_translation")
    if products is not None and translation is not None:
        products = products.merge(translation.drop_duplicates("product_category_name"), on="product_category_name", how="left", validate="m:1")
        standardized["olist_products_dataset"] = products

    orders = standardized["olist_orders_dataset"]
    items = standardized["olist_order_items_dataset"]
    payments = standardized["olist_order_payments_dataset"]
    item_agg = items.groupby("order_id", as_index=False).agg(item_count=("order_item_id", "count"), item_revenue=("price", "sum"), item_freight=("freight_value", "sum"))
    payment_agg = payments.groupby("order_id", as_index=False).agg(payment_total=("payment_value", "sum"), payment_count=("payment_sequential", "count"))
    order_fact = orders.merge(item_agg, on="order_id", how="left", validate="1:1").merge(payment_agg, on="order_id", how="left", validate="1:1")
    order_fact["order_total_items_freight"] = order_fact["item_revenue"] + order_fact["item_freight"]
    order_fact["payment_reconciliation_diff"] = (order_fact["payment_total"] - order_fact["order_total_items_freight"]).round(2)
    standardized["fact_orders"] = order_fact

    item_fact = items.merge(orders[["order_id", "customer_id", "order_status", "order_purchase_timestamp"]], on="order_id", how="left", validate="m:1")
    item_fact = item_fact.merge(standardized["olist_products_dataset"], on="product_id", how="left", validate="m:1")
    item_fact = item_fact.merge(standardized["olist_sellers_dataset"], on="seller_id", how="left", suffixes=("", "_seller"), validate="m:1")
    standardized["fact_order_items"] = item_fact
    if not etl_log.empty:
        etl_log = etl_log.copy()
        etl_log["rows_standardized"] = etl_log["table"].map({k: len(v) for k, v in standardized.items()})
        etl_log["columns_after"] = etl_log["table"].map({k: len([c for c in v.columns if c not in {"_source_file", "_source_row"}]) for k, v in standardized.items()})
        etl_log["actions"] = etl_log["actions"].astype("string") + "; normalize text/dates and derive fact tables"
    return standardized, etl_log
