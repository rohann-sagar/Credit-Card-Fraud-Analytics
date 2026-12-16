-- ============================================================================
-- Project 7: Credit Card Transaction and Fraud Pattern Analysis
-- File: 02_load_and_staging.sql
-- Purpose: Seed rule catalog, populate dim_date, quarantine DQ defects from
--          STG_CARD_TRANSACTIONS, deduplicate retries, and MERGE into FACT.
-- ============================================================================

-- 1. Seed Fraud Rule Reference Dimension
MERGE INTO dim_fraud_rule tgt
USING (
    SELECT 'NONE' AS rule_code, 'No Rule Triggered' AS rule_description, 0 AS risk_weight, 'Legitimate Baseline' AS rule_family FROM dual UNION ALL
    SELECT 'R1_VELOCITY_BURST', 'Rolling 10-Min Velocity (>=3 Txns)', 30, 'Velocity' FROM dual UNION ALL
    SELECT 'R2_HIGH_AMOUNT_ZSCORE', 'Personal Z-Score >=3.2 & >=1.35x MCC P95', 25, 'Amount Outlier' FROM dual UNION ALL
    SELECT 'R3_MIDNIGHT_HIGH_RISK_ECOM', 'Midnight (00-04h) High-Risk CNP', 20, 'Temporal / Channel' FROM dual UNION ALL
    SELECT 'R4_IMPOSSIBLE_TRAVEL', 'Physical POS/ATM >=500km in <=45m', 35, 'Geo-Velocity' FROM dual UNION ALL
    SELECT 'R5_MICRO_PROBE_CASHOUT', 'Probe <=$5 Followed by >=$380 in <=15m', 30, 'Sequence Pattern' FROM dual
) src
ON (tgt.rule_code = src.rule_code)
WHEN MATCHED THEN
    UPDATE SET tgt.rule_description = src.rule_description,
               tgt.risk_weight      = src.risk_weight,
               tgt.rule_family      = src.rule_family
WHEN NOT MATCHED THEN
    INSERT (rule_code, rule_description, risk_weight, rule_family)
    VALUES (src.rule_code, src.rule_description, src.risk_weight, src.rule_family);

-- 2. Populate Calendar Dimension (2026-07-01 through 2026-09-29)
MERGE INTO dim_date tgt
USING (
    SELECT
        DATE '2026-07-01' + (LEVEL - 1) AS date_key,
        TO_CHAR(DATE '2026-07-01' + (LEVEL - 1), 'YYYY-MM-DD') AS full_date_str,
        EXTRACT(YEAR FROM (DATE '2026-07-01' + (LEVEL - 1))) AS calendar_year,
        EXTRACT(MONTH FROM (DATE '2026-07-01' + (LEVEL - 1))) AS month_num,
        TO_CHAR(DATE '2026-07-01' + (LEVEL - 1), 'Mon YYYY') AS month_label,
        TO_NUMBER(TO_CHAR(DATE '2026-07-01' + (LEVEL - 1), 'D')) AS day_of_week_num,
        TRIM(TO_CHAR(DATE '2026-07-01' + (LEVEL - 1), 'Day')) AS day_name,
        CASE WHEN TO_CHAR(DATE '2026-07-01' + (LEVEL - 1), 'DY', 'NLS_DATE_LANGUAGE=ENGLISH') IN ('SAT', 'SUN') THEN 1 ELSE 0 END AS is_weekend
    FROM dual
    CONNECT BY LEVEL <= 91
) src
ON (tgt.date_key = src.date_key)
WHEN NOT MATCHED THEN
    INSERT (date_key, full_date_str, calendar_year, month_num, month_label, day_of_week_num, day_name, is_weekend)
    VALUES (src.date_key, src.full_date_str, src.calendar_year, src.month_num, src.month_label, src.day_of_week_num, src.day_name, src.is_weekend);

-- 3. Quarantine Non-Positive Amounts & Unparseable Timestamps
INSERT INTO audit_dq_exceptions (txn_id, card_id, txn_timestamp_raw, amount_usd, exception_type)
SELECT
    txn_id,
    card_id,
    txn_timestamp_raw,
    amount_usd,
    CASE
        WHEN amount_usd IS NULL OR amount_usd <= 0 THEN 'NON_POSITIVE_OR_NULL_AMOUNT'
        ELSE 'INVALID_TIMESTAMP'
    END
FROM stg_card_transactions
WHERE amount_usd IS NULL
   OR amount_usd <= 0
   OR COALESCE(
        TO_TIMESTAMP(TRIM(txn_timestamp_raw) DEFAULT NULL ON CONVERSION ERROR, 'YYYY-MM-DD HH24:MI:SS'),
        TO_TIMESTAMP(TRIM(txn_timestamp_raw) DEFAULT NULL ON CONVERSION ERROR, 'DD/MM/YYYY HH24:MI:SS')
      ) IS NULL;

