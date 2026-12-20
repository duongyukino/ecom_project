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

BRAZIL_REGION_MAP = {
    "SP": "Đông Nam", "RJ": "Đông Nam", "MG": "Đông Nam", "ES": "Đông Nam",
    "PR": "Miền Nam", "SC": "Miền Nam", "RS": "Miền Nam",
    "DF": "Trung Tây", "GO": "Trung Tây", "MT": "Trung Tây", "MS": "Trung Tây",
    "BA": "Đông Bắc", "PE": "Đông Bắc", "CE": "Đông Bắc", "RN": "Đông Bắc",
    "PB": "Đông Bắc", "AL": "Đông Bắc", "SE": "Đông Bắc", "PI": "Đông Bắc", "MA": "Đông Bắc",
    "AM": "Miền Bắc", "PA": "Miền Bắc", "TO": "Miền Bắc", "RO": "Miền Bắc",
    "AC": "Miền Bắc", "AP": "Miền Bắc", "RR": "Miền Bắc",
}


def _map_category_group(cat_en: str) -> str:
    c = str(cat_en).lower()
    if c in {"unknown", "nan", "none", ""}:
        return "Chưa phân loại"
    if any(k in c for k in ["health", "beauty", "perfum", "diaper"]):
        return "Sức khỏe & Làm đẹp"
    if any(k in c for k in ["bed_bath", "furniture", "housewares", "home_", "kitchen", "garden", "la_cuisine", "flower", "christmas"]):
        return "Nhà cửa & Đời sống"
    if any(k in c for k in ["computer", "telephon", "electronic", "audio", "console", "pc_gamer", "tablet", "cine_photo", "air_conditioning", "appliance"]):
        return "Điện tử & Công nghệ"
    if any(k in c for k in ["fashion", "luggage", "watches", "cool_stuff"]):
        return "Thời trang & Phụ kiện"
    if any(k in c for k in ["sport", "toys", "musical", "art", "party", "pet_shop"]):
        return "Thể thao & Giải trí"
    if any(k in c for k in ["baby"]):
        return "Mẹ & Bé"
    if any(k in c for k in ["auto"]):
        return "Ô tô & Xe máy"
    if any(k in c for k in ["construction", "costruction", "signaling", "security"]):
        return "Xây dựng & Dụng cụ"
    if any(k in c for k in ["book", "stationery", "cds_", "dvds_", "music"]):
        return "Sách & Văn phòng phẩm"
    if any(k in c for k in ["food", "drink", "market_place"]):
        return "Thực phẩm & Đồ uống"
    return "Công nghiệp & Dịch vụ"


def _strip_accents(val) -> str:
    """Chuẩn hóa chữ thường, bỏ dấu tiếng Bồ Đào Nha và xóa khoảng trắng thừa."""
    if pd.isna(val):
        return "unknown"
    text = unicodedata.normalize("NFKD", str(val))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return " ".join(text.lower().strip().split()) or "unknown"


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


