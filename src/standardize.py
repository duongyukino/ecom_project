from __future__ import annotations

import unicodedata
import numpy as np
import pandas as pd

from src.config import load_rules

TYPO_RENAMES = {
    "product_name_lenght": "product_name_length",
    "product_description_lenght": "product_description_length",
}

EXTRA_CATEGORY_MAP = {
    "pc_gamer": "pc_gamer",
    "portateis_cozinha_e_preparadores_de_alimentos": "portable_kitchen_and_food_preparers",
    "unknown": "unknown",
}


def _strip_accents(val) -> str:
    """Chuẩn hóa chữ thường, bỏ dấu tiếng Bồ Đào Nha và xóa khoảng trắng thừa."""
    if pd.isna(val):
        return "unknown"
    text = unicodedata.normalize("NFKD", str(val))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return " ".join(text.lower().strip().split())


def _normalize_zip(series: pd.Series) -> pd.Series:
    """Đảm bảo mã bưu chính Brazil luôn đủ 5 ký tự (giữ số 0 đứng đầu)."""
    return (
        series.astype("string")
        .str.replace(r"\.0$", "", regex=True)
        .str.strip()
        .str.zfill(5)
    )


def _haversine_km(lat1: pd.Series, lon1: pd.Series, lat2: pd.Series, lon2: pd.Series) -> pd.Series:
    """Tính khoảng cách đường chim bay (km) giữa người bán và người mua."""
    r = 6371.0
    phi1, phi2 = np.radians(lat1), np.radians(lat2)
    dphi = np.radians(lat2 - lat1)
    dlambda = np.radians(lon2 - lon1)
    a = np.sin(dphi / 2.0) ** 2 + np.cos(phi1) * np.cos(phi2) * np.sin(dlambda / 2.0) ** 2
    return (2 * r * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))).round(2)


def _mode_or_first(series: pd.Series):
    modes = series.mode()
    return modes.iloc[0] if not modes.empty else series.iloc[0]


def _standardize_table(df: pd.DataFrame, table: str, config: dict) -> pd.DataFrame:
    df = df.rename(columns=TYPO_RENAMES).copy()
    identifiers = set(config.get("identifier_columns", {}).get(table, []))

    for col in df.select_dtypes(include=["object", "string"]).columns:
        if col in {"_source_file", "_source_row"}:
            continue
        s = df[col].astype("string").str.replace(r"\s+", " ", regex=True).str.strip()
        if "zip" in col.lower():
            df[col] = _normalize_zip(s)
        elif col in identifiers:
            df[col] = s
        elif col.endswith("_state"):
            df[col] = s.str.upper()
        elif col.endswith("_city"):
            df[col] = s.map(_strip_accents).astype("string")
        elif "category_name" in col or col in {"payment_type", "order_status"}:
            df[col] = s.str.lower()
        else:
            df[col] = s

    for col in config.get("date_columns", {}).get(table, []):
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce")

    return df