-- 4. Quarantine Exact Duplicate TXN_IDs & Near-Duplicate POS Retries (<= 5 sec)
INSERT INTO audit_dq_exceptions (txn_id, card_id, txn_timestamp_raw, amount_usd, exception_type)
WITH parsed_stg AS (
    SELECT
        s.*,
        COALESCE(
            TO_TIMESTAMP(TRIM(s.txn_timestamp_raw) DEFAULT NULL ON CONVERSION ERROR, 'YYYY-MM-DD HH24:MI:SS'),
            TO_TIMESTAMP(TRIM(s.txn_timestamp_raw) DEFAULT NULL ON CONVERSION ERROR, 'DD/MM/YYYY HH24:MI:SS')
        ) AS parsed_ts
    FROM stg_card_transactions s
    WHERE s.amount_usd > 0
),
dedup_exact AS (
    SELECT
        p.*,
        ROW_NUMBER() OVER (PARTITION BY txn_id ORDER BY parsed_ts) AS rn_exact
    FROM parsed_stg p
    WHERE parsed_ts IS NOT NULL
),
dedup_near AS (
    SELECT
        d.*,
        LAG(parsed_ts) OVER (
            PARTITION BY card_id, merchant_id, amount_usd
            ORDER BY parsed_ts, txn_id
        ) AS prev_same_amt_ts
    FROM dedup_exact d
    WHERE rn_exact = 1
)
SELECT txn_id, card_id, txn_timestamp_raw, amount_usd, 'EXACT_TXN_ID_DUPLICATE'
FROM dedup_exact
WHERE rn_exact > 1
UNION ALL
SELECT txn_id, card_id, txn_timestamp_raw, amount_usd, 'NEAR_DUP_RETRY_LE_5SEC'
FROM dedup_near
WHERE prev_same_amt_ts IS NOT NULL
  AND (CAST(parsed_ts AS DATE) - CAST(prev_same_amt_ts AS DATE)) * 86400 BETWEEN 0 AND 5;

-- 5. Merge Valid, Deduplicated Records into Fact Table
MERGE INTO fact_card_transactions tgt
USING (
    WITH parsed_stg AS (
        SELECT
            s.*,
            COALESCE(
                TO_TIMESTAMP(TRIM(s.txn_timestamp_raw) DEFAULT NULL ON CONVERSION ERROR, 'YYYY-MM-DD HH24:MI:SS'),
                TO_TIMESTAMP(TRIM(s.txn_timestamp_raw) DEFAULT NULL ON CONVERSION ERROR, 'DD/MM/YYYY HH24:MI:SS')
            ) AS parsed_ts
        FROM stg_card_transactions s
        WHERE s.amount_usd > 0
    ),
    dedup_exact AS (
        SELECT
            p.*,
            ROW_NUMBER() OVER (PARTITION BY txn_id ORDER BY parsed_ts) AS rn_exact
        FROM parsed_stg p
        WHERE parsed_ts IS NOT NULL
    ),
    dedup_near AS (
        SELECT
            d.*,
            LAG(parsed_ts) OVER (
                PARTITION BY card_id, merchant_id, amount_usd
                ORDER BY parsed_ts, txn_id
            ) AS prev_same_amt_ts
        FROM dedup_exact d
        WHERE rn_exact = 1
    )
    SELECT
        txn_id,
        card_id,
        merchant_id,
        TRUNC(CAST(parsed_ts AS DATE)) AS date_key,
        parsed_ts AS txn_ts,
        ROUND((CAST(parsed_ts AS DATE) - DATE '1970-01-01') * 86400) AS txn_epoch_sec,
        EXTRACT(HOUR FROM parsed_ts) AS txn_hour,
        CASE WHEN EXTRACT(HOUR FROM parsed_ts) BETWEEN 0 AND 4 THEN 1 ELSE 0 END AS is_midnight_window,
        amount_usd,
        NVL(TRIM(currency), 'USD') AS currency,
        UPPER(TRIM(channel_raw)) AS channel,
        NVL(TRIM(txn_city), 'UNKNOWN') AS txn_city,
        txn_lat,
        txn_lon,
        UPPER(NVL(TRIM(auth_method), 'UNKNOWN')) AS auth_method,
        NVL(is_foreign_ip, 0) AS is_foreign_ip,
        NVL(is_fraud_label, 0) AS is_fraud_label,
        injected_pattern
    FROM dedup_near
    WHERE prev_same_amt_ts IS NULL
       OR (CAST(parsed_ts AS DATE) - CAST(prev_same_amt_ts AS DATE)) * 86400 > 5
) src
ON (tgt.txn_id = src.txn_id)
WHEN NOT MATCHED THEN
    INSERT (
        txn_id, card_id, merchant_id, date_key, txn_ts, txn_epoch_sec,
        txn_hour, is_midnight_window, amount_usd, currency, channel,
        txn_city, txn_lat, txn_lon, auth_method, is_foreign_ip,
        is_fraud_label, injected_pattern
    )
    VALUES (
        src.txn_id, src.card_id, src.merchant_id, src.date_key, src.txn_ts, src.txn_epoch_sec,
        src.txn_hour, src.is_midnight_window, src.amount_usd, src.currency, src.channel,
        src.txn_city, src.txn_lat, src.txn_lon, src.auth_method, src.is_foreign_ip,
        src.is_fraud_label, src.injected_pattern
    );

COMMIT;
