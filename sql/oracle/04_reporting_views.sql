-- ============================================================================
-- Project 7: Credit Card Transaction and Fraud Pattern Analysis
-- File: 04_reporting_views.sql
-- Purpose: Production Oracle Views consumed by Power BI & Fraud Ops Analysts
-- ============================================================================

-- ----------------------------------------------------------------------------
-- View 1: VW_SCORED_TRANSACTIONS (Core analytic view powering all KPIs)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_scored_transactions AS
WITH mcc_p95 AS (
    SELECT DISTINCT
        m.mcc_category,
        PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY f.amount_usd)
            OVER (PARTITION BY m.mcc_category) AS mcc_p95_amt
    FROM fact_card_transactions f
    JOIN dim_merchant m ON f.merchant_id = m.merchant_id
),
base_analytics AS (
    SELECT
        f.txn_id,
        f.card_id,
        f.merchant_id,
        f.date_key,
        f.txn_ts,
        f.txn_epoch_sec,
        f.txn_hour,
        f.is_midnight_window,
        f.amount_usd,
        f.channel,
        f.txn_city,
        f.txn_lat,
        f.txn_lon,
        f.auth_method,
        f.is_foreign_ip,
        f.is_fraud_label,
        m.merchant_name,
        m.mcc_code,
        m.mcc_category,
        m.risk_tier AS merchant_risk_tier,
        c.card_network,
        c.card_tier,
        c.home_city,
        mp.mcc_p95_amt,
        COUNT(*) OVER (
            PARTITION BY f.card_id
            ORDER BY f.txn_ts
            RANGE BETWEEN INTERVAL '10' MINUTE PRECEDING AND CURRENT ROW
        ) AS txns_in_10min,
        COUNT(*) OVER (PARTITION BY f.card_id) AS card_txn_count,
        AVG(f.amount_usd) OVER (PARTITION BY f.card_id) AS card_mean_amt,
        STDDEV(f.amount_usd) OVER (PARTITION BY f.card_id) AS card_std_amt,
        LAG(f.txn_epoch_sec) OVER (PARTITION BY f.card_id ORDER BY f.txn_epoch_sec, f.txn_id) AS prev_epoch_sec,
        LAG(f.txn_city)      OVER (PARTITION BY f.card_id ORDER BY f.txn_epoch_sec, f.txn_id) AS prev_city,
        LAG(f.txn_lat)       OVER (PARTITION BY f.card_id ORDER BY f.txn_epoch_sec, f.txn_id) AS prev_lat,
        LAG(f.txn_lon)       OVER (PARTITION BY f.card_id ORDER BY f.txn_epoch_sec, f.txn_id) AS prev_lon,
        LAG(f.channel)       OVER (PARTITION BY f.card_id ORDER BY f.txn_epoch_sec, f.txn_id) AS prev_channel,
        LAG(f.amount_usd)    OVER (PARTITION BY f.card_id ORDER BY f.txn_epoch_sec, f.txn_id) AS prev_amount_usd
    FROM fact_card_transactions f
    JOIN dim_merchant m   ON f.merchant_id = m.merchant_id
    JOIN dim_cardholder c ON f.card_id = c.card_id
    JOIN mcc_p95 mp       ON m.mcc_category = mp.mcc_category
),
rule_flags AS (
    SELECT
        b.*,
        CASE WHEN b.card_std_amt > 0 THEN ROUND((b.amount_usd - b.card_mean_amt) / b.card_std_amt, 3) ELSE 0 END AS amount_zscore,
        CASE WHEN b.txns_in_10min >= 3 THEN 1 ELSE 0 END AS rule_r1_velocity,
        CASE
            WHEN b.card_txn_count >= 5 AND b.card_std_amt > 0
             AND ROUND((b.amount_usd - b.card_mean_amt) / b.card_std_amt, 3) >= 3.2
             AND b.amount_usd >= 650 AND b.amount_usd >= 1.35 * b.mcc_p95_amt
            THEN 1 ELSE 0
        END AS rule_r2_amount_outlier,
        CASE
            WHEN b.txn_hour BETWEEN 0 AND 4 AND b.channel IN ('ECOM', 'IN_APP')
             AND b.mcc_category IN ('Electronics & Gadgets', 'Digital Goods & Gaming', 'Luxury Retail', 'Wire & Quasi-Cash')
             AND b.amount_usd >= 350 AND (b.auth_method = 'NO_3DS' OR b.is_foreign_ip = 1)
            THEN 1 ELSE 0
        END AS rule_r3_midnight_cnp,
        CASE
            WHEN b.prev_epoch_sec IS NOT NULL
             AND (b.txn_epoch_sec - b.prev_epoch_sec) BETWEEN 1 AND 2700
             AND b.prev_city <> b.txn_city AND b.prev_city <> 'UNKNOWN' AND b.txn_city <> 'UNKNOWN'
             AND b.channel IN ('POS', 'ATM') AND b.prev_channel IN ('POS', 'ATM')
             AND ROUND(6371 * ACOS(LEAST(1, GREATEST(-1,
                    SIN(b.prev_lat * 0.0174532925) * SIN(b.txn_lat * 0.0174532925)
                    + COS(b.prev_lat * 0.0174532925) * COS(b.txn_lat * 0.0174532925)
                      * COS((b.txn_lon - b.prev_lon) * 0.0174532925)
                ))), 2) >= 500
            THEN 1 ELSE 0
        END AS rule_r4_impossible_travel,
        CASE
            WHEN b.prev_epoch_sec IS NOT NULL
             AND (b.txn_epoch_sec - b.prev_epoch_sec) BETWEEN 0 AND 900
             AND b.prev_amount_usd <= 5.00 AND b.amount_usd >= 380.00
            THEN 1 ELSE 0
        END AS rule_r5_micro_probe_cashout
    FROM base_analytics b
)
SELECT
    r.txn_id,
    r.card_id,
    r.merchant_id,
    r.date_key,
    r.txn_ts,
    r.txn_hour,
    r.is_midnight_window,
    r.amount_usd,
    r.channel,
    r.txn_city,
    r.auth_method,
    r.is_foreign_ip,
    r.merchant_name,
    r.mcc_category,
    r.merchant_risk_tier,
    r.card_network,
    r.card_tier,
    r.home_city,
    r.txns_in_10min,
    r.amount_zscore,
    r.rule_r1_velocity,
    r.rule_r2_amount_outlier,
    r.rule_r3_midnight_cnp,
    r.rule_r4_impossible_travel,
    r.rule_r5_micro_probe_cashout,
    LEAST(100,
          r.rule_r1_velocity * 30
        + r.rule_r2_amount_outlier * 25
        + r.rule_r3_midnight_cnp * 20
        + r.rule_r4_impossible_travel * 35
        + r.rule_r5_micro_probe_cashout * 30
    ) AS composite_risk_score,
    CASE
        WHEN LEAST(100, r.rule_r1_velocity * 30 + r.rule_r2_amount_outlier * 25 + r.rule_r3_midnight_cnp * 20 + r.rule_r4_impossible_travel * 35 + r.rule_r5_micro_probe_cashout * 30) >= 20
        THEN 1 ELSE 0
    END AS is_flagged_fraud,
    r.is_fraud_label
