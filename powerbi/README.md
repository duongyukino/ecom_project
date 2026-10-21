# Power BI dashboard handoff

The `.pbix` file still needs to be created and saved here as `ecommerce_dashboard.pbix`. The prepared model layer and dashboard plan below make that final desktop step concrete.

## Prepare the DuckDB model

1. Run `python main.py` from the project root.
2. Make sure the DuckDB data source is deactivated in PyCharm before a pipeline rerun, so DuckDB can acquire its file lock.
3. Run `sql/powerbi_views.sql` against `data/olist_dwh.duckdb` after the star schema exists.
4. In Power BI, connect to the DuckDB database using an available DuckDB connector/ODBC driver. If that connector is unavailable in the Power BI environment, create `powerbi/data/` and run the following six `COPY` statements in DuckDB, then import the resulting CSV files:

```sql
COPY (SELECT * FROM dim_date) TO 'powerbi/data/dim_date.csv' (HEADER, DELIMITER ',');
COPY (SELECT * FROM dim_customer) TO 'powerbi/data/dim_customer.csv' (HEADER, DELIMITER ',');
COPY (SELECT * FROM dim_product) TO 'powerbi/data/dim_product.csv' (HEADER, DELIMITER ',');
COPY (SELECT * FROM dim_seller) TO 'powerbi/data/dim_seller.csv' (HEADER, DELIMITER ',');
COPY (SELECT * FROM vw_pbi_order_metrics) TO 'powerbi/data/vw_pbi_order_metrics.csv' (HEADER, DELIMITER ',');
COPY (SELECT * FROM vw_pbi_item_metrics) TO 'powerbi/data/vw_pbi_item_metrics.csv' (HEADER, DELIMITER ',');
```

Load only these six tables/views:

- `dim_date`
- `dim_customer`
- `dim_product`
- `dim_seller`
- `vw_pbi_order_metrics`
- `vw_pbi_item_metrics`

## Relationships

Create one-to-many relationships with single-direction filtering from each dimension to the relevant fact view:

| One side | Many side | Applies to |
|---|---|---|
| `dim_date.date_key` | `vw_pbi_order_metrics.purchase_date_key` | Orders |
| `dim_date.date_key` | `vw_pbi_item_metrics.purchase_date_key` | Items |
| `dim_customer.customer_key` | `vw_pbi_order_metrics.customer_key` | Orders |
| `dim_customer.customer_key` | `vw_pbi_item_metrics.customer_key` | Items |
| `dim_product.product_key` | `vw_pbi_item_metrics.product_key` | Items |
| `dim_seller.seller_key` | `vw_pbi_item_metrics.seller_key` | Items |

Do not create a relationship between the two fact views. They have different grains: one row per order versus one row per order item. Use the order view for order counts and delivery/payment metrics; use the item view for product and seller revenue.

## Suggested report pages

### 1. Overview

- Cards: Total Orders, Delivered Rate, Item Revenue BRL, Freight BRL, Late Order Rate.
- Line chart: orders and item revenue by `dim_date[year_month]`.
- Bar chart: orders by `order_status`.
- Slicers: date, order status, customer state.

### 2. Products and sellers

- Bar chart: Item Revenue BRL by translated product category.
- Bar chart: Item Revenue BRL by seller state or seller.
- Pareto chart/table: category revenue and cumulative revenue share, sorted descending.
- Slicers: date, category, seller state.

### 3. Delivery operations

- Cards: Delivered Orders, Average Delivery Days, Late Orders, Late Order Rate.
- Trend: late order rate by month.
- Bar chart: average delivery delay by customer state.
- Slicers: date, order status, customer state.

### 4. Payment reconciliation

- Cards: Payment Mismatch Orders, Mismatch Absolute BRL, Mismatch Net BRL.
- Table: order ID, status, item revenue, item freight, payment total, reconciliation difference.
- Use a visual filter `ABS(payment_reconciliation_diff) > 1`.
- Label the page as an investigation view. Current checks found 249 flagged orders, and raw-to-clean comparison confirms those amounts are preserved by ETL. Keep the mismatches visible until the business definition is confirmed.

## Measures

Use the DAX definitions in `measures.dax`. Format money as BRL with two decimal places and rates as percentages. Use `vw_pbi_order_metrics` for order-grain measures and `vw_pbi_item_metrics` for item-grain measures to avoid double counting.

## Completion checklist

- Confirm the six tables load and all relationships use the listed keys.
- Check that Total Orders is not inflated when category or seller is added to a visual.
- Confirm month sorting uses `dim_date[year_month]` in calendar order.
- Compare the payment mismatch card with `ISS-045` and `reports/tables/payment_reconciliation_raw_source_check.csv`.
- Save the finished report as `powerbi/ecommerce_dashboard.pbix`.
