-- Investigation of orders where summed payments differ from item price + freight by > BRL 1.
-- Reads clean Parquet directly so this analysis can run while the DuckDB file is open in PyCharm.

COPY (
    WITH item_totals AS (
        SELECT
            order_id,
            COUNT(*) AS item_rows,
            SUM(price) AS items_brl,
            SUM(freight_value) AS freight_brl
        FROM read_parquet('data/clean/olist_order_items_dataset.parquet')
        GROUP BY order_id
    ),
    payment_totals AS (
        SELECT
            order_id,
            SUM(payment_value) AS paid_brl,
            COUNT(*) AS payment_rows,
            MAX(payment_installments) AS max_installments,
            STRING_AGG(DISTINCT payment_type, ', ' ORDER BY payment_type) AS payment_types
        FROM read_parquet('data/clean/olist_order_payments_dataset.parquet')
        GROUP BY order_id
    ),
    mismatches AS (
        SELECT
            o.order_id,
            o.order_status,
            i.item_rows,
            i.items_brl,
            i.freight_brl,
            i.items_brl + i.freight_brl AS expected_brl,
            p.paid_brl,
            p.paid_brl - (i.items_brl + i.freight_brl) AS difference_brl,
            ABS(ROUND(p.paid_brl * 100) - ROUND((i.items_brl + i.freight_brl) * 100)) AS abs_difference_cents,
            p.payment_rows,
            p.max_installments,
            p.payment_types
        FROM item_totals i
        JOIN payment_totals p USING (order_id)
        LEFT JOIN read_parquet('data/clean/olist_orders_dataset.parquet') o USING (order_id)
        WHERE ABS(ROUND(p.paid_brl * 100) - ROUND((i.items_brl + i.freight_brl) * 100)) > 100
    )
    SELECT
        order_id,
        order_status,
        item_rows,
        ROUND(items_brl, 2) AS items_brl,
        ROUND(freight_brl, 2) AS freight_brl,
        ROUND(expected_brl, 2) AS expected_brl,
        ROUND(paid_brl, 2) AS paid_brl,
        ROUND(difference_brl, 2) AS difference_brl,
        ROUND(abs_difference_cents / 100.0, 2) AS absolute_difference_brl,
        payment_rows,
        max_installments,
        payment_types
    FROM mismatches
    ORDER BY abs_difference_cents DESC, order_id
) TO 'reports/tables/payment_reconciliation_detail.csv' (HEADER, DELIMITER ',');

COPY (
    WITH detail AS (
        SELECT * FROM read_csv_auto('reports/tables/payment_reconciliation_detail.csv')
    )
    SELECT
        COALESCE(order_status, 'unknown') AS order_status,
        COUNT(*) AS orders,
        ROUND(SUM(absolute_difference_brl), 2) AS total_absolute_difference_brl,
        ROUND(SUM(difference_brl), 2) AS net_difference_brl,
        ROUND(AVG(absolute_difference_brl), 2) AS avg_absolute_difference_brl,
        ROUND(MEDIAN(absolute_difference_brl), 2) AS median_absolute_difference_brl,
        COUNT(*) FILTER (WHERE difference_brl > 0) AS paid_over_expected_orders,
        COUNT(*) FILTER (WHERE difference_brl < 0) AS paid_under_expected_orders
    FROM detail
    GROUP BY 1
    ORDER BY orders DESC, order_status
) TO 'reports/tables/payment_reconciliation_by_status.csv' (HEADER, DELIMITER ',');

COPY (
    WITH detail AS (
        SELECT * FROM read_csv_auto('reports/tables/payment_reconciliation_detail.csv')
    )
    SELECT
        COALESCE(payment_types, 'unknown') AS payment_types,
        COUNT(*) AS orders,
        ROUND(SUM(absolute_difference_brl), 2) AS total_absolute_difference_brl,
        ROUND(AVG(absolute_difference_brl), 2) AS avg_absolute_difference_brl,
        ROUND(MEDIAN(absolute_difference_brl), 2) AS median_absolute_difference_brl,
        COUNT(*) FILTER (WHERE payment_rows > 1) AS orders_with_multiple_payment_rows,
        COUNT(*) FILTER (WHERE max_installments > 1) AS orders_with_installments
    FROM detail
    GROUP BY 1
    ORDER BY orders DESC, payment_types
) TO 'reports/tables/payment_reconciliation_by_payment_pattern.csv' (HEADER, DELIMITER ',');

