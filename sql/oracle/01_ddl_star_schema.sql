-- ============================================================================
-- Project 7: Credit Card Transaction and Fraud Pattern Analysis
-- File: 01_ddl_star_schema.sql
-- Target RDBMS: Oracle Database 19c / 21c / 23ai
-- Purpose: Star-Schema DDL (Dimensions, Staging, Fact, and DQ Audit Tables)
-- ============================================================================

-- Drop existing objects safely if re-running in a dev schema
BEGIN
    FOR t IN (
        SELECT table_name FROM user_tables
        WHERE table_name IN (
            'FACT_CARD_TRANSACTIONS',
            'STG_CARD_TRANSACTIONS',
            'AUDIT_DQ_EXCEPTIONS',
            'DIM_CARDHOLDER',
            'DIM_MERCHANT',
            'DIM_DATE',
            'DIM_FRAUD_RULE'
        )
    ) LOOP
        EXECUTE IMMEDIATE 'DROP TABLE ' || t.table_name || ' CASCADE CONSTRAINTS PURGE';
    END LOOP;
END;
/

-- ----------------------------------------------------------------------------
-- 1. Dimension: Cardholders
-- ----------------------------------------------------------------------------
CREATE TABLE dim_cardholder (
    card_id               VARCHAR2(20)   CONSTRAINT pk_dim_cardholder PRIMARY KEY,
    customer_id           VARCHAR2(20)   NOT NULL,
    card_network          VARCHAR2(20)   NOT NULL CHECK (card_network IN ('VISA', 'MASTERCARD', 'AMEX')),
    card_tier             VARCHAR2(20)   NOT NULL CHECK (card_tier IN ('Classic', 'Gold', 'Platinum', 'Signature')),
    home_city             VARCHAR2(60)   NOT NULL,
    home_lat              NUMBER(9, 6)   NOT NULL,
    home_lon              NUMBER(9, 6)   NOT NULL,
    credit_limit_usd      NUMBER(12, 2)  NOT NULL CHECK (credit_limit_usd > 0),
    avg_monthly_spend_usd NUMBER(12, 2)  NOT NULL,
    account_age_months    NUMBER(5)      NOT NULL,
    is_enrolled_3ds       NUMBER(1)      DEFAULT 1 CHECK (is_enrolled_3ds IN (0, 1))
);

-- ----------------------------------------------------------------------------
-- 2. Dimension: Merchants
-- ----------------------------------------------------------------------------
CREATE TABLE dim_merchant (
    merchant_id           VARCHAR2(20)   CONSTRAINT pk_dim_merchant PRIMARY KEY,
    merchant_name         VARCHAR2(120)  NOT NULL,
    mcc_code              VARCHAR2(10)   NOT NULL,
    mcc_category          VARCHAR2(60)   NOT NULL,
    merchant_city         VARCHAR2(60)   NOT NULL,
    merchant_lat          NUMBER(9, 6)   NOT NULL,
    merchant_lon          NUMBER(9, 6)   NOT NULL,
    merchant_country      VARCHAR2(10)   NOT NULL,
    risk_tier             VARCHAR2(15)   NOT NULL CHECK (risk_tier IN ('Low', 'Medium', 'High'))
);

-- ----------------------------------------------------------------------------
-- 3. Dimension: Calendar Date
-- ----------------------------------------------------------------------------
CREATE TABLE dim_date (
    date_key              DATE           CONSTRAINT pk_dim_date PRIMARY KEY,
    full_date_str         VARCHAR2(10)   NOT NULL,
    calendar_year         NUMBER(4)      NOT NULL,
    month_num             NUMBER(2)      NOT NULL,
    month_label           VARCHAR2(15)   NOT NULL,
    day_of_week_num       NUMBER(1)      NOT NULL,
    day_name              VARCHAR2(12)   NOT NULL,
    is_weekend            NUMBER(1)      NOT NULL CHECK (is_weekend IN (0, 1))
);

-- ----------------------------------------------------------------------------
-- 4. Dimension: Fraud Rule Catalog
-- ----------------------------------------------------------------------------
CREATE TABLE dim_fraud_rule (
    rule_code             VARCHAR2(40)   CONSTRAINT pk_dim_fraud_rule PRIMARY KEY,
    rule_description      VARCHAR2(200)  NOT NULL,
    risk_weight           NUMBER(3)      NOT NULL,
    rule_family           VARCHAR2(40)   NOT NULL
);

