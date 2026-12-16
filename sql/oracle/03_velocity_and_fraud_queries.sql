-- ============================================================================
-- Project 7: Credit Card Transaction and Fraud Pattern Analysis
-- File: 03_velocity_and_fraud_queries.sql
-- Purpose: Oracle SQL window-function fraud detection, midnight-crossing
--          velocity checks, statistical Z-score outliers, and Precision/Recall
--          verification against labelled fraud.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- Query 1: Midnight-Safe Rolling 10-Minute Velocity Check (Window Function)
-- Uses true TIMESTAMP RANGE BETWEEN INTERVAL '10' MINUTE PRECEDING so
-- transactions at 23:58:10 and 00:02:15 are evaluated in the same window.
-- ----------------------------------------------------------------------------
SELECT
    txn_id,
    card_id,
    txn_ts,
    amount_usd,
    channel,
    is_fraud_label,
    COUNT(*) OVER (
        PARTITION BY card_id
        ORDER BY txn_ts
        RANGE BETWEEN INTERVAL '10' MINUTE PRECEDING AND CURRENT ROW
    ) AS txns_in_10min,
    SUM(amount_usd) OVER (
        PARTITION BY card_id
        ORDER BY txn_ts
        RANGE BETWEEN INTERVAL '10' MINUTE PRECEDING AND CURRENT ROW
    ) AS spend_in_10min_usd
FROM fact_card_transactions
ORDER BY card_id, txn_ts;

-- ----------------------------------------------------------------------------
-- Query 2: Midnight Boundary Test Verification (23:50 to 00:10 Rollovers)
-- Explicitly verifies cards executing rapid velocity bursts across midnight.
-- ----------------------------------------------------------------------------
WITH velocity_flags AS (
    SELECT
        txn_id,
        card_id,
        txn_ts,
        txn_hour,
        amount_usd,
        is_fraud_label,
        LAG(txn_ts) OVER (PARTITION BY card_id ORDER BY txn_ts, txn_id) AS prev_txn_ts,
        COUNT(*) OVER (
            PARTITION BY card_id
            ORDER BY txn_ts
            RANGE BETWEEN INTERVAL '10' MINUTE PRECEDING AND CURRENT ROW
        ) AS txns_in_10min
    FROM fact_card_transactions
)
SELECT
    txn_id,
    card_id,
    prev_txn_ts,
    txn_ts,
    txns_in_10min,
    amount_usd,
    is_fraud_label
FROM velocity_flags
WHERE txns_in_10min >= 3
  AND prev_txn_ts IS NOT NULL
  AND EXTRACT(HOUR FROM prev_txn_ts) = 23
  AND txn_hour = 0
ORDER BY txn_ts;

