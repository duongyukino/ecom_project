-- DuckDB star schema built from the standardized Olist source tables.
CREATE OR REPLACE TABLE dim_customer AS
SELECT row_number() OVER (ORDER BY customer_id)::BIGINT AS customer_key,
       customer_id, customer_unique_id, customer_zip_code_prefix,
       customer_city, customer_state
FROM olist_customers_dataset;

CREATE OR REPLACE TABLE dim_seller AS
SELECT row_number() OVER (ORDER BY seller_id)::BIGINT AS seller_key,
       seller_id, seller_zip_code_prefix, seller_city, seller_state
FROM olist_sellers_dataset;

CREATE OR REPLACE TABLE dim_product AS
SELECT row_number() OVER (ORDER BY product_id)::BIGINT AS product_key,
       product_id, product_category_name,
       product_category_name_english,
       product_name_length, product_description_length,
       product_photos_qty, product_weight_g, product_length_cm,
       product_height_cm, product_width_cm
FROM olist_products_dataset;

CREATE OR REPLACE TABLE dim_date AS
WITH bounds AS (
    SELECT min(CAST(order_purchase_timestamp AS DATE)) AS min_date,
           max(CAST(order_purchase_timestamp AS DATE)) AS max_date
    FROM olist_orders_dataset
)
SELECT row_number() OVER (ORDER BY calendar_date)::INTEGER AS date_key,
       calendar_date AS full_date,
       year(calendar_date) AS year,
       quarter(calendar_date) AS quarter,
       month(calendar_date) AS month,
       day(calendar_date) AS day,
       dayofweek(calendar_date) AS day_of_week,
       strftime(calendar_date, '%Y-%m') AS year_month
FROM bounds, generate_series(min_date, max_date, INTERVAL 1 DAY) AS d(calendar_date);

CREATE OR REPLACE TABLE fact_order_items_star AS
SELECT oi.order_id,
       oi.order_item_id,
       dc.customer_key,
       ds.seller_key,
       dp.product_key,
       dd.date_key AS purchase_date_key,
       oi.shipping_limit_date,
       oi.price,
       oi.freight_value,
       oi.price + oi.freight_value AS total_item_value
FROM olist_order_items_dataset oi
LEFT JOIN olist_orders_dataset o USING (order_id)
LEFT JOIN dim_customer dc USING (customer_id)
LEFT JOIN dim_seller ds USING (seller_id)
LEFT JOIN dim_product dp USING (product_id)
LEFT JOIN dim_date dd ON CAST(o.order_purchase_timestamp AS DATE) = dd.full_date;

CREATE OR REPLACE TABLE fact_orders_star AS
SELECT o.order_id,
       dc.customer_key,
       dd.date_key AS purchase_date_key,
       o.order_status,
       o.order_purchase_timestamp,
       o.order_approved_at,
       o.order_delivered_carrier_date,
       o.order_delivered_customer_date,
       o.order_estimated_delivery_date,
       date_diff('day', CAST(o.order_purchase_timestamp AS DATE),
                 CAST(o.order_delivered_customer_date AS DATE)) AS delivery_days,
       date_diff('day', CAST(o.order_estimated_delivery_date AS DATE),
                 CAST(o.order_delivered_customer_date AS DATE)) AS delivery_delay_days,
       (CAST(o.order_delivered_customer_date AS DATE) > CAST(o.order_estimated_delivery_date AS DATE)) AS is_late,
       f.item_count,
       f.item_revenue,
       f.item_freight,
       f.payment_total,
       f.payment_reconciliation_diff
FROM olist_orders_dataset o
LEFT JOIN dim_customer dc USING (customer_id)
LEFT JOIN dim_date dd ON CAST(o.order_purchase_timestamp AS DATE) = dd.full_date
LEFT JOIN fact_orders f USING (order_id);
