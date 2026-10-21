# ISS-045 — Payment reconciliation follow-up

## Finding

The reconciliation compares the order-level sum of `payment_value` with the sum of item `price` and `freight_value`. With a tolerance of BRL 1.00, 249 of 99,441 orders are flagged (0.2504%). Their total absolute difference is BRL 3,262.33 and their net difference is BRL 2,867.19.

The flagged set contains 246 delivered orders, 2 canceled orders, and 1 shipped order. Payment exceeds item price plus freight for 232 orders and is lower for 17. Payment patterns are 237 credit-card only, 7 debit-card only, and 5 credit-card plus voucher. Installments are common among the credit-card cases, but mismatches also occur on one-installment orders, so installments alone do not explain the finding.

An independent raw-CSV check reproduces the 249-order count and both monetary totals. A row-level comparison confirms item, freight, and payment aggregates for all 249 orders match the cleaned Parquet values to the centavo. The observed difference therefore predates ETL.

## Questions for the data owner

1. Does `payment_value` represent the amount captured, the amount authorized, or another payment-stage amount?
2. Should the order total include amounts beyond item price and freight, such as discounts, fees, taxes, or other adjustments? Which source fields represent those amounts?
3. Are refunds, reversals, partial captures, or cancellations represented in these CSVs? If yes, how should they be linked to an order and included in reconciliation?
4. Should payment-method rows be summed as currently done, or is there a documented rule for vouchers and multiple payment records?
5. What tolerance and status scope should the business use for this reconciliation?

## Current handling

Keep the source values and the derived difference. Do not alter payment totals, reject these orders, or label the rows as erroneous until the data owner confirms the intended business definition. Keep `ISS-045` in `investigate` status.

## Supporting outputs

- `sql/payment_reconciliation_investigation.sql`
- `reports/tables/payment_reconciliation_raw_source_check.csv`
- `reports/tables/payment_reconciliation_raw_clean_comparison.csv`
- `reports/tables/payment_reconciliation_detail.csv`
- `reports/tables/payment_reconciliation_by_status.csv`
- `reports/tables/payment_reconciliation_by_payment_pattern.csv`