-- ----------------------------------------------------------------------------
-- 5. Staging Table (Landing zone for SQL*Loader raw CSV ingestion)
-- ----------------------------------------------------------------------------
CREATE TABLE stg_card_transactions (
    txn_id                VARCHAR2(30),
    card_id               VARCHAR2(20),
    merchant_id           VARCHAR2(20),
    txn_timestamp_raw     VARCHAR2(40),
    amount_usd            NUMBER(12, 2),
    currency              VARCHAR2(10),
    channel_raw           VARCHAR2(30),
    txn_city              VARCHAR2(60),
    txn_lat               NUMBER(9, 6),
    txn_lon               NUMBER(9, 6),
    auth_method           VARCHAR2(30),
    is_foreign_ip         NUMBER(1),
    is_fraud_label        NUMBER(1),
    injected_pattern      VARCHAR2(40),
    load_dts              TIMESTAMP      DEFAULT SYSTIMESTAMP
);

-- ----------------------------------------------------------------------------
-- 6. Audit Table: Quarantined Duplicates & Data-Quality Anomalies
-- ----------------------------------------------------------------------------
CREATE TABLE audit_dq_exceptions (
    exception_id          NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    txn_id                VARCHAR2(30),
    card_id               VARCHAR2(20),
    txn_timestamp_raw     VARCHAR2(40),
    amount_usd            NUMBER(12, 2),
    exception_type        VARCHAR2(40)   NOT NULL,
    detected_at           TIMESTAMP      DEFAULT SYSTIMESTAMP
);

-- ----------------------------------------------------------------------------
-- 7. Fact Table: Cleaned & Standardized Credit Card Transactions
-- ----------------------------------------------------------------------------
CREATE TABLE fact_card_transactions (
    txn_id                VARCHAR2(30)   CONSTRAINT pk_fact_card_txns PRIMARY KEY,
    card_id               VARCHAR2(20)   NOT NULL,
    merchant_id           VARCHAR2(20)   NOT NULL,
    date_key              DATE           NOT NULL,
    txn_ts                TIMESTAMP(0)   NOT NULL,
    txn_epoch_sec         NUMBER(15)     NOT NULL,
    txn_hour              NUMBER(2)      NOT NULL CHECK (txn_hour BETWEEN 0 AND 23),
    is_midnight_window    NUMBER(1)      NOT NULL CHECK (is_midnight_window IN (0, 1)),
    amount_usd            NUMBER(12, 2)  NOT NULL CHECK (amount_usd > 0),
    currency              VARCHAR2(10)   DEFAULT 'USD' NOT NULL,
    channel               VARCHAR2(20)   NOT NULL CHECK (channel IN ('POS', 'ECOM', 'IN_APP', 'ATM')),
    txn_city              VARCHAR2(60)   NOT NULL,
    txn_lat               NUMBER(9, 6),
    txn_lon               NUMBER(9, 6),
    auth_method           VARCHAR2(30)   NOT NULL,
    is_foreign_ip         NUMBER(1)      NOT NULL CHECK (is_foreign_ip IN (0, 1)),
    is_fraud_label        NUMBER(1)      NOT NULL CHECK (is_fraud_label IN (0, 1)),
    injected_pattern      VARCHAR2(40),
    CONSTRAINT fk_fact_card   FOREIGN KEY (card_id)     REFERENCES dim_cardholder(card_id),
    CONSTRAINT fk_fact_merch  FOREIGN KEY (merchant_id) REFERENCES dim_merchant(merchant_id),
    CONSTRAINT fk_fact_date   FOREIGN KEY (date_key)    REFERENCES dim_date(date_key)
);

-- Composite covering index optimized for PARTITION BY card_id ORDER BY txn_ts velocity windows
CREATE INDEX idx_fact_card_ts     ON fact_card_transactions (card_id, txn_ts, txn_id);
CREATE INDEX idx_fact_date_chan   ON fact_card_transactions (date_key, channel);
CREATE INDEX idx_fact_fraud_label ON fact_card_transactions (is_fraud_label, txn_hour);
