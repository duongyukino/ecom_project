-- =============================================================================
-- OLIST DATA WAREHOUSE QUALITY CHECKS (MySQL 8.0+ · olist_dw)
-- Mỗi dòng kiểm tra phải trả về violations = 0.
-- =============================================================================
USE olist_dw;

SELECT 'dup_fact_order_fulfillment_pk' AS check_name, COUNT(*) AS violations
FROM (SELECT order_id FROM fact_order_fulfillment GROUP BY order_id HAVING COUNT(*) > 1) t
UNION ALL
SELECT 'dup_fact_order_items_pk', COUNT(*)
FROM (SELECT order_id, order_item_id FROM fact_order_items GROUP BY order_id, order_item_id HAVING COUNT(*) > 1) t
UNION ALL
SELECT 'dup_dim_customer_unique_id', COUNT(*)
FROM (SELECT customer_unique_id FROM dim_customer GROUP BY customer_unique_id HAVING COUNT(*) > 1) t
UNION ALL
SELECT 'orphan_items_customer', COUNT(*)
FROM fact_order_items f LEFT JOIN dim_customer d ON f.customer_key = d.customer_key WHERE d.customer_key IS NULL
UNION ALL
SELECT 'orphan_fulfillment_delivered_date', COUNT(*)
FROM fact_order_fulfillment f LEFT JOIN dim_date d ON f.delivered_date_key = d.date_key WHERE d.date_key IS NULL
UNION ALL
SELECT 'orphan_payments_type', COUNT(*)
FROM fact_payments f LEFT JOIN dim_payment_type d ON f.payment_type_key = d.payment_type_key WHERE d.payment_type_key IS NULL
UNION ALL
SELECT 'orphan_reviews_score', COUNT(*)
FROM fact_reviews f LEFT JOIN dim_review_score d ON f.review_score_key = d.review_score_key WHERE d.review_score_key IS NULL;

-- Kiểm tra đối soát nguồn - đích tự động (12/12 PASS)
SELECT * FROM meta_audit;
