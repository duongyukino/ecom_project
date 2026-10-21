-- Power BI import layer. Run after the ETL pipeline has built the star schema.
-- Keep order-grain and item-grain measures in separate views to prevent double counting.

CREATE OR REPLACE VIEW vw_pbi_order_metrics AS
SELECT
    order_id,
    customer_key,
    purchase_date_key,
    order_status,
    delivery_days,
    delivery_delay_days,
    is_late,
    item_count,
    item_revenue,
    item_freight,
    payment_total,
    payment_reconciliation_diff
FROM fact_orders_star;

CREATE OR REPLACE VIEW vw_pbi_item_metrics AS
SELECT
    order_id,
    order_item_id,
    customer_key,
    seller_key,
    product_key,
    purchase_date_key,
    price,
    freight_value,
    total_item_value
FROM fact_order_items_star;