-- Independent source-level check: confirm the mismatch exists in the original CSVs,
-- not only in the transformed Parquet files.
COPY (
    WITH item_totals AS (
        SELECT order_id, SUM(price) AS items_brl, SUM(freight_value) AS freight_brl
        FROM read_csv_auto('data/raw/olist_order_items_dataset.csv')
        GROUP BY order_id
    ),
    payment_totals AS (
        SELECT order_id, SUM(payment_value) AS paid_brl
        FROM read_csv_auto('data/raw/olist_order_payments_dataset.csv')
        GROUP BY order_id
    ),
    differences AS (
        SELECT ROUND(p.paid_brl * 100) - ROUND((i.items_brl + i.freight_brl) * 100) AS difference_cents
        FROM item_totals i
        JOIN payment_totals p USING (order_id)
    )
    SELECT
        COUNT(*) FILTER (WHERE ABS(difference_cents) > 100) AS orders_over_1_brl,
        ROUND(SUM(ABS(difference_cents)) FILTER (WHERE ABS(difference_cents) > 100) / 100.0, 2) AS total_absolute_difference_brl,
        ROUND(SUM(difference_cents) FILTER (WHERE ABS(difference_cents) > 100) / 100.0, 2) AS net_difference_brl,
        'raw CSV source-level recheck' AS evidence
    FROM differences
) TO 'reports/tables/payment_reconciliation_raw_source_check.csv' (HEADER, DELIMITER ',');

-- Compare every flagged order's raw and transformed aggregate values, cent by cent.
COPY (
    WITH raw_items AS (
        SELECT order_id, SUM(price) AS items_brl, SUM(freight_value) AS freight_brl
        FROM read_csv_auto('data/raw/olist_order_items_dataset.csv')
        GROUP BY order_id
    ),
    clean_items AS (
        SELECT order_id, SUM(price) AS items_brl, SUM(freight_value) AS freight_brl
        FROM read_parquet('data/clean/olist_order_items_dataset.parquet')
        GROUP BY order_id
    ),
    raw_payments AS (
        SELECT order_id, SUM(payment_value) AS paid_brl
        FROM read_csv_auto('data/raw/olist_order_payments_dataset.csv')
        GROUP BY order_id
    ),
    clean_payments AS (
        SELECT order_id, SUM(payment_value) AS paid_brl
        FROM read_parquet('data/clean/olist_order_payments_dataset.parquet')
        GROUP BY order_id
    ),
    comparison AS (
        SELECT
            ri.order_id,
            ri.items_brl AS raw_items_brl,
            ri.freight_brl AS raw_freight_brl,
            rp.paid_brl AS raw_paid_brl,
            ci.items_brl AS clean_items_brl,
            ci.freight_brl AS clean_freight_brl,
            cp.paid_brl AS clean_paid_brl,
            ROUND((rp.paid_brl - ri.items_brl - ri.freight_brl) * 100) AS raw_difference_cents,
            ROUND((cp.paid_brl - ci.items_brl - ci.freight_brl) * 100) AS clean_difference_cents,
            ROUND((ci.items_brl - ri.items_brl) * 100) AS item_total_change_cents,
            ROUND((ci.freight_brl - ri.freight_brl) * 100) AS freight_total_change_cents,
            ROUND((cp.paid_brl - rp.paid_brl) * 100) AS payment_total_change_cents
        FROM raw_items ri
        JOIN clean_items ci USING (order_id)
        JOIN raw_payments rp USING (order_id)
        JOIN clean_payments cp USING (order_id)
    )
    SELECT
        order_id,
        ROUND(raw_items_brl, 2) AS raw_items_brl,
        ROUND(raw_freight_brl, 2) AS raw_freight_brl,
        ROUND(raw_paid_brl, 2) AS raw_paid_brl,
        ROUND(clean_items_brl, 2) AS clean_items_brl,
        ROUND(clean_freight_brl, 2) AS clean_freight_brl,
        ROUND(clean_paid_brl, 2) AS clean_paid_brl,
        ROUND(raw_difference_cents / 100.0, 2) AS raw_difference_brl,
        ROUND(clean_difference_cents / 100.0, 2) AS clean_difference_brl,
        ROUND(item_total_change_cents / 100.0, 2) AS item_total_change_brl,
        ROUND(freight_total_change_cents / 100.0, 2) AS freight_total_change_brl,
        ROUND(payment_total_change_cents / 100.0, 2) AS payment_total_change_brl,
        (raw_difference_cents = clean_difference_cents
         AND item_total_change_cents = 0
         AND freight_total_change_cents = 0
         AND payment_total_change_cents = 0) AS source_matches_clean
    FROM comparison
    WHERE ABS(raw_difference_cents) > 100
    ORDER BY ABS(raw_difference_cents) DESC, order_id
) TO 'reports/tables/payment_reconciliation_raw_clean_comparison.csv' (HEADER, DELIMITER ',');
