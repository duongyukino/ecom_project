-- =============================================================================
-- OLIST DATA WAREHOUSE DDL (MySQL 8.0+) — GALAXY SCHEMA (9 DIMENSION + 4 FACT)
-- Chuẩn Kimball 3rd Ed.: Surrogate Key số nguyên, Smart Date Key YYYYMMDD (+ -1),
-- Accumulating Snapshot (5 mốc date_key), KHÔNG nối trực tiếp Fact-to-Fact.
-- =============================================================================

CREATE DATABASE IF NOT EXISTS olist_staging CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS olist_dw      CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS olist_mart    CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

USE olist_dw;

SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS fact_reviews;
DROP TABLE IF EXISTS fact_payments;
DROP TABLE IF EXISTS fact_order_fulfillment;
DROP TABLE IF EXISTS fact_order_items;
DROP TABLE IF EXISTS dim_review_score;
DROP TABLE IF EXISTS dim_payment_type;
DROP TABLE IF EXISTS dim_order_status;
DROP TABLE IF EXISTS dim_product;
DROP TABLE IF EXISTS dim_seller;
DROP TABLE IF EXISTS dim_customer;
DROP TABLE IF EXISTS dim_geography;
DROP TABLE IF EXISTS dim_time;
DROP TABLE IF EXISTS dim_date;
SET FOREIGN_KEY_CHECKS = 1;

CREATE TABLE dim_date (
    date_key      INT PRIMARY KEY,
    full_date     DATE NULL,
    year          SMALLINT NOT NULL,
    quarter       TINYINT NOT NULL,
    quarter_name  VARCHAR(12) NOT NULL,
    month         TINYINT NOT NULL,
    month_name    VARCHAR(20) NOT NULL,
    `year_month`  VARCHAR(10) NOT NULL,
    week_of_year  TINYINT NOT NULL,
    day           TINYINT NOT NULL,
    day_of_week   TINYINT NOT NULL,
    day_name      VARCHAR(20) NOT NULL,
    is_weekend    TINYINT NOT NULL
);

CREATE TABLE dim_time (
    time_key      SMALLINT PRIMARY KEY,
    hour_24       SMALLINT NOT NULL,
    hour_label    VARCHAR(12) NOT NULL,
    time_slot     VARCHAR(30) NOT NULL,
    is_peak_hour  TINYINT NOT NULL,
    is_etl_window TINYINT NOT NULL
);

CREATE TABLE dim_geography (
    geo_key         INT PRIMARY KEY,
    zip_code_prefix VARCHAR(5) NOT NULL,
    latitude        DOUBLE NULL,
    longitude       DOUBLE NULL,
    city            VARCHAR(100) NULL,
    state           VARCHAR(5) NULL,
    country         VARCHAR(30) NOT NULL,
    region          VARCHAR(30) NOT NULL,
    INDEX idx_geo_zip (zip_code_prefix)
);

CREATE TABLE dim_customer (
    customer_key             INT PRIMARY KEY,
    customer_unique_id       VARCHAR(36) NOT NULL,
    customer_zip_code_prefix VARCHAR(5) NOT NULL,
    customer_city            VARCHAR(100) NULL,
    customer_state           VARCHAR(5) NULL,
    customer_region          VARCHAR(30) NULL,
    geo_key                  INT NOT NULL,
    first_order_month        VARCHAR(10) NULL,
    total_orders             SMALLINT NOT NULL,
    customer_type            VARCHAR(30) NOT NULL,
    INDEX idx_cust_uid (customer_unique_id),
    CONSTRAINT fk_cust_geo FOREIGN KEY (geo_key) REFERENCES dim_geography (geo_key)
);

CREATE TABLE dim_seller (
    seller_key             INT PRIMARY KEY,
    seller_id              VARCHAR(36) NOT NULL,
    seller_zip_code_prefix VARCHAR(5) NOT NULL,
    seller_city            VARCHAR(100) NULL,
    seller_state           VARCHAR(5) NULL,
    seller_total_revenue   DECIMAL(14, 2) NOT NULL,
    seller_abc_tier        VARCHAR(30) NOT NULL,
    seller_region          VARCHAR(30) NULL,
    geo_key                INT NOT NULL,
    INDEX idx_sell_id (seller_id),
    CONSTRAINT fk_sell_geo FOREIGN KEY (geo_key) REFERENCES dim_geography (geo_key)
);

