-- Monthly order volume and gross item value.
SELECT d.year_month,
       count(DISTINCT f.order_id) AS orders,
       sum(f.item_revenue) AS item_revenue_brl,
       sum(f.item_freight) AS freight_brl
FROM fact_orders_star f
JOIN dim_date d ON f.purchase_date_key = d.date_key
GROUP BY d.year_month
ORDER BY d.year_month;

-- Revenue Pareto by translated product category.
SELECT coalesce(p.product_category_name_english, 'unknown') AS category,
       sum(f.price) AS revenue_brl,
       sum(sum(f.price)) OVER (ORDER BY sum(f.price) DESC)
           / nullif(sum(sum(f.price)) OVER (), 0) AS cumulative_revenue_share
FROM fact_order_items_star f
JOIN dim_product p USING (product_key)
GROUP BY 1
ORDER BY revenue_brl DESC;
