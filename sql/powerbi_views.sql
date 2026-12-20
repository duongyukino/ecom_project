-- =============================================================================
-- TẦNG 4: DATA MARTS VIEWS CHO POWER BI (MySQL 8.0+ · olist_mart)
-- Tạo 3 Data Mart chuyên biệt đọc từ olist_dw (9 Dim + 4 Fact).
-- =============================================================================
USE olist_mart;

-- DM1: Sales & Seller Monthly Mart
CREATE OR REPLACE VIEW vw_mart_sales_monthly AS
SELECT d.`year_month`,
       g.region AS customer_region,
       g.state AS customer_state,
       p.category_group,
       s.seller_abc_tier,
       COUNT(DISTINCT f.order_id) AS order_count,
       COUNT(*) AS item_count,
       ROUND(SUM(f.price), 2) AS items_revenue_brl,
       ROUND(SUM(f.freight_value), 2) AS freight_brl,
       ROUND(SUM(f.total_item_value), 2) AS gmv_brl
FROM olist_dw.fact_order_items f
JOIN olist_dw.dim_date d ON f.purchase_date_key = d.date_key
JOIN olist_dw.dim_geography g ON f.customer_geo_key = g.geo_key
JOIN olist_dw.dim_product p ON f.product_key = p.product_key
JOIN olist_dw.dim_seller s ON f.seller_key = s.seller_key
GROUP BY d.`year_month`, g.region, g.state, p.category_group, s.seller_abc_tier;

-- DM2: Logistics & SLA Performance Mart
CREATE OR REPLACE VIEW vw_mart_logistics_sla AS
SELECT d.`year_month`,
       g.region AS customer_region,
       g.state AS customer_state,
       st.status_group,
       COUNT(*) AS total_orders,
       SUM(f.is_delivered) AS delivered_orders,
       SUM(f.is_late_delivery) AS late_orders,
       SUM(f.is_seller_late) AS seller_late_orders,
       ROUND(AVG(f.actual_delivery_days), 2) AS avg_delivery_days,
       ROUND(AVG(f.seller_handling_days), 2) AS avg_seller_days,
       ROUND(AVG(f.carrier_transit_days), 2) AS avg_carrier_days
FROM olist_dw.fact_order_fulfillment f
JOIN olist_dw.dim_date d ON f.purchase_date_key = d.date_key
JOIN olist_dw.dim_geography g ON f.customer_geo_key = g.geo_key
JOIN olist_dw.dim_order_status st ON f.status_key = st.status_key
GROUP BY d.`year_month`, g.region, g.state, st.status_group;

-- DM3: Customer RFM & Retention Mart
CREATE OR REPLACE VIEW vw_mart_customer_rfm AS
SELECT c.customer_key,
       c.customer_unique_id,
       c.customer_region,
       c.customer_state,
       c.first_order_month,
       c.customer_type,
       COUNT(f.order_id) AS frequency_orders,
       ROUND(SUM(f.order_gmv), 2) AS monetary_gmv_brl,
       MAX(d.full_date) AS last_purchase_date,
       ROUND(AVG(f.is_late_delivery), 4) AS late_order_ratio
FROM olist_dw.dim_customer c
JOIN olist_dw.fact_order_fulfillment f ON c.customer_key = f.customer_key
JOIN olist_dw.dim_date d ON f.purchase_date_key = d.date_key
WHERE c.customer_key > 0 AND d.date_key > 0
GROUP BY c.customer_key, c.customer_unique_id, c.customer_region,
         c.customer_state, c.first_order_month, c.customer_type;