CREATE TABLE dim_product (
    product_key                   INT PRIMARY KEY,
    product_id                    VARCHAR(36) NOT NULL,
    product_category_name         VARCHAR(100) NOT NULL,
    product_category_name_english VARCHAR(100) NOT NULL,
    product_name_length           INT NOT NULL,
    product_description_length    INT NOT NULL,
    product_photos_qty            INT NOT NULL,
    product_weight_g              DOUBLE NULL,
    product_length_cm             DOUBLE NULL,
    product_height_cm             DOUBLE NULL,
    product_width_cm              DOUBLE NULL,
    category_group                VARCHAR(50) NOT NULL,
    volume_cm3                    DOUBLE NULL,
    weight_band                   VARCHAR(30) NOT NULL,
    dq_invalid_weight             TINYINT NOT NULL,
    INDEX idx_prod_id (product_id)
);

CREATE TABLE dim_order_status (
    status_key          SMALLINT PRIMARY KEY,
    order_status        VARCHAR(30) NOT NULL,
    status_group        VARCHAR(30) NOT NULL,
    is_completed_status TINYINT NOT NULL
);

CREATE TABLE dim_payment_type (
    payment_type_key  SMALLINT PRIMARY KEY,
    payment_type      VARCHAR(30) NOT NULL,
    payment_group     VARCHAR(40) NOT NULL,
    allow_installment TINYINT NOT NULL
);

CREATE TABLE dim_review_score (
    review_score_key   SMALLINT PRIMARY KEY,
    review_score_value SMALLINT NOT NULL,
    score_label        VARCHAR(30) NOT NULL,
    sentiment_group    VARCHAR(30) NOT NULL
);

-- FACT 1: Transaction Fact (Grain: 1 dòng sản phẩm trong 1 đơn hàng)
CREATE TABLE fact_order_items (
    order_id          VARCHAR(36) NOT NULL,
    order_item_id     INT NOT NULL,
    purchase_date_key INT NOT NULL,
    purchase_time_key SMALLINT NOT NULL,
    customer_key      INT NOT NULL,
    customer_geo_key  INT NOT NULL,
    seller_key        INT NOT NULL,
    seller_geo_key    INT NOT NULL,
    product_key       INT NOT NULL,
    status_key        SMALLINT NOT NULL,
    item_qty          TINYINT NOT NULL,
    price             DECIMAL(12, 2) NOT NULL,
    freight_value     DECIMAL(12, 2) NOT NULL,
    total_item_value  DECIMAL(12, 2) NOT NULL,
    freight_ratio     DECIMAL(6, 4) NOT NULL,
    distance_km       DOUBLE NULL,
    is_same_state     TINYINT NOT NULL,
    is_seller_late    TINYINT NOT NULL,
    PRIMARY KEY (order_id, order_item_id),
    CONSTRAINT fk_fi_date     FOREIGN KEY (purchase_date_key) REFERENCES dim_date (date_key),
    CONSTRAINT fk_fi_time     FOREIGN KEY (purchase_time_key) REFERENCES dim_time (time_key),
    CONSTRAINT fk_fi_cust     FOREIGN KEY (customer_key)      REFERENCES dim_customer (customer_key),
    CONSTRAINT fk_fi_cgeo     FOREIGN KEY (customer_geo_key)  REFERENCES dim_geography (geo_key),
    CONSTRAINT fk_fi_sell     FOREIGN KEY (seller_key)        REFERENCES dim_seller (seller_key),
    CONSTRAINT fk_fi_sgeo     FOREIGN KEY (seller_geo_key)    REFERENCES dim_geography (geo_key),
    CONSTRAINT fk_fi_prod     FOREIGN KEY (product_key)       REFERENCES dim_product (product_key),
    CONSTRAINT fk_fi_status   FOREIGN KEY (status_key)        REFERENCES dim_order_status (status_key)
);

