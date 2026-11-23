avg_review_score float8 NULL,
	has_review_comment bool NULL,
	purchase_date_key int4 NULL,
	order_total_items_freight float8 NULL,
	payment_reconciliation_diff float8 NULL,
	actual_delivery_days float8 NULL,
	estimated_delivery_days float8 NULL,
	delivery_delay_days float8 NULL,
	is_delivered bool NULL,
	is_late_delivery bool NULL,
	dq_timeline_error bool NULL,
	dq_payment_mismatch bool NULL,
	CONSTRAINT fact_orders_order_id_not_null NOT NULL order_id,
	CONSTRAINT fact_orders_pkey PRIMARY KEY (order_id),
	CONSTRAINT fk_orders_customer FOREIGN KEY (customer_key) REFERENCES dw.dim_customer(customer_key),
	CONSTRAINT fk_orders_date FOREIGN KEY (purchase_date_key) REFERENCES dw.dim_date(date_key)
);


-- dw.fact_order_items definition

-- Drop table

-- DROP TABLE dw.fact_order_items;

CREATE TABLE dw.fact_order_items (
	order_id text NOT NULL,
	order_item_id int8 NOT NULL,
	customer_key int8 NULL,
	seller_key int8 NULL,
	product_key int8 NULL,
	purchase_date_key int4 NULL,
	order_status text NULL,
	is_delivered bool NULL,
	shipping_limit_date timestamp NULL,
	price float8 NULL,
	freight_value float8 NULL,
	total_item_value float8 NULL,
	is_same_state bool NULL,
	distance_km float8 NULL,
	CONSTRAINT fact_order_items_order_id_not_null NOT NULL order_id,
	CONSTRAINT fact_order_items_order_item_id_not_null NOT NULL order_item_id,
	CONSTRAINT fact_order_items_pkey PRIMARY KEY (order_id, order_item_id),
	CONSTRAINT fk_items_customer FOREIGN KEY (customer_key) REFERENCES dw.dim_customer(customer_key),
	CONSTRAINT fk_items_date FOREIGN KEY (purchase_date_key) REFERENCES dw.dim_date(date_key),
	CONSTRAINT fk_items_order FOREIGN KEY (order_id) REFERENCES dw.fact_orders(order_id),
	CONSTRAINT fk_items_product FOREIGN KEY (product_key) REFERENCES dw.dim_product(product_key),
	CONSTRAINT fk_items_seller FOREIGN KEY (seller_key) REFERENCES dw.dim_seller(seller_key)
);