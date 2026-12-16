"""SQLite window-function parity verifier mirroring Oracle SQL fraud logic."""

from __future__ import annotations

import math
import sqlite3
from typing import Dict
import pandas as pd

from src.config import CLEANED_DIR, PROCESSED_DIR, RAW_DIR


SQL_PARITY_QUERY = """
WITH enriched AS (
    SELECT
        f.txn_id,
        f.card_id,
        f.merchant_id,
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
        m.mcc_category
    FROM fact_transactions_cleaned f
    JOIN merchants_dim m ON f.merchant_id = m.merchant_id
),
mcc_ranked AS (
    SELECT
        mcc_category,
        amount_usd,
        ROW_NUMBER() OVER (PARTITION BY mcc_category ORDER BY amount_usd) AS rn,
        COUNT(*) OVER (PARTITION BY mcc_category) AS cnt
    FROM enriched
),
mcc_p95_tbl AS (
    -- Matches pandas quantile(0.95) linear interpolation: pos = 0.95 * (cnt - 1) + 1
    SELECT
        mcc_category,
        MAX(CASE WHEN rn = CAST(1 + 0.95 * (cnt - 1) AS INTEGER) THEN amount_usd END)
        + (0.95 * (MAX(cnt) - 1) - CAST(0.95 * (MAX(cnt) - 1) AS INTEGER))
          * (
              MAX(CASE WHEN rn = CAST(1 + 0.95 * (cnt - 1) AS INTEGER) + 1 THEN amount_usd END)
              - MAX(CASE WHEN rn = CAST(1 + 0.95 * (cnt - 1) AS INTEGER) THEN amount_usd END)
            ) AS mcc_p95_amt
    FROM mcc_ranked
    GROUP BY mcc_category
),
card_window_stats AS (
    SELECT
        e.*,
        mp.mcc_p95_amt,
        COUNT(*) OVER (
            PARTITION BY e.card_id
            ORDER BY e.txn_epoch_sec
            RANGE BETWEEN 600 PRECEDING AND CURRENT ROW
        ) AS sql_txns_in_10min,
        COUNT(*) OVER (PARTITION BY e.card_id) AS card_txn_count,
        AVG(e.amount_usd) OVER (PARTITION BY e.card_id) AS card_mean_amt,
        LAG(e.txn_epoch_sec) OVER (PARTITION BY e.card_id ORDER BY e.txn_epoch_sec, e.txn_id) AS prev_epoch_sec,
        LAG(e.txn_city)      OVER (PARTITION BY e.card_id ORDER BY e.txn_epoch_sec, e.txn_id) AS prev_city,
        LAG(e.txn_lat)       OVER (PARTITION BY e.card_id ORDER BY e.txn_epoch_sec, e.txn_id) AS prev_lat,
        LAG(e.txn_lon)       OVER (PARTITION BY e.card_id ORDER BY e.txn_epoch_sec, e.txn_id) AS prev_lon,
        LAG(e.channel)       OVER (PARTITION BY e.card_id ORDER BY e.txn_epoch_sec, e.txn_id) AS prev_channel,
        LAG(e.amount_usd)    OVER (PARTITION BY e.card_id ORDER BY e.txn_epoch_sec, e.txn_id) AS prev_amount_usd
    FROM enriched e
    JOIN mcc_p95_tbl mp ON e.mcc_category = mp.mcc_category
),
card_sd AS (
    SELECT
        card_id,
        CASE
            WHEN COUNT(*) > 1 THEN SQRT(SUM((amount_usd - card_mean_amt) * (amount_usd - card_mean_amt)) / (COUNT(*) - 1.0))
            ELSE 0.0
        END AS card_std_amt
    FROM card_window_stats
    GROUP BY card_id
),
scored AS (
    SELECT
        w.*,
        sd.card_std_amt,
        CASE
            WHEN sd.card_std_amt > 0 THEN ROUND((w.amount_usd - w.card_mean_amt) / sd.card_std_amt, 3)
            ELSE 0.0
        END AS sql_zscore,
        CASE
            WHEN w.prev_lat IS NOT NULL AND w.txn_lat IS NOT NULL
            THEN haversine_km(w.prev_lat, w.prev_lon, w.txn_lat, w.txn_lon)
            ELSE 0.0
        END AS sql_travel_km
    FROM card_window_stats w
    JOIN card_sd sd ON w.card_id = sd.card_id
)
SELECT
    txn_id,
    sql_txns_in_10min,
    CASE WHEN sql_txns_in_10min >= 3 THEN 1 ELSE 0 END AS sql_r1_velocity,
    CASE
        WHEN card_txn_count >= 5
         AND card_std_amt > 0
         AND sql_zscore >= 3.2
         AND amount_usd >= 650.0
         AND amount_usd >= 1.35 * mcc_p95_amt
        THEN 1 ELSE 0
    END AS sql_r2_amount_outlier,
    CASE
        WHEN txn_hour BETWEEN 0 AND 4
         AND channel IN ('ECOM', 'IN_APP')
         AND mcc_category IN ('Electronics & Gadgets', 'Digital Goods & Gaming', 'Luxury Retail', 'Wire & Quasi-Cash')
         AND amount_usd >= 350.0
         AND (auth_method = 'NO_3DS' OR is_foreign_ip = 1)
        THEN 1 ELSE 0
    END AS sql_r3_midnight_cnp,
    CASE
        WHEN prev_epoch_sec IS NOT NULL
         AND (txn_epoch_sec - prev_epoch_sec) > 0
         AND (txn_epoch_sec - prev_epoch_sec) <= 2700
         AND prev_city != txn_city
         AND prev_city != 'UNKNOWN'
         AND txn_city != 'UNKNOWN'
         AND channel IN ('POS', 'ATM')
         AND prev_channel IN ('POS', 'ATM')
         AND ROUND(sql_travel_km, 2) >= 500.0
        THEN 1 ELSE 0
    END AS sql_r4_impossible_travel,
    CASE
        WHEN prev_epoch_sec IS NOT NULL
         AND (txn_epoch_sec - prev_epoch_sec) BETWEEN 0 AND 900
         AND prev_amount_usd <= 5.00
         AND amount_usd >= 380.0
        THEN 1 ELSE 0
    END AS sql_r5_micro_probe_cashout
FROM scored
ORDER BY txn_id;
"""


