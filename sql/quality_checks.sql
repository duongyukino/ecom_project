-- Run after the load. Each query should return zero for a clean result.
SELECT 'duplicate_order_id' AS check_name, count(*) AS violations
FROM (SELECT order_id FROM olist_orders_dataset GROUP BY order_id HAVING count(*) > 1)
UNION ALL
SELECT 'orphan_order_item_order', count(*)
FROM fact_order_items_star f
LEFT JOIN olist_orders_dataset o USING (order_id)
WHERE o.order_id IS NULL
UNION ALL
SELECT 'orphan_customer_dimension', count(*)
FROM fact_orders_star WHERE customer_key IS NULL
UNION ALL
SELECT 'missing_purchase_date_dimension', count(*)
FROM fact_orders_star WHERE purchase_date_key IS NULL;

-- Reconciliation is an observed measure; differences are not forcibly overwritten.
SELECT count(*) AS orders_over_1_brl,
       sum(abs(payment_reconciliation_diff)) AS total_absolute_difference_brl
FROM fact_orders
WHERE abs(payment_reconciliation_diff) > 1;