-- FACT 2: Accumulating Snapshot Fact (Grain: 1 đơn hàng với 5 mốc date_key)
CREATE TABLE fact_order_fulfillment (
    order_id                    VARCHAR(36) PRIMARY KEY,
    customer_key                INT NOT NULL,
    customer_geo_key            INT NOT NULL,
    status_key                  SMALLINT NOT NULL,
    purchase_date_key           INT NOT NULL,
    approved_date_key           INT NOT NULL,
    carrier_date_key            INT NOT NULL,
    delivered_date_key          INT NOT NULL,
    estimated_date_key          INT NOT NULL,
    purchase_time_key           SMALLINT NOT NULL,
    item_count                  SMALLINT NOT NULL,
    order_items_price           DECIMAL(12, 2) NOT NULL,
    order_freight_value         DECIMAL(12, 2) NOT NULL,
    order_gmv                   DECIMAL(12, 2) NOT NULL,
    order_payment_total         DECIMAL(12, 2) NOT NULL,
    payment_reconciliation_diff DECIMAL(12, 2) NOT NULL,
    approval_hours              DOUBLE NULL,
    seller_handling_days        DOUBLE NULL,
    carrier_transit_days        DOUBLE NULL,
    actual_delivery_days        DOUBLE NULL,
    estimated_delivery_days     DOUBLE NULL,
    delivery_delay_days         DOUBLE NULL,
    is_delivered                TINYINT NOT NULL,
    is_late_delivery            TINYINT NOT NULL,
    is_canceled                 TINYINT NOT NULL,
    is_seller_late              TINYINT NOT NULL,
    dq_timeline_error           TINYINT NOT NULL,
    dq_payment_mismatch         TINYINT NOT NULL,
    CONSTRAINT fk_fo_cust   FOREIGN KEY (customer_key)       REFERENCES dim_customer (customer_key),
    CONSTRAINT fk_fo_cgeo   FOREIGN KEY (customer_geo_key)   REFERENCES dim_geography (geo_key),
    CONSTRAINT fk_fo_status FOREIGN KEY (status_key)         REFERENCES dim_order_status (status_key),
    CONSTRAINT fk_fo_pdate  FOREIGN KEY (purchase_date_key)  REFERENCES dim_date (date_key),
    CONSTRAINT fk_fo_adate  FOREIGN KEY (approved_date_key)  REFERENCES dim_date (date_key),
    CONSTRAINT fk_fo_cdate  FOREIGN KEY (carrier_date_key)   REFERENCES dim_date (date_key),
    CONSTRAINT fk_fo_ddate  FOREIGN KEY (delivered_date_key) REFERENCES dim_date (date_key),
    CONSTRAINT fk_fo_edate  FOREIGN KEY (estimated_date_key) REFERENCES dim_date (date_key),
    CONSTRAINT fk_fo_time   FOREIGN KEY (purchase_time_key)  REFERENCES dim_time (time_key)
);

-- FACT 3: Transaction Fact (Grain: 1 lượt thanh toán)
CREATE TABLE fact_payments (
    order_id             VARCHAR(36) NOT NULL,
    payment_sequential   SMALLINT NOT NULL,
    purchase_date_key    INT NOT NULL,
    customer_key         INT NOT NULL,
    customer_geo_key     INT NOT NULL,
    status_key           SMALLINT NOT NULL,
    payment_type_key     SMALLINT NOT NULL,
    payment_installments SMALLINT NOT NULL,
    is_installment       TINYINT NOT NULL,
    payment_value        DECIMAL(12, 2) NOT NULL,
    dq_payment_flag      TINYINT NOT NULL,
    PRIMARY KEY (order_id, payment_sequential),
    CONSTRAINT fk_fp_date   FOREIGN KEY (purchase_date_key) REFERENCES dim_date (date_key),
    CONSTRAINT fk_fp_cust   FOREIGN KEY (customer_key)      REFERENCES dim_customer (customer_key),
    CONSTRAINT fk_fp_cgeo   FOREIGN KEY (customer_geo_key)  REFERENCES dim_geography (geo_key),
    CONSTRAINT fk_fp_status FOREIGN KEY (status_key)        REFERENCES dim_order_status (status_key),
    CONSTRAINT fk_fp_ptype  FOREIGN KEY (payment_type_key)  REFERENCES dim_payment_type (payment_type_key)
);

-- FACT 4: Transaction Fact (Grain: 1 lượt đánh giá, dùng surrogate review_key)
CREATE TABLE fact_reviews (
    review_key         INT PRIMARY KEY,
    review_id          VARCHAR(36) NOT NULL,
    order_id           VARCHAR(36) NOT NULL,
    creation_date_key  INT NOT NULL,
    answer_date_key    INT NOT NULL,
    customer_key       INT NOT NULL,
    customer_geo_key   INT NOT NULL,
    status_key         SMALLINT NOT NULL,
    review_score_key   SMALLINT NOT NULL,
    review_score       TINYINT NOT NULL,
    has_title          TINYINT NOT NULL,
    has_comment        TINYINT NOT NULL,
    comment_length     INT NOT NULL,
    response_hours     DOUBLE NULL,
    is_negative_review TINYINT NOT NULL,
    INDEX idx_fr_order (order_id),
    CONSTRAINT fk_fr_cdate  FOREIGN KEY (creation_date_key) REFERENCES dim_date (date_key),
    CONSTRAINT fk_fr_adate  FOREIGN KEY (answer_date_key)   REFERENCES dim_date (date_key),
    CONSTRAINT fk_fr_cust   FOREIGN KEY (customer_key)      REFERENCES dim_customer (customer_key),
    CONSTRAINT fk_fr_cgeo   FOREIGN KEY (customer_geo_key)  REFERENCES dim_geography (geo_key),
    CONSTRAINT fk_fr_status FOREIGN KEY (status_key)        REFERENCES dim_order_status (status_key),
    CONSTRAINT fk_fr_score  FOREIGN KEY (review_score_key)  REFERENCES dim_review_score (review_score_key)
);
