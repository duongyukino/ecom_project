-- =============================================================================
-- OLIST OLAP ANALYTICS QUERIES (MySQL 8.0+ · olist_dw · 9 Dim + 4 Fact)
-- =============================================================================
USE olist_dw;

-- 1. Xu hướng doanh thu & số đơn theo tháng (fact_order_fulfillment + dim_date)
SELECT d.`year_month`,
       COUNT(f.order_id) AS total_orders,
       SUM(f.is_delivered) AS delivered_orders,
       ROUND(SUM(f.order_items_price), 2) AS items_revenue_brl,
       ROUND(SUM(f.order_gmv), 2) AS gmv_brl,
       ROUND(100.0 * SUM(f.is_late_delivery) / NULLIF(SUM(f.is_delivered), 0), 2) AS late_delivery_pct
FROM fact_order_fulfillment f
JOIN dim_date d ON f.purchase_date_key = d.date_key
WHERE d.date_key > 0
GROUP BY d.`year_month`
ORDER BY d.`year_month`;

-- 2. Pareto doanh thu theo ngành hàng (fact_order_items + dim_product)
WITH cat_rev AS (
    SELECT p.category_group,
           p.product_category_name_english AS category_en,
           ROUND(SUM(f.price), 2) AS revenue_brl
    FROM fact_order_items f
    JOIN dim_product p ON f.product_key = p.product_key
    GROUP BY p.category_group, p.product_category_name_english
)
SELECT category_group,
       category_en,
       revenue_brl,
       ROUND(100.0 * SUM(revenue_brl) OVER (ORDER BY revenue_brl DESC)
             / NULLIF(SUM(revenue_brl) OVER (), 0), 2) AS cumulative_pct
FROM cat_rev
ORDER BY revenue_brl DESC;

-- 3. Ảnh hưởng bàn giao trễ hạn người bán (shipping_limit_date) tới giao trễ SLA
SELECT is_seller_late,
       COUNT(*) AS delivered_orders,
       SUM(is_late_delivery) AS late_orders,
       ROUND(100.0 * SUM(is_late_delivery) / COUNT(*), 2) AS late_delivery_pct
FROM fact_order_fulfillment
WHERE is_delivered = 1
GROUP BY is_seller_late;

-- 4. Cơ cấu phương thức thanh toán & trả góp (fact_payments + dim_payment_type)
SELECT pt.payment_group,
       pt.payment_type,
       COUNT(*) AS payment_rows,
       ROUND(SUM(fp.payment_value), 2) AS total_payment_brl,
       ROUND(AVG(fp.payment_installments), 2) AS avg_installments
FROM fact_payments fp
JOIN dim_payment_type pt ON fp.payment_type_key = pt.payment_type_key
GROUP BY pt.payment_group, pt.payment_type
ORDER BY total_payment_brl DESC;

-- 5. Điểm đánh giá & tỷ lệ tiêu cực theo cảm nhận (fact_reviews + dim_review_score)
SELECT rs.sentiment_group,
       rs.score_label,
       COUNT(*) AS review_count,
       ROUND(AVG(fr.response_hours), 2) AS avg_response_hours
FROM fact_reviews fr
JOIN dim_review_score rs ON fr.review_score_key = rs.review_score_key
GROUP BY rs.sentiment_group, rs.score_label
ORDER BY MIN(rs.review_score_key);