def standardize(
    tables: dict[str, pd.DataFrame], etl_log: pd.DataFrame
) -> tuple[dict[str, pd.DataFrame], pd.DataFrame]:
    """Chuẩn hóa 9 bảng nguồn và dựng trọn bộ Star Schema (5 Dimension + 2 Fact)."""
    config = load_rules()
    standardized = {name: _standardize_table(df, name, config) for name, df in tables.items()}

    # -------------------------------------------------------------------------
    # 1. Làm sạch & dịch danh mục sản phẩm (0% Null category)
    # -------------------------------------------------------------------------
    products = standardized["olist_products_dataset"].copy()
    translation = standardized["product_category_name_translation"].drop_duplicates("product_category_name")

    products["product_category_name"] = products["product_category_name"].fillna("unknown")
    products = products.merge(translation, on="product_category_name", how="left", validate="m:1")
    products["product_category_name_english"] = (
        products["product_category_name_english"]
        .fillna(products["product_category_name"].map(EXTRA_CATEGORY_MAP))
        .fillna(products["product_category_name"])
    )
    for num_col in ["product_name_length", "product_description_length", "product_photos_qty"]:
        if num_col in products.columns:
            products[num_col] = pd.to_numeric(products[num_col], errors="coerce").fillna(0).astype("int64")
    standardized["olist_products_dataset"] = products

    # -------------------------------------------------------------------------
    # 2. Dựng DIM_GEOLOCATION (Lọc tọa độ Brazil & khử trùng lặp bằng Median)
    # -------------------------------------------------------------------------
    geo = standardized["olist_geolocation_dataset"].copy()
    geo["geolocation_lat"] = pd.to_numeric(geo["geolocation_lat"], errors="coerce")
    geo["geolocation_lng"] = pd.to_numeric(geo["geolocation_lng"], errors="coerce")
    valid_geo = geo[
        geo["geolocation_lat"].between(-34.5, 6.0) & geo["geolocation_lng"].between(-74.5, -33.5)
    ]

    dim_geolocation = (
        valid_geo.groupby("geolocation_zip_code_prefix", as_index=False)
        .agg(
            latitude=("geolocation_lat", "median"),
            longitude=("geolocation_lng", "median"),
            city=("geolocation_city", _mode_or_first),
            state=("geolocation_state", _mode_or_first),
        )
        .rename(columns={"geolocation_zip_code_prefix": "zip_code_prefix"})
    )
    dim_geolocation["latitude"] = dim_geolocation["latitude"].round(6)
    dim_geolocation["longitude"] = dim_geolocation["longitude"].round(6)
    standardized["dim_geolocation"] = dim_geolocation

    # -------------------------------------------------------------------------
    # 3. Dựng DIM_CUSTOMER & DIM_SELLER (Kèm Surrogate Key + Tọa độ)
    # -------------------------------------------------------------------------
    cust = standardized["olist_customers_dataset"].sort_values("customer_id").reset_index(drop=True)
    dim_customer = cust[[
        "customer_id", "customer_unique_id", "customer_zip_code_prefix", "customer_city", "customer_state"
    ]].merge(
        dim_geolocation[["zip_code_prefix", "latitude", "longitude"]].rename(
            columns={"zip_code_prefix": "customer_zip_code_prefix", "latitude": "customer_lat", "longitude": "customer_lng"}
        ),
        on="customer_zip_code_prefix",
        how="left",
    )
    dim_customer.insert(0, "customer_key", np.arange(1, len(dim_customer) + 1, dtype="int64"))
    standardized["dim_customer"] = dim_customer

    sell = standardized["olist_sellers_dataset"].sort_values("seller_id").reset_index(drop=True)
    dim_seller = sell[[
        "seller_id", "seller_zip_code_prefix", "seller_city", "seller_state"
    ]].merge(
        dim_geolocation[["zip_code_prefix", "latitude", "longitude"]].rename(
            columns={"zip_code_prefix": "seller_zip_code_prefix", "latitude": "seller_lat", "longitude": "seller_lng"}
        ),
        on="seller_zip_code_prefix",
        how="left",
    )
    dim_seller.insert(0, "seller_key", np.arange(1, len(dim_seller) + 1, dtype="int64"))
    standardized["dim_seller"] = dim_seller

    # -------------------------------------------------------------------------
    # 4. Dựng DIM_PRODUCT
    # -------------------------------------------------------------------------
    prod_sorted = products.sort_values("product_id").reset_index(drop=True)
    dim_product = prod_sorted[[
        "product_id",
        "product_category_name",
        "product_category_name_english",
        "product_name_length",
        "product_description_length",
        "product_photos_qty",
        "product_weight_g",
        "product_length_cm",
        "product_height_cm",
        "product_width_cm",
    ]].copy()
    dim_product["dq_invalid_weight"] = pd.to_numeric(dim_product["product_weight_g"], errors="coerce").fillna(0) <= 0
    dim_product.insert(0, "product_key", np.arange(1, len(dim_product) + 1, dtype="int64"))
    standardized["dim_product"] = dim_product

    # -------------------------------------------------------------------------
    # 5. Dựng DIM_DATE (Khóa YYYYMMDD, bao phủ cả ngày giao thực tế & dự kiến)
    # -------------------------------------------------------------------------
    orders = standardized["olist_orders_dataset"]
    min_date = orders["order_purchase_timestamp"].min().normalize()
    max_date = max(
        orders["order_purchase_timestamp"].max(),
        orders["order_delivered_customer_date"].max(),
        orders["order_estimated_delivery_date"].max(),
    ).normalize()
    cal = pd.date_range(start=min_date, end=max_date, freq="D")

    dim_date = pd.DataFrame({
        "date_key": cal.strftime("%Y%m%d").astype("int32"),
        "full_date": cal.date,
        "year": cal.year.astype("int16"),
        "quarter": cal.quarter.astype("int8"),
        "quarter_name": "Q" + cal.quarter.astype(str),
        "month": cal.month.astype("int8"),
        "month_name": cal.strftime("%B"),
        "year_month": cal.strftime("%Y-%m"),
        "day": cal.day.astype("int8"),
        "day_of_week": cal.isocalendar().day.to_numpy(dtype="int8"),
        "day_name": cal.strftime("%A"),
        "is_weekend": cal.dayofweek.isin([5, 6]),
    })
    standardized["dim_date"] = dim_date

    # -------------------------------------------------------------------------
    # 6. Dựng FACT_ORDERS (Cấp đơn hàng - Chống NaN & Fan-out Trap)
    # -------------------------------------------------------------------------
    items = standardized["olist_order_items_dataset"]
    payments = standardized["olist_order_payments_dataset"]
    reviews = standardized["olist_order_reviews_dataset"]

    item_agg = items.groupby("order_id", as_index=False).agg(
        item_count=("order_item_id", "count"),
        item_revenue=("price", "sum"),
        item_freight=("freight_value", "sum"),
    )

    primary_pay = (
        payments.sort_values(["payment_value", "payment_sequential"], ascending=[False, True])
        .drop_duplicates("order_id")[["order_id", "payment_type"]]
        .rename(columns={"payment_type": "primary_payment_type"})
    )
    payment_agg = (
        payments.groupby("order_id", as_index=False)
        .agg(
            payment_total=("payment_value", "sum"),
            payment_count=("payment_sequential", "count"),
            max_installments=("payment_installments", "max"),
        )
        .merge(primary_pay, on="order_id", how="left")
    )

    reviews_work = reviews.copy()
    reviews_work["has_comment"] = reviews_work["review_comment_message"].fillna("").str.strip() != ""
    review_agg = reviews_work.groupby("order_id", as_index=False).agg(
        review_count=("review_id", "count"),
        avg_review_score=("review_score", "mean"),
        has_review_comment=("has_comment", "max"),
    )
    review_agg["avg_review_score"] = review_agg["avg_review_score"].round(2)

    order_fact = (
        orders.drop(columns=["_source_file", "_source_row"], errors="ignore")
        .merge(dim_customer[["customer_id", "customer_key"]], on="customer_id", how="left", validate="1:1")
        .merge(item_agg, on="order_id", how="left", validate="1:1")
        .merge(payment_agg, on="order_id", how="left", validate="1:1")
        .merge(review_agg, on="order_id", how="left", validate="1:1")
    )

    order_fact["purchase_date_key"] = order_fact["order_purchase_timestamp"].dt.strftime("%Y%m%d").astype("int32")

    # Điền 0 cho các đơn không có item/payment để tránh NaN làm hỏng phép cộng/trừ
    for col in ["item_count", "payment_count", "max_installments", "review_count"]:
        order_fact[col] = order_fact[col].fillna(0).astype("int32")
    for col in ["item_revenue", "item_freight", "payment_total"]:
        order_fact[col] = order_fact[col].fillna(0.0).round(2)

    order_fact["primary_payment_type"] = order_fact["primary_payment_type"].fillna("unknown")
    order_fact["has_review_comment"] = order_fact["has_review_comment"].fillna(False)
    order_fact["order_total_items_freight"] = (order_fact["item_revenue"] + order_fact["item_freight"]).round(2)
    order_fact["payment_reconciliation_diff"] = (
        order_fact["payment_total"] - order_fact["order_total_items_freight"]
    ).round(2)

    # Chỉ số giao hàng & Cờ chất lượng dữ liệu
    order_fact["actual_delivery_days"] = (
        (order_fact["order_delivered_customer_date"] - order_fact["order_purchase_timestamp"]).dt.total_seconds() / 86400.0
    ).round(2)
    order_fact["estimated_delivery_days"] = (
        (order_fact["order_estimated_delivery_date"] - order_fact["order_purchase_timestamp"]).dt.total_seconds() / 86400.0
    ).round(2)
    order_fact["delivery_delay_days"] = (
        (order_fact["order_delivered_customer_date"] - order_fact["order_estimated_delivery_date"]).dt.total_seconds() / 86400.0
    ).round(2)

    order_fact["is_delivered"] = (order_fact["order_status"] == "delivered") & order_fact["order_delivered_customer_date"].notna()
    order_fact["is_late_delivery"] = (order_fact["delivery_delay_days"] > 0).fillna(False)

    timeline_err = (
        (order_fact["order_approved_at"] < order_fact["order_purchase_timestamp"])
        | (order_fact["order_delivered_carrier_date"] < order_fact["order_approved_at"])
        | (order_fact["order_delivered_customer_date"] < order_fact["order_delivered_carrier_date"])
    ).fillna(False)
    order_fact["dq_timeline_error"] = timeline_err
    order_fact["dq_payment_mismatch"] = order_fact["payment_reconciliation_diff"].abs() > 1.0

    standardized["fact_orders"] = order_fact

    # -------------------------------------------------------------------------
    # 7. Dựng FACT_ORDER_ITEMS (Chuẩn Star Schema: chỉ lưu Keys + Measures)
    # -------------------------------------------------------------------------
    item_fact = (
        items.drop(columns=["_source_file", "_source_row"], errors="ignore")
        .merge(orders[["order_id", "customer_id", "order_status", "order_purchase_timestamp"]], on="order_id", how="left", validate="m:1")
        .merge(dim_customer[["customer_id", "customer_key", "customer_state", "customer_lat", "customer_lng"]], on="customer_id", how="left", validate="m:1")
        .merge(dim_seller[["seller_id", "seller_key", "seller_state", "seller_lat", "seller_lng"]], on="seller_id", how="left", validate="m:1")
        .merge(dim_product[["product_id", "product_key"]], on="product_id", how="left", validate="m:1")
    )

    item_fact["purchase_date_key"] = item_fact["order_purchase_timestamp"].dt.strftime("%Y%m%d").astype("int32")
    item_fact["is_delivered"] = item_fact["order_status"] == "delivered"
    item_fact["total_item_value"] = (item_fact["price"] + item_fact["freight_value"]).round(2)
    item_fact["is_same_state"] = item_fact["customer_state"] == item_fact["seller_state"]
    item_fact["distance_km"] = _haversine_km(
        item_fact["seller_lat"], item_fact["seller_lng"], item_fact["customer_lat"], item_fact["customer_lng"]
    )

    standardized["fact_order_items"] = item_fact[[
        "order_id",
        "order_item_id",
        "customer_key",
        "seller_key",
        "product_key",
        "purchase_date_key",
        "order_status",
        "is_delivered",
        "shipping_limit_date",
        "price",
        "freight_value",
        "total_item_value",
        "is_same_state",
        "distance_km",
    ]].copy()

    if not etl_log.empty:
        etl_log = etl_log.copy()
        etl_log["rows_standardized"] = etl_log["table"].map({k: len(v) for k, v in standardized.items()})
        etl_log["columns_after"] = etl_log["table"].map(
            {k: len([c for c in v.columns if c not in {"_source_file", "_source_row"}]) for k, v in standardized.items()}
        )
        etl_log["actions"] = etl_log["actions"].astype("string") + "; standardize text/dates/geo and build 7-table star schema"

    return standardized, etl_log