from __future__ import annotations

import pandas as pd

from src.config import load_rules


def _rule_mask(s: pd.Series, operator: str, value) -> pd.Series:
    if operator == "gt": return s <= value
    if operator == "ge": return s < value
    if operator == "lt": return s >= value
    if operator == "le": return s > value
    if operator == "equals": return s != value
    if operator == "not_equals": return s == value
    if operator == "between": return ~s.between(value[0], value[1])
    raise ValueError(f"Operator không hỗ trợ: {operator}")


def validate(tables: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, dict[str, pd.DataFrame]]:
    """Run configured and relational rules. Only critical structural rows are rejected later."""
    config = load_rules()
    results, row_flags = [], {name: pd.Series(False, index=df.index) for name, df in tables.items()}
    for name, df in tables.items():
        for col in config["required_columns"].get(name, []):
            missing_col = col not in df.columns
            count = len(df) if missing_col else int(df[col].isna().sum())
            is_key=col in config["primary_keys"].get(name, [])
            results.append({"rule_id": f"REQUIRED_{name}_{col}", "table": name, "column": col, "rule": "cột bắt buộc tồn tại và không null", "severity": "error" if is_key or missing_col else "warning", "violations": count, "violation_pct": round(100*count/max(1,len(df)),4), "description": "Thiếu cột" if missing_col else "Null trong trường bắt buộc", "action": "reject row when key field is missing" if is_key else "flag null; retain row"})
            if not missing_col and col in config["primary_keys"].get(name, []):
                row_flags[name] |= df[col].isna()
        for rule in config["business_rules"]:
            if rule["table"] != name or rule["column"] not in df: continue
            mask = _rule_mask(df[rule["column"]], rule["operator"], rule["value"]).fillna(False)
            results.append({"rule_id": rule["id"], "table": name, "column": rule["column"], "rule": rule["description"], "severity": rule["severity"], "violations": int(mask.sum()), "violation_pct": round(100*mask.mean(),4), "description": rule["description"], "action": "flag; keep source record"})
    for name, keys in config["primary_keys"].items():
        if not keys or name not in tables: continue
        df = tables[name]
        if not set(keys).issubset(df.columns): continue
        dup = df.duplicated(keys, keep="first")
        results.append({"rule_id": f"PRIMARY_KEY_UNIQUE_{name}", "table": name, "column": ",".join(keys), "rule": "primary key duy nhất", "severity": "error", "violations": int(dup.sum()), "violation_pct": round(100*dup.mean(),4), "description": f"PK={keys}", "action": "reject subsequent rows with duplicated primary key"})
        row_flags[name] |= dup
    for child, col, parent, pcol in config["foreign_keys"]:
        if child not in tables or parent not in tables: continue
        if col not in tables[child].columns or pcol not in tables[parent].columns: continue
        mask = ~tables[child][col].isin(tables[parent][pcol]) & tables[child][col].notna()
        results.append({"rule_id": f"FK_{child}_{col}_{parent}_{pcol}", "table": child, "column": col, "rule": f"FK {child}.{col} -> {parent}.{pcol}", "severity": "warning", "violations": int(mask.sum()), "violation_pct": round(100*mask.mean(),4), "description": "Bản ghi mồ côi", "action": "flag; preserve for audit"})
    # Enumerations and state-domain validity.
    for field, allowed in config.get("allowed_values", {}).items():
        table,col=field.split(".")
        if table not in tables or col not in tables[table].columns: continue
        df=tables[table]; mask=~df[col].isin(allowed) & df[col].notna()
        results.append({"rule_id":f"ALLOWED_{table}_{col}","table":table,"column":col,"rule":"giá trị thuộc tập cho phép","severity":"warning","violations":int(mask.sum()),"violation_pct":round(100*mask.mean(),4),"description":f"Allowed={allowed}","action":"flag; do not silently remap"})
    state_codes=set(config["brazil_state_codes"])
    for table in ("olist_customers_dataset","olist_sellers_dataset","olist_geolocation_dataset"):
        df=tables[table]; col=next((c for c in df if c.endswith("_state")),None)
        if col:
            mask=~df[col].astype("string").str.upper().isin(state_codes) & df[col].notna()
            results.append({"rule_id":f"STATE_BRAZIL_27_{table}","table":table,"column":col,"rule":"state code thuộc 27 đơn vị liên bang Brazil","severity":"warning","violations":int(mask.sum()),"violation_pct":round(100*mask.mean(),4),"description":"Brazil states + DF","action":"flag for review"})
    # Parse and chronology rules; timestamps in source remain unchanged until transform.
    orders = tables.get("olist_orders_dataset")
    if orders is not None and {"order_status", "order_purchase_timestamp"}.issubset(orders.columns):
        parsed = {c: pd.to_datetime(orders[c], errors="coerce") if c in orders else pd.Series(pd.NaT, index=orders.index)
                  for c in config["date_columns"]["olist_orders_dataset"]}
        for later, earlier in [("order_approved_at", "order_purchase_timestamp"), ("order_delivered_carrier_date", "order_approved_at"), ("order_delivered_customer_date", "order_delivered_carrier_date")]:
            if later not in orders or earlier not in orders: continue
            mask = parsed[later] < parsed[earlier]
            results.append({"rule_id": f"TIME_{later}_AFTER_{earlier}", "table": "olist_orders_dataset", "column": later, "rule": f"{later} >= {earlier}", "severity": "warning", "violations": int(mask.sum()), "violation_pct": round(100*mask.mean(),4), "description": "Thứ tự mốc thời gian", "action": "flag; retain row"})
        if "order_delivered_customer_date" in orders:
            delivered_missing = orders.order_status.eq("delivered") & parsed["order_delivered_customer_date"].isna()
            results.append({"rule_id": "DELIVERED_HAS_DELIVERY_DATE", "table": "olist_orders_dataset", "column": "order_delivered_customer_date", "rule": "delivered có ngày giao khách", "severity": "warning", "violations": int(delivered_missing.sum()), "violation_pct": round(100*delivered_missing.mean(),4), "description": "Null ngày giao tùy trạng thái đơn", "action": "classify missing as status-dependent; do not impute"})
            canceled_has_delivery=orders.order_status.eq("canceled") & parsed["order_delivered_customer_date"].notna()
            results.append({"rule_id":"CANCELED_NO_DELIVERY_DATE","table":"olist_orders_dataset","column":"order_delivered_customer_date","rule":"canceled không có ngày giao khách","severity":"warning","violations":int(canceled_has_delivery.sum()),"violation_pct":round(100*canceled_has_delivery.mean(),4),"description":"Status và timestamp cần rà soát","action":"flag; preserve source"})
        review=tables.get("olist_order_reviews_dataset")
        if review is not None and {"review_creation_date", "review_answer_timestamp"}.issubset(review.columns):
            creation=pd.to_datetime(review.review_creation_date,errors="coerce"); answer=pd.to_datetime(review.review_answer_timestamp,errors="coerce")
            mask=answer<creation
            results.append({"rule_id":"REVIEW_ANSWER_AFTER_CREATION","table":"olist_order_reviews_dataset","column":"review_answer_timestamp","rule":"answer timestamp >= creation timestamp","severity":"warning","violations":int(mask.sum()),"violation_pct":round(100*mask.mean(),4),"description":"Thứ tự timestamp review","action":"flag; retain row"})
    items=tables.get("olist_order_items_dataset"); payments=tables.get("olist_order_payments_dataset")
    if items is not None and payments is not None and {"order_id", "price", "freight_value"}.issubset(items.columns) and {"order_id", "payment_value"}.issubset(payments.columns):
        # Sum monetary values in integer centavos to avoid float residue changing
        # which orders cross the 1 BRL threshold.
        item_work = items[["order_id", "price", "freight_value"]].copy()
        item_work["price"] = pd.to_numeric(item_work["price"], errors="coerce")
        item_work["freight_value"] = pd.to_numeric(item_work["freight_value"], errors="coerce")
        item_work = item_work.dropna(subset=["order_id", "price", "freight_value"])
        item_work["price_cents"] = (item_work["price"] * 100).round().astype("int64")
        item_work["freight_cents"] = (item_work["freight_value"] * 100).round().astype("int64")
        item_total = item_work.groupby("order_id").agg(price_cents=("price_cents", "sum"), freight_cents=("freight_cents", "sum"))
        payment_work = payments[["order_id", "payment_value"]].copy()
        payment_work["payment_value"] = pd.to_numeric(payment_work["payment_value"], errors="coerce")
        payment_work = payment_work.dropna(subset=["order_id", "payment_value"])
        payment_work["payment_cents"] = (payment_work["payment_value"] * 100).round().astype("int64")
        payment_total = payment_work.groupby("order_id").payment_cents.sum().rename("payment_cents")
        reconcile = item_total.join(payment_total, how="inner")
        diff_cents = reconcile.payment_cents - reconcile.price_cents - reconcile.freight_cents
        mask = diff_cents.abs() > 100
        results.append({"rule_id":"PAYMENT_RECONCILIATION_DIFF_GT_1","table":"orders","column":"payment_value vs price+freight","rule":"payment tổng xấp xỉ item price + freight (tol=1 BRL)","severity":"warning","violations":int(mask.sum()),"violation_pct":round(100*mask.sum()/max(1,len(tables["olist_orders_dataset"])),4),"description":"Đối soát cấp order sau làm tròn đến cent; chênh lệch giữ để điều tra nghiệp vụ","action":"flag; preserve reconciliation measure"})
    geo = tables.get("olist_geolocation_dataset")
    if geo is not None and {"geolocation_lat", "geolocation_lng"}.issubset(geo.columns):
        mask = ~geo.geolocation_lat.between(-34, 6) | ~geo.geolocation_lng.between(-74, -34)
        results.append({"rule_id": "GEO_BRAZIL_BBOX", "table": "olist_geolocation_dataset", "column": "geolocation_lat/geolocation_lng", "rule": "tọa độ nằm trong bbox gần đúng Brazil", "severity": "warning", "violations": int(mask.sum()), "violation_pct": round(100*mask.mean(),4), "description": "Kiểm tra địa lý gần đúng, không phải biên giới pháp lý", "action": "flag; do not reject based on bbox alone"})
    return pd.DataFrame(results), row_flags