def _to_date_key(ts_series: pd.Series) -> pd.Series:
    """Chuyển timestamp sang Smart Key YYYYMMDD (INT); giá trị NULL gán -1 (Unknown/TBD - Kimball p.231)."""
    formatted = ts_series.dt.strftime("%Y%m%d")
    return pd.to_numeric(formatted, errors="coerce").fillna(-1).astype("int32")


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
    """Chuẩn hóa 9 bảng nguồn và dựng trọn bộ Galaxy Schema chuẩn Kimball (9 Dimension + 4 Fact)."""
    config = load_rules()
    standardized = {name: _standardize_table(df, name, config) for name, df in tables.items()}

    orders = standardized["olist_orders_dataset"]
    items = standardized["olist_order_items_dataset"]
    payments = standardized["olist_order_payments_dataset"]
    reviews = standardized["olist_order_reviews_dataset"]
    customers = standardized["olist_customers_dataset"]
    sellers = standardized["olist_sellers_dataset"]

    # =========================================================================
    # 0. Làm sạch & dịch danh mục sản phẩm (loại sạch cột lineage trùng)
    # =========================================================================
    products = standardized["olist_products_dataset"].copy()
    translation = (
        standardized["product_category_name_translation"][
            ["product_category_name", "product_category_name_english"]
        ]
        .drop_duplicates("product_category_name")
    )
    products["product_category_name"] = products["product_category_name"].fillna("unknown")
    products = products.merge(translation, on="product_category_name", how="left", validate="m:1")
    products["product_category_name_english"] = (
        products["product_category_name_english"]
        .fillna(products["product_category_name"].map(EXTRA_CATEGORY_MAP))
        .fillna(products["product_category_name"])
    )
    for num_col in ["product_name_length", "product_description_length", "product_photos_qty"]:
        if num_col in products.columns:
            products[num_col] = pd.to_numeric(products[num_col], errors="coerce").fillna(0).astype("int32")
    standardized["olist_products_dataset"] = products

    # =========================================================================
    # DIM 1: DIM_DATE (Smart Key YYYYMMDD + dòng -1 Unknown/TBD theo Kimball p.231)
    # =========================================================================
    date_candidates = [
        orders["order_purchase_timestamp"].min(),
        orders["order_approved_at"].min(),
        reviews["review_creation_date"].min(),
    ]
    max_candidates = [
        orders["order_purchase_timestamp"].max(),
        orders["order_delivered_customer_date"].max(),
        orders["order_estimated_delivery_date"].max(),
        reviews["review_answer_timestamp"].max(),
    ]
    min_date = min(d for d in date_candidates if pd.notna(d)).normalize()
    max_date = max(d for d in max_candidates if pd.notna(d)).normalize()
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
        "week_of_year": cal.isocalendar().week.to_numpy(dtype="int8"),
        "day": cal.day.astype("int8"),
        "day_of_week": cal.isocalendar().day.to_numpy(dtype="int8"),
        "day_name": cal.strftime("%A"),
        "is_weekend": cal.dayofweek.isin([5, 6]).astype("int8"),
    })
    unknown_date = pd.DataFrame([{
        "date_key": np.int32(-1), "full_date": None, "year": np.int16(0),
        "quarter": np.int8(0), "quarter_name": "Unknown", "month": np.int8(0),
        "month_name": "Unknown", "year_month": "Unknown", "week_of_year": np.int8(0),
        "day": np.int8(0), "day_of_week": np.int8(0), "day_name": "Unknown",
        "is_weekend": np.int8(0),
    }])
    dim_date = pd.concat([unknown_date, dim_date], ignore_index=True)
    standardized["dim_date"] = dim_date

    # =========================================================================
    # DIM 2: DIM_TIME (24 khung giờ + dòng -1 Unknown theo Kimball p.84, p.357)
    # =========================================================================
    def _time_slot(h: int) -> str:
        if 0 <= h <= 5:
            return "Đêm (00h–05h)"
        if 6 <= h <= 11:
            return "Sáng (06h–11h)"
        if 12 <= h <= 14:
            return "Trưa (12h–14h)"
        if 15 <= h <= 18:
            return "Chiều (15h–18h)"
        return "Tối (19h–23h)"

    time_rows = [{
        "time_key": -1, "hour_24": -1, "hour_label": "Unknown",
        "time_slot": "Unknown", "is_peak_hour": 0, "is_etl_window": 0,
    }]
    for h in range(24):
        time_rows.append({
            "time_key": h,
            "hour_24": h,
            "hour_label": f"{h:02d}:00",
            "time_slot": _time_slot(h),
            "is_peak_hour": 1 if 10 <= h <= 22 else 0,
            "is_etl_window": 1 if 2 <= h <= 5 else 0,
        })
    dim_time = pd.DataFrame(time_rows)
    for c in ["time_key", "hour_24", "is_peak_hour", "is_etl_window"]:
        dim_time[c] = dim_time[c].astype("int16")
    standardized["dim_time"] = dim_time

    # =========================================================================
    # DIM 3: DIM_GEOGRAPHY (Hợp nhất geolocation + zip thiếu từ customers/sellers)
    # =========================================================================
    geo = standardized["olist_geolocation_dataset"].copy()
    geo["geolocation_lat"] = pd.to_numeric(geo["geolocation_lat"], errors="coerce")
    geo["geolocation_lng"] = pd.to_numeric(geo["geolocation_lng"], errors="coerce")
    valid_geo = geo[
        geo["geolocation_lat"].between(-34.5, 6.0) & geo["geolocation_lng"].between(-74.5, -33.5)
    ]
    geo_agg = (
        valid_geo.groupby("geolocation_zip_code_prefix", as_index=False)
        .agg(
            latitude=("geolocation_lat", "median"),
            longitude=("geolocation_lng", "median"),
            city=("geolocation_city", _mode_or_first),
            state=("geolocation_state", _mode_or_first),
        )
        .rename(columns={"geolocation_zip_code_prefix": "zip_code_prefix"})
    )

    # Bổ sung các mã zip của customers & sellers không có trong bảng geolocation để tránh mất FK
    cust_zips = (
        customers[["customer_zip_code_prefix", "customer_city", "customer_state"]]
        .rename(columns={"customer_zip_code_prefix": "zip_code_prefix", "customer_city": "city", "customer_state": "state"})
    )
    sell_zips = (
        sellers[["seller_zip_code_prefix", "seller_city", "seller_state"]]
        .rename(columns={"seller_zip_code_prefix": "zip_code_prefix", "seller_city": "city", "seller_state": "state"})
    )
    extra_zips = pd.concat([cust_zips, sell_zips], ignore_index=True).drop_duplicates("zip_code_prefix")
    missing_zips = extra_zips[~extra_zips["zip_code_prefix"].isin(geo_agg["zip_code_prefix"])].copy()
    missing_zips["latitude"] = np.nan
    missing_zips["longitude"] = np.nan

    dim_geography = (
        pd.concat([geo_agg, missing_zips[["zip_code_prefix", "latitude", "longitude", "city", "state"]]], ignore_index=True)
        .sort_values("zip_code_prefix")
        .reset_index(drop=True)
    )
    dim_geography["latitude"] = dim_geography["latitude"].round(6)
    dim_geography["longitude"] = dim_geography["longitude"].round(6)
    dim_geography["country"] = "Brazil"
    dim_geography["region"] = dim_geography["state"].map(BRAZIL_REGION_MAP).fillna("Khác")
    dim_geography.insert(0, "geo_key", np.arange(1, len(dim_geography) + 1, dtype="int32"))

    unknown_geo = pd.DataFrame([{
        "geo_key": np.int32(-1), "zip_code_prefix": "00000", "latitude": np.nan,
        "longitude": np.nan, "city": "unknown", "state": "NA",
        "country": "Brazil", "region": "Chưa xác định",
    }])
    dim_geography = pd.concat([unknown_geo, dim_geography], ignore_index=True)
    standardized["dim_geography"] = dim_geography

    zip_to_geo = dim_geography.set_index("zip_code_prefix")["geo_key"]
    zip_to_coords = dim_geography.set_index("zip_code_prefix")[["latitude", "longitude"]]

    # =========================================================================
    # DIM 4: DIM_CUSTOMER (ĐÚNG GRAIN 96.096 khách thực theo customer_unique_id + Unknown -1)
    # =========================================================================
    cust_ord = customers.merge(
        orders[["customer_id", "order_id", "order_purchase_timestamp"]],
        on="customer_id",
        how="left",
    )
    cust_stats = cust_ord.groupby("customer_unique_id", as_index=False).agg(
        first_order_date=("order_purchase_timestamp", "min"),
        last_order_date=("order_purchase_timestamp", "max"),
        total_orders=("order_id", "nunique"),
    )
    # SCD Type 1: lấy địa chỉ mới nhất của khách hàng
    cust_latest = (
        cust_ord.sort_values("order_purchase_timestamp", ascending=False)
        .drop_duplicates("customer_unique_id")[
            ["customer_unique_id", "customer_zip_code_prefix", "customer_city", "customer_state"]
        ]
    )
    dim_customer = (
        cust_latest.merge(cust_stats, on="customer_unique_id", how="left")
        .sort_values("customer_unique_id")
        .reset_index(drop=True)
    )
    dim_customer["customer_region"] = dim_customer["customer_state"].map(BRAZIL_REGION_MAP).fillna("Khác")
    dim_customer["first_order_month"] = dim_customer["first_order_date"].dt.strftime("%Y-%m").fillna("Unknown")
    dim_customer["customer_type"] = np.where(dim_customer["total_orders"] >= 2, "Khách mua lại", "Khách mua 1 lần")
    dim_customer["geo_key"] = dim_customer["customer_zip_code_prefix"].map(zip_to_geo).fillna(-1).astype("int32")
    dim_customer = dim_customer[[
        "customer_unique_id", "customer_zip_code_prefix", "customer_city",
        "customer_state", "customer_region", "geo_key",
        "first_order_month", "total_orders", "customer_type",
    ]].copy()
    dim_customer["total_orders"] = dim_customer["total_orders"].fillna(0).astype("int16")
    dim_customer.insert(0, "customer_key", np.arange(1, len(dim_customer) + 1, dtype="int32"))

    unknown_cust = pd.DataFrame([{
        "customer_key": np.int32(-1), "customer_unique_id": "UNKNOWN",
        "customer_zip_code_prefix": "00000", "customer_city": "unknown",
        "customer_state": "NA", "customer_region": "Chưa xác định",
        "geo_key": np.int32(-1), "first_order_month": "Unknown",
        "total_orders": np.int16(0), "customer_type": "Unknown",
    }])
    dim_customer = pd.concat([unknown_cust, dim_customer], ignore_index=True)
    standardized["dim_customer"] = dim_customer

    # Lookup map: customer_id (OLTP) -> (customer_key, customer_geo_key, customer_state, zip)
    cust_lookup = customers[["customer_id", "customer_unique_id", "customer_zip_code_prefix", "customer_state"]].merge(
        dim_customer[["customer_unique_id", "customer_key"]], on="customer_unique_id", how="left"
    )
    cust_lookup["customer_geo_key"] = cust_lookup["customer_zip_code_prefix"].map(zip_to_geo).fillna(-1).astype("int32")
    cust_lookup = cust_lookup.merge(
        zip_to_coords.rename(columns={"latitude": "customer_lat", "longitude": "customer_lng"}),
        left_on="customer_zip_code_prefix", right_index=True, how="left",
    )

    # =========================================================================
    # DIM 5: DIM_SELLER (3.095 shop + Unknown -1 + phân hạng Pareto ABC)
    # =========================================================================
    sell_rev = items.groupby("seller_id", as_index=False).agg(seller_total_revenue=("price", "sum"))
    sell_rev = sell_rev.sort_values("seller_total_revenue", ascending=False).reset_index(drop=True)
    sell_rev["cum_pct"] = sell_rev["seller_total_revenue"].cumsum() / max(1.0, sell_rev["seller_total_revenue"].sum()) * 100
    sell_rev["seller_abc_tier"] = np.where(
        sell_rev["cum_pct"] <= 80.0, "Nhóm A (Top 80% DT)",
        np.where(sell_rev["cum_pct"] <= 95.0, "Nhóm B (80–95% DT)", "Nhóm C (5% DT cuối)")
    )

    dim_seller = (
        sellers[["seller_id", "seller_zip_code_prefix", "seller_city", "seller_state"]]
        .merge(sell_rev[["seller_id", "seller_total_revenue", "seller_abc_tier"]], on="seller_id", how="left")
        .sort_values("seller_id")
        .reset_index(drop=True)
    )
    dim_seller["seller_region"] = dim_seller["seller_state"].map(BRAZIL_REGION_MAP).fillna("Khác")
    dim_seller["seller_total_revenue"] = dim_seller["seller_total_revenue"].fillna(0.0).round(2)
    dim_seller["seller_abc_tier"] = dim_seller["seller_abc_tier"].fillna("Nhóm C (5% DT cuối)")
    dim_seller["geo_key"] = dim_seller["seller_zip_code_prefix"].map(zip_to_geo).fillna(-1).astype("int32")
    dim_seller.insert(0, "seller_key", np.arange(1, len(dim_seller) + 1, dtype="int32"))

    unknown_sell = pd.DataFrame([{
        "seller_key": np.int32(-1), "seller_id": "UNKNOWN",
        "seller_zip_code_prefix": "00000", "seller_city": "unknown",
        "seller_state": "NA", "seller_total_revenue": 0.0,
        "seller_abc_tier": "Unknown", "seller_region": "Chưa xác định",
        "geo_key": np.int32(-1),
    }])
    dim_seller = pd.concat([unknown_sell, dim_seller], ignore_index=True)
    standardized["dim_seller"] = dim_seller

    sell_lookup = dim_seller[dim_seller["seller_key"] > 0][
        ["seller_id", "seller_key", "seller_zip_code_prefix", "seller_state", "geo_key"]
    ].rename(columns={"geo_key": "seller_geo_key"}).merge(
        zip_to_coords.rename(columns={"latitude": "seller_lat", "longitude": "seller_lng"}),
        left_on="seller_zip_code_prefix", right_index=True, how="left",
    )

    # =========================================================================
    # DIM 6: DIM_PRODUCT (32.951 SP + Unknown -1 + phân cấp category_group + weight_band)
    # =========================================================================
    prod_sorted = products.sort_values("product_id").reset_index(drop=True)
    dim_product = prod_sorted[[
        "product_id", "product_category_name", "product_category_name_english",
        "product_name_length", "product_description_length", "product_photos_qty",
        "product_weight_g", "product_length_cm", "product_height_cm", "product_width_cm",
    ]].copy()
    dim_product["category_group"] = dim_product["product_category_name_english"].map(_map_category_group)
    w_num = pd.to_numeric(dim_product["product_weight_g"], errors="coerce")
    dim_product["volume_cm3"] = (
        pd.to_numeric(dim_product["product_length_cm"], errors="coerce")
        * pd.to_numeric(dim_product["product_height_cm"], errors="coerce")
        * pd.to_numeric(dim_product["product_width_cm"], errors="coerce")
    ).round(1)
    dim_product["weight_band"] = pd.cut(
        w_num.fillna(-1),
        bins=[-np.inf, 0, 500, 2000, 10000, np.inf],
        labels=["Không hợp lệ/Thiếu", "Nhẹ (≤0,5kg)", "Trung bình (0,5–2kg)", "Nặng (2–10kg)", "Rất nặng (>10kg)"],
    ).astype(str)
    dim_product["dq_invalid_weight"] = (w_num.fillna(0) <= 0).astype("int8")
    dim_product.insert(0, "product_key", np.arange(1, len(dim_product) + 1, dtype="int32"))

    unknown_prod = pd.DataFrame([{
        "product_key": np.int32(-1), "product_id": "UNKNOWN",
        "product_category_name": "unknown", "product_category_name_english": "unknown",
        "product_name_length": np.int32(0), "product_description_length": np.int32(0),
        "product_photos_qty": np.int32(0), "product_weight_g": np.nan,
        "product_length_cm": np.nan, "product_height_cm": np.nan, "product_width_cm": np.nan,
        "category_group": "Chưa phân loại", "volume_cm3": np.nan,
        "weight_band": "Không hợp lệ/Thiếu", "dq_invalid_weight": np.int8(1),
    }])
    dim_product = pd.concat([unknown_prod, dim_product], ignore_index=True)
    standardized["dim_product"] = dim_product

    # =========================================================================
    # DIM 7: DIM_ORDER_STATUS (8 trạng thái + Unknown -1)
    # =========================================================================
    status_meta = [
        (-1, "unknown", "Chưa xác định", 0),
        (1, "created", "Đang xử lý", 0),
        (2, "approved", "Đang xử lý", 0),
        (3, "invoiced", "Đang xử lý", 0),
        (4, "processing", "Đang xử lý", 0),
        (5, "shipped", "Đang giao", 0),
        (6, "delivered", "Hoàn tất", 1),
        (7, "canceled", "Hủy / Hết hàng", 0),
        (8, "unavailable", "Hủy / Hết hàng", 0),
    ]
    dim_order_status = pd.DataFrame(
        status_meta, columns=["status_key", "order_status", "status_group", "is_completed_status"]
    )
    dim_order_status["status_key"] = dim_order_status["status_key"].astype("int16")
    dim_order_status["is_completed_status"] = dim_order_status["is_completed_status"].astype("int8")
    standardized["dim_order_status"] = dim_order_status
    status_to_key = dim_order_status.set_index("order_status")["status_key"]

    # =========================================================================
    # DIM 8: DIM_PAYMENT_TYPE (5 phương thức + Unknown -1)
    # =========================================================================
    pay_meta = [
        (-1, "unknown", "Chưa xác định", 0),
        (1, "credit_card", "Thẻ tín dụng", 1),
        (2, "boleto", "Hóa đơn / Tiền mặt", 0),
        (3, "voucher", "Phiếu giảm giá", 0),
        (4, "debit_card", "Thẻ ghi nợ", 0),
        (5, "not_defined", "Chưa xác định", 0),
    ]
    dim_payment_type = pd.DataFrame(
        pay_meta, columns=["payment_type_key", "payment_type", "payment_group", "allow_installment"]
    )
    dim_payment_type["payment_type_key"] = dim_payment_type["payment_type_key"].astype("int16")
    dim_payment_type["allow_installment"] = dim_payment_type["allow_installment"].astype("int8")
    standardized["dim_payment_type"] = dim_payment_type
    paytype_to_key = dim_payment_type.set_index("payment_type")["payment_type_key"]

    # =========================================================================
    # DIM 9: DIM_REVIEW_SCORE (5 mức điểm 1–5 + Unknown -1)
    # =========================================================================
    rev_meta = [
        (-1, -1, "Chưa đánh giá", "Chưa xác định"),
        (1, 1, "1 sao - Rất tệ", "Tiêu cực (1–2★)"),
        (2, 2, "2 sao - Tệ", "Tiêu cực (1–2★)"),
        (3, 3, "3 sao - Bình thường", "Trung lập (3★)"),
        (4, 4, "4 sao - Tốt", "Tích cực (4–5★)"),
        (5, 5, "5 sao - Rất tốt", "Tích cực (4–5★)"),
    ]
    dim_review_score = pd.DataFrame(
        rev_meta, columns=["review_score_key", "review_score_value", "score_label", "sentiment_group"]
    )
    dim_review_score["review_score_key"] = dim_review_score["review_score_key"].astype("int16")
    dim_review_score["review_score_value"] = dim_review_score["review_score_value"].astype("int16")
    standardized["dim_review_score"] = dim_review_score

    # =========================================================================
    # FACT 1: FACT_ORDER_ITEMS (Transaction Fact — 112.650 dòng)
    # =========================================================================
    ord_ctx = orders[[
        "order_id", "customer_id", "order_status",
        "order_purchase_timestamp", "order_delivered_carrier_date",
    ]].copy()

    fact_items = (
        items.drop(columns=["_source_file", "_source_row"], errors="ignore")
        .merge(ord_ctx, on="order_id", how="left", validate="m:1")
        .merge(
            cust_lookup[["customer_id", "customer_key", "customer_geo_key", "customer_state", "customer_lat", "customer_lng"]],
            on="customer_id", how="left", validate="m:1",
        )
        .merge(
            sell_lookup[["seller_id", "seller_key", "seller_geo_key", "seller_state", "seller_lat", "seller_lng"]],
            on="seller_id", how="left", validate="m:1",
        )
        .merge(dim_product[dim_product["product_key"] > 0][["product_id", "product_key"]], on="product_id", how="left", validate="m:1")
    )

    fact_items["purchase_date_key"] = _to_date_key(fact_items["order_purchase_timestamp"])
    fact_items["purchase_time_key"] = fact_items["order_purchase_timestamp"].dt.hour.fillna(-1).astype("int16")
    fact_items["status_key"] = fact_items["order_status"].map(status_to_key).fillna(-1).astype("int16")
    fact_items["customer_key"] = fact_items["customer_key"].fillna(-1).astype("int32")
    fact_items["customer_geo_key"] = fact_items["customer_geo_key"].fillna(-1).astype("int32")
    fact_items["seller_key"] = fact_items["seller_key"].fillna(-1).astype("int32")
    fact_items["seller_geo_key"] = fact_items["seller_geo_key"].fillna(-1).astype("int32")
    fact_items["product_key"] = fact_items["product_key"].fillna(-1).astype("int32")

    fact_items["item_qty"] = np.int8(1)
    fact_items["price"] = pd.to_numeric(fact_items["price"], errors="coerce").round(2)
    fact_items["freight_value"] = pd.to_numeric(fact_items["freight_value"], errors="coerce").round(2)
    fact_items["total_item_value"] = (fact_items["price"] + fact_items["freight_value"]).round(2)
    fact_items["freight_ratio"] = np.where(
        fact_items["total_item_value"] > 0,
        (fact_items["freight_value"] / fact_items["total_item_value"]).round(4),
        0.0,
    )
    fact_items["distance_km"] = _haversine_km(
        fact_items["seller_lat"], fact_items["seller_lng"],
        fact_items["customer_lat"], fact_items["customer_lng"],
    )
    fact_items["is_same_state"] = (fact_items["customer_state"] == fact_items["seller_state"]).astype("int8")
    fact_items["is_seller_late"] = (
        fact_items["order_delivered_carrier_date"].notna()
        & fact_items["shipping_limit_date"].notna()
        & (fact_items["order_delivered_carrier_date"] > fact_items["shipping_limit_date"])
    ).astype("int8")

    standardized["fact_order_items"] = fact_items[[
        "order_id", "order_item_id",
        "purchase_date_key", "purchase_time_key",
        "customer_key", "customer_geo_key",
        "seller_key", "seller_geo_key",
        "product_key", "status_key",
        "item_qty", "price", "freight_value", "total_item_value",
        "freight_ratio", "distance_km", "is_same_state", "is_seller_late",
    ]].copy()

    # =========================================================================
    # FACT 2: FACT_ORDER_FULFILLMENT (Accumulating Snapshot Fact — 99.441 dòng, Kimball Fig. 6-19)
    # =========================================================================
    item_order_agg = items.groupby("order_id", as_index=False).agg(
        item_count=("order_item_id", "count"),
        order_items_price=("price", "sum"),
        order_freight_value=("freight_value", "sum"),
        earliest_shipping_limit=("shipping_limit_date", "min"),
    )
    pay_order_agg = payments.groupby("order_id", as_index=False).agg(
        order_payment_total=("payment_value", "sum"),
    )

    f_ord = (
        orders.drop(columns=["_source_file", "_source_row"], errors="ignore")
        .merge(cust_lookup[["customer_id", "customer_key", "customer_geo_key"]], on="customer_id", how="left", validate="1:1")
        .merge(item_order_agg, on="order_id", how="left", validate="1:1")
        .merge(pay_order_agg, on="order_id", how="left", validate="1:1")
    )

    f_ord["customer_key"] = f_ord["customer_key"].fillna(-1).astype("int32")
    f_ord["customer_geo_key"] = f_ord["customer_geo_key"].fillna(-1).astype("int32")
    f_ord["status_key"] = f_ord["order_status"].map(status_to_key).fillna(-1).astype("int16")

    # 5 mốc Role-playing date keys (NULL -> -1 Unknown/TBD)
    f_ord["purchase_date_key"] = _to_date_key(f_ord["order_purchase_timestamp"])
    f_ord["approved_date_key"] = _to_date_key(f_ord["order_approved_at"])
    f_ord["carrier_date_key"] = _to_date_key(f_ord["order_delivered_carrier_date"])
    f_ord["delivered_date_key"] = _to_date_key(f_ord["order_delivered_customer_date"])
    f_ord["estimated_date_key"] = _to_date_key(f_ord["order_estimated_delivery_date"])
    f_ord["purchase_time_key"] = f_ord["order_purchase_timestamp"].dt.hour.fillna(-1).astype("int16")

    # Lag Calculations (Kimball p.232)
    f_ord["approval_hours"] = ((f_ord["order_approved_at"] - f_ord["order_purchase_timestamp"]).dt.total_seconds() / 3600.0).round(2)
    f_ord["seller_handling_days"] = ((f_ord["order_delivered_carrier_date"] - f_ord["order_approved_at"]).dt.total_seconds() / 86400.0).round(2)
    f_ord["carrier_transit_days"] = ((f_ord["order_delivered_customer_date"] - f_ord["order_delivered_carrier_date"]).dt.total_seconds() / 86400.0).round(2)
    f_ord["actual_delivery_days"] = ((f_ord["order_delivered_customer_date"] - f_ord["order_purchase_timestamp"]).dt.total_seconds() / 86400.0).round(2)
    f_ord["estimated_delivery_days"] = ((f_ord["order_estimated_delivery_date"] - f_ord["order_purchase_timestamp"]).dt.total_seconds() / 86400.0).round(2)
    f_ord["delivery_delay_days"] = ((f_ord["order_delivered_customer_date"] - f_ord["order_estimated_delivery_date"]).dt.total_seconds() / 86400.0).round(2)

    f_ord["item_count"] = f_ord["item_count"].fillna(0).astype("int16")
    f_ord["order_items_price"] = f_ord["order_items_price"].fillna(0.0).round(2)
    f_ord["order_freight_value"] = f_ord["order_freight_value"].fillna(0.0).round(2)
    f_ord["order_gmv"] = (f_ord["order_items_price"] + f_ord["order_freight_value"]).round(2)
    f_ord["order_payment_total"] = f_ord["order_payment_total"].fillna(0.0).round(2)
    f_ord["payment_reconciliation_diff"] = (f_ord["order_payment_total"] - f_ord["order_gmv"]).round(2)

    f_ord["is_delivered"] = ((f_ord["order_status"] == "delivered") & f_ord["order_delivered_customer_date"].notna()).astype("int8")
    f_ord["is_late_delivery"] = ((f_ord["is_delivered"] == 1) & (f_ord["delivery_delay_days"] > 0)).astype("int8")
    f_ord["is_canceled"] = f_ord["order_status"].isin(["canceled", "unavailable"]).astype("int8")
    f_ord["is_seller_late"] = (
        f_ord["order_delivered_carrier_date"].notna()
        & f_ord["earliest_shipping_limit"].notna()
        & (f_ord["order_delivered_carrier_date"] > f_ord["earliest_shipping_limit"])
    ).astype("int8")

    timeline_err = (
        (f_ord["order_approved_at"] < f_ord["order_purchase_timestamp"])
        | (f_ord["order_delivered_carrier_date"] < f_ord["order_approved_at"])
        | (f_ord["order_delivered_customer_date"] < f_ord["order_delivered_carrier_date"])
    ).fillna(False)
    f_ord["dq_timeline_error"] = timeline_err.astype("int8")
    f_ord["dq_payment_mismatch"] = (f_ord["payment_reconciliation_diff"].abs() > 1.0).astype("int8")

    standardized["fact_order_fulfillment"] = f_ord[[
        "order_id", "customer_key", "customer_geo_key", "status_key",
        "purchase_date_key", "approved_date_key", "carrier_date_key",
        "delivered_date_key", "estimated_date_key", "purchase_time_key",
        "item_count", "order_items_price", "order_freight_value", "order_gmv",
        "order_payment_total", "payment_reconciliation_diff",
        "approval_hours", "seller_handling_days", "carrier_transit_days",
        "actual_delivery_days", "estimated_delivery_days", "delivery_delay_days",
        "is_delivered", "is_late_delivery", "is_canceled", "is_seller_late",
        "dq_timeline_error", "dq_payment_mismatch",
    ]].copy()

    # =========================================================================
    # FACT 3: FACT_PAYMENTS (Transaction Fact — 103.886 lượt thanh toán)
    # =========================================================================
    ord_pay_ctx = orders[["order_id", "customer_id", "order_status", "order_purchase_timestamp"]]
    f_pay = (
        payments.drop(columns=["_source_file", "_source_row"], errors="ignore")
        .merge(ord_pay_ctx, on="order_id", how="left", validate="m:1")
        .merge(cust_lookup[["customer_id", "customer_key", "customer_geo_key"]], on="customer_id", how="left", validate="m:1")
    )
    f_pay["purchase_date_key"] = _to_date_key(f_pay["order_purchase_timestamp"])
    f_pay["customer_key"] = f_pay["customer_key"].fillna(-1).astype("int32")
    f_pay["customer_geo_key"] = f_pay["customer_geo_key"].fillna(-1).astype("int32")
    f_pay["status_key"] = f_pay["order_status"].map(status_to_key).fillna(-1).astype("int16")
    f_pay["payment_type_key"] = f_pay["payment_type"].map(paytype_to_key).fillna(-1).astype("int16")
    f_pay["payment_sequential"] = pd.to_numeric(f_pay["payment_sequential"], errors="coerce").fillna(1).astype("int16")
    f_pay["payment_installments"] = pd.to_numeric(f_pay["payment_installments"], errors="coerce").fillna(1).astype("int16")
    f_pay["dq_payment_flag"] = (
        (f_pay["payment_type"] == "not_defined")
        | (f_pay["payment_value"] <= 0)
        | (f_pay["payment_installments"] <= 0)
    ).astype("int8")
    # Chuẩn hóa số kỳ trả góp 0 -> 1 nhưng vẫn lưu cờ dq_payment_flag = 1 để truy vết
    f_pay["payment_installments"] = f_pay["payment_installments"].clip(lower=1).astype("int16")
    f_pay["is_installment"] = (f_pay["payment_installments"] > 1).astype("int8")
    f_pay["payment_value"] = pd.to_numeric(f_pay["payment_value"], errors="coerce").fillna(0.0).round(2)

    standardized["fact_payments"] = f_pay[[
        "order_id", "payment_sequential",
        "purchase_date_key", "customer_key", "customer_geo_key",
        "status_key", "payment_type_key",
        "payment_installments", "is_installment", "payment_value",
        "dq_payment_flag",
    ]].copy()

    # =========================================================================
    # FACT 4: FACT_REVIEWS (Transaction Fact — 99.224 lượt đánh giá, có surrogate review_key)
    # =========================================================================
    f_rev = (
        reviews.drop(columns=["_source_file", "_source_row"], errors="ignore")
        .merge(ord_pay_ctx, on="order_id", how="left", validate="m:1")
        .merge(cust_lookup[["customer_id", "customer_key", "customer_geo_key"]], on="customer_id", how="left", validate="m:1")
        .reset_index(drop=True)
    )
    f_rev.insert(0, "review_key", np.arange(1, len(f_rev) + 1, dtype="int32"))
    f_rev["creation_date_key"] = _to_date_key(f_rev["review_creation_date"])
    f_rev["answer_date_key"] = _to_date_key(f_rev["review_answer_timestamp"])
    f_rev["customer_key"] = f_rev["customer_key"].fillna(-1).astype("int32")
    f_rev["customer_geo_key"] = f_rev["customer_geo_key"].fillna(-1).astype("int32")
    f_rev["status_key"] = f_rev["order_status"].map(status_to_key).fillna(-1).astype("int16")
    f_rev["review_score"] = pd.to_numeric(f_rev["review_score"], errors="coerce").fillna(-1).astype("int8")
    f_rev["review_score_key"] = f_rev["review_score"].where(f_rev["review_score"].between(1, 5), -1).astype("int16")

    title_str = f_rev["review_comment_title"].fillna("").astype(str).str.strip()
    msg_str = f_rev["review_comment_message"].fillna("").astype(str).str.strip()
    f_rev["has_title"] = (title_str != "").astype("int8")
    f_rev["has_comment"] = (msg_str != "").astype("int8")
    f_rev["comment_length"] = msg_str.str.len().astype("int32")
    f_rev["response_hours"] = (
        (f_rev["review_answer_timestamp"] - f_rev["review_creation_date"]).dt.total_seconds() / 3600.0
    ).round(2)
    f_rev["is_negative_review"] = f_rev["review_score"].isin([1, 2]).astype("int8")

    standardized["fact_reviews"] = f_rev[[
        "review_key", "review_id", "order_id",
        "creation_date_key", "answer_date_key",
        "customer_key", "customer_geo_key", "status_key", "review_score_key",
        "review_score", "has_title", "has_comment", "comment_length",
        "response_hours", "is_negative_review",
    ]].copy()

    if not etl_log.empty:
        etl_log = etl_log.copy()
        etl_log["rows_standardized"] = etl_log["table"].map({k: len(v) for k, v in standardized.items()})
        etl_log["columns_after"] = etl_log["table"].map(
            {k: len([c for c in v.columns if c not in {"_source_file", "_source_row"}]) for k, v in standardized.items()}
        )
        etl_log["actions"] = etl_log["actions"].astype("string") + "; standardize 9 source tables and build Kimball Galaxy Schema (9 Dim + 4 Fact)"

    return standardized, etl_log