-- ----------------------------------------------------------------------------
-- Query 3: Full 5-Rule Fraud Scoring & Precision/Recall Evaluation
-- ----------------------------------------------------------------------------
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
        m.mcc_category,
        f.txn_ts,
        f.txn_epoch_sec,
        f.txn_hour,
        f.amount_usd,
        f.channel,
        f.txn_city,
        f.txn_lat,
        f.txn_lon,
        f.auth_method,
        f.is_foreign_ip,
        f.is_fraud_label,
        mp.mcc_p95_amt,
        -- R1: Rolling 10-minute transaction velocity
        COUNT(*) OVER (
            PARTITION BY f.card_id
            ORDER BY f.txn_ts
            RANGE BETWEEN INTERVAL '10' MINUTE PRECEDING AND CURRENT ROW
        ) AS txns_in_10min,
        -- R2: Personal card spending baseline
        COUNT(*) OVER (PARTITION BY f.card_id) AS card_txn_count,
        AVG(f.amount_usd) OVER (PARTITION BY f.card_id) AS card_mean_amt,
        STDDEV(f.amount_usd) OVER (PARTITION BY f.card_id) AS card_std_amt,
        -- R4 & R5: Strictly causal LAG features
        LAG(f.txn_epoch_sec) OVER (PARTITION BY f.card_id ORDER BY f.txn_epoch_sec, f.txn_id) AS prev_epoch_sec,
        LAG(f.txn_city)      OVER (PARTITION BY f.card_id ORDER BY f.txn_epoch_sec, f.txn_id) AS prev_city,
        LAG(f.txn_lat)       OVER (PARTITION BY f.card_id ORDER BY f.txn_epoch_sec, f.txn_id) AS prev_lat,
        LAG(f.txn_lon)       OVER (PARTITION BY f.card_id ORDER BY f.txn_epoch_sec, f.txn_id) AS prev_lon,
        LAG(f.channel)       OVER (PARTITION BY f.card_id ORDER BY f.txn_epoch_sec, f.txn_id) AS prev_channel,
        LAG(f.amount_usd)    OVER (PARTITION BY f.card_id ORDER BY f.txn_epoch_sec, f.txn_id) AS prev_amount_usd
    FROM fact_card_transactions f
    JOIN dim_merchant m ON f.merchant_id = m.merchant_id
    JOIN mcc_p95 mp ON m.mcc_category = mp.mcc_category
),
rule_flags AS (
    SELECT
        b.*,
        CASE
            WHEN b.card_std_amt > 0 THEN ROUND((b.amount_usd - b.card_mean_amt) / b.card_std_amt, 3)
            ELSE 0
        END AS amount_zscore,
        CASE
            WHEN b.prev_lat IS NOT NULL AND b.txn_lat IS NOT NULL THEN
                ROUND(6371 * ACOS(LEAST(1, GREATEST(-1,
                    SIN(b.prev_lat * 0.0174532925) * SIN(b.txn_lat * 0.0174532925)
                    + COS(b.prev_lat * 0.0174532925) * COS(b.txn_lat * 0.0174532925)
                      * COS((b.txn_lon - b.prev_lon) * 0.0174532925)
                ))), 2)
            ELSE 0
        END AS travel_km_from_prev,
        CASE WHEN b.txns_in_10min >= 3 THEN 1 ELSE 0 END AS rule_r1_velocity,
        CASE
            WHEN b.card_txn_count >= 5
             AND b.card_std_amt > 0
             AND ROUND((b.amount_usd - b.card_mean_amt) / b.card_std_amt, 3) >= 3.2
             AND b.amount_usd >= 650
             AND b.amount_usd >= 1.35 * b.mcc_p95_amt
            THEN 1 ELSE 0
        END AS rule_r2_amount_outlier,
        CASE
            WHEN b.txn_hour BETWEEN 0 AND 4
             AND b.channel IN ('ECOM', 'IN_APP')
             AND b.mcc_category IN ('Electronics & Gadgets', 'Digital Goods & Gaming', 'Luxury Retail', 'Wire & Quasi-Cash')
             AND b.amount_usd >= 350
             AND (b.auth_method = 'NO_3DS' OR b.is_foreign_ip = 1)
            THEN 1 ELSE 0
        END AS rule_r3_midnight_cnp,
        CASE
            WHEN b.prev_epoch_sec IS NOT NULL
             AND (b.txn_epoch_sec - b.prev_epoch_sec) > 0
             AND (b.txn_epoch_sec - b.prev_epoch_sec) <= 2700
             AND b.prev_city <> b.txn_city
             AND b.prev_city <> 'UNKNOWN'
             AND b.txn_city <> 'UNKNOWN'
             AND b.channel IN ('POS', 'ATM')
             AND b.prev_channel IN ('POS', 'ATM')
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
             AND b.prev_amount_usd <= 5.00
             AND b.amount_usd >= 380.00
            THEN 1 ELSE 0
        END AS rule_r5_micro_probe_cashout
    FROM base_analytics b
),
composite_scored AS (
    SELECT
        r.*,
        LEAST(100,
              r.rule_r1_velocity * 30
            + r.rule_r2_amount_outlier * 25
            + r.rule_r3_midnight_cnp * 20
            + r.rule_r4_impossible_travel * 35
            + r.rule_r5_micro_probe_cashout * 30
        ) AS composite_risk_score
    FROM rule_flags r
),
final_pred AS (
    SELECT
        c.*,
        CASE WHEN composite_risk_score >= 20 THEN 1 ELSE 0 END AS is_flagged_fraud
    FROM composite_scored c
)
SELECT
    COUNT(*) AS total_txns,
    SUM(is_fraud_label) AS labelled_fraud,
    SUM(is_flagged_fraud) AS flagged_fraud,
    SUM(CASE WHEN is_flagged_fraud = 1 AND is_fraud_label = 1 THEN 1 ELSE 0 END) AS true_positives,
    SUM(CASE WHEN is_flagged_fraud = 1 AND is_fraud_label = 0 THEN 1 ELSE 0 END) AS false_positives,
    SUM(CASE WHEN is_flagged_fraud = 0 AND is_fraud_label = 1 THEN 1 ELSE 0 END) AS false_negatives,
    ROUND(
        SUM(CASE WHEN is_flagged_fraud = 1 AND is_fraud_label = 1 THEN 1 ELSE 0 END)
        / NULLIF(SUM(is_flagged_fraud), 0), 4
    ) AS precision_score,
    ROUND(
        SUM(CASE WHEN is_flagged_fraud = 1 AND is_fraud_label = 1 THEN 1 ELSE 0 END)
        / NULLIF(SUM(is_fraud_label), 0), 4
    ) AS recall_score
FROM final_pred;