def _sqlite_haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, l1, p2, l2 = map(math.radians, (lat1, lon1, lat2, lon2))
    a = math.sin((p2 - p1) / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin((l2 - l1) / 2.0) ** 2
    return r * 2.0 * math.asin(math.sqrt(min(1.0, max(0.0, a))))


def verify_sql_python_parity(
    cleaned_df: pd.DataFrame | None = None,
    merchants_df: pd.DataFrame | None = None,
    scored_df: pd.DataFrame | None = None,
) -> Dict:
    """Run SQL window queries in SQLite and verify exact parity with Python fraud flags."""
    if cleaned_df is None:
        cleaned_df = pd.read_csv(CLEANED_DIR / "fact_transactions_cleaned.csv")
    if merchants_df is None:
        merchants_df = pd.read_csv(RAW_DIR / "merchants_dim.csv")
    if scored_df is None:
        scored_df = pd.read_csv(PROCESSED_DIR / "fact_transactions_scored.csv")

    conn = sqlite3.connect(":memory:")
    conn.create_function("SQRT", 1, math.sqrt)
    conn.create_function("haversine_km", 4, _sqlite_haversine)

    cleaned_df.to_sql("fact_transactions_cleaned", conn, index=False, if_exists="replace")
    merchants_df.to_sql("merchants_dim", conn, index=False, if_exists="replace")

    sql_res = pd.read_sql_query(SQL_PARITY_QUERY, conn)
    conn.close()

    py_res = scored_df[
        [
            "txn_id",
            "txns_in_10min",
            "rule_r1_velocity",
            "rule_r2_amount_outlier",
            "rule_r3_midnight_cnp",
            "rule_r4_impossible_travel",
            "rule_r5_micro_probe_cashout",
        ]
    ].sort_values("txn_id").reset_index(drop=True)

    sql_res = sql_res.sort_values("txn_id").reset_index(drop=True)

    parity = {
        "row_count_match": len(sql_res) == len(py_res),
        "r1_velocity_exact_match": bool((sql_res["sql_r1_velocity"] == py_res["rule_r1_velocity"]).all()),
        "r2_amount_outlier_exact_match": bool((sql_res["sql_r2_amount_outlier"] == py_res["rule_r2_amount_outlier"]).all()),
        "r3_midnight_cnp_exact_match": bool((sql_res["sql_r3_midnight_cnp"] == py_res["rule_r3_midnight_cnp"]).all()),
        "r4_impossible_travel_exact_match": bool((sql_res["sql_r4_impossible_travel"] == py_res["rule_r4_impossible_travel"]).all()),
        "r5_micro_probe_exact_match": bool((sql_res["sql_r5_micro_probe_cashout"] == py_res["rule_r5_micro_probe_cashout"]).all()),
        "txns_in_10min_exact_match": bool((sql_res["sql_txns_in_10min"] == py_res["txns_in_10min"]).all()),
        "total_rows_verified": int(len(sql_res)),
    }
    parity["all_checks_passed"] = all(
        parity[k]
        for k in [
            "row_count_match",
            "r1_velocity_exact_match",
            "r2_amount_outlier_exact_match",
            "r3_midnight_cnp_exact_match",
            "r4_impossible_travel_exact_match",
            "r5_micro_probe_exact_match",
            "txns_in_10min_exact_match",
        ]
    )
    return parity


if __name__ == "__main__":
    res = verify_sql_python_parity()
    print("SQL vs Python Parity Results:", res)