FROM rule_flags r;

-- ----------------------------------------------------------------------------
-- View 2: VW_FLAGGED_TRANSACTIONS (Power BI Flagged Investigation Queue)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_flagged_transactions AS
SELECT
    s.*,
    CASE
        WHEN s.composite_risk_score >= 45 THEN 'Critical (Auto-Hold)'
        ELSE 'High (Analyst Review)'
    END AS risk_band,
    CASE
        WHEN s.is_flagged_fraud = 1 AND s.is_fraud_label = 1 THEN 'True Positive'
        ELSE 'False Positive'
    END AS alert_outcome
FROM vw_scored_transactions s
WHERE s.is_flagged_fraud = 1;

-- ----------------------------------------------------------------------------
-- View 3: VW_HOURLY_MIDNIGHT_PATTERN (Hourly Diurnal & Midnight Surge View)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_hourly_midnight_pattern AS
SELECT
    txn_hour,
    is_midnight_window,
    COUNT(*) AS total_txns,
    SUM(amount_usd) AS total_volume_usd,
    SUM(is_fraud_label) AS labelled_fraud_txns,
    SUM(is_flagged_fraud) AS flagged_fraud_txns,
    ROUND(SUM(is_fraud_label) / COUNT(*) * 100, 3) AS labelled_fraud_rate_pct,
    ROUND(SUM(is_flagged_fraud) / COUNT(*) * 100, 3) AS flagged_rate_pct
FROM vw_scored_transactions
GROUP BY txn_hour, is_midnight_window
ORDER BY txn_hour;

-- ----------------------------------------------------------------------------
-- View 4: VW_DQ_EXCEPTION_SUMMARY (Data Quality Audit View)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_dq_exception_summary AS
SELECT
    exception_type,
    COUNT(*) AS quarantined_rows,
    SUM(NVL(amount_usd, 0)) AS quarantined_amount_usd,
    MIN(detected_at) AS first_detected_at,
    MAX(detected_at) AS last_detected_at
FROM audit_dq_exceptions
GROUP BY exception_type;
