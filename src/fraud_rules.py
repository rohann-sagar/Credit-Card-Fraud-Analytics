"""Rule-based fraud detection, statistical outlier scoring, and composite risk engine.

All rules are strictly causal or window-aligned with Oracle SQL analytic functions
(LAG, COUNT OVER RANGE, AVG/STDDEV OVER) to guarantee zero SQL-vs-Python drift.
"""

from __future__ import annotations

from typing import Tuple
import numpy as np
import pandas as pd

from src.config import (
    AMOUNT_OUTLIER_MIN_USD,
    CLEANED_DIR,
    COMPOSITE_ALERT_THRESHOLD,
    HIGH_RISK_MCCS,
    HIGH_RISK_THRESHOLD,
    IMPOSSIBLE_TRAVEL_MIN_KM,
    IMPOSSIBLE_TRAVEL_WINDOW_SEC,
    MCC_P95_MULTIPLIER,
    MICRO_PROBE_CASHOUT_MIN_USD,
    MICRO_PROBE_MAX_USD,
    MICRO_PROBE_WINDOW_SEC,
    MIDNIGHT_END_HOUR,
    MIDNIGHT_MIN_AMOUNT_USD,
    MIDNIGHT_START_HOUR,
    PHYSICAL_CHANNELS,
    PROCESSED_DIR,
    RAW_DIR,
    RULE_WEIGHTS,
    VELOCITY_MIN_TXNS,
    VELOCITY_WINDOW_SEC,
    ZSCORE_OUTLIER_THRESHOLD,
)


def haversine_km(lat1: np.ndarray, lon1: np.ndarray, lat2: np.ndarray, lon2: np.ndarray) -> np.ndarray:
    """Vectorized great-circle distance in kilometers between coordinate arrays."""
    earth_radius_km = 6371.0
    lat1_r, lon1_r = np.radians(lat1), np.radians(lon1)
    lat2_r, lon2_r = np.radians(lat2), np.radians(lon2)
    dlat = lat2_r - lat1_r
    dlon = lon2_r - lon1_r
    a = np.sin(dlat / 2.0) ** 2 + np.cos(lat1_r) * np.cos(lat2_r) * np.sin(dlon / 2.0) ** 2
    c = 2.0 * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))
    return earth_radius_km * c


def _compute_rolling_velocity_10m(df: pd.DataFrame) -> np.ndarray:
    """Count transactions per card within [t - 600s, t] matching SQL RANGE BETWEEN."""
    counts = np.ones(len(df), dtype=np.int64)
    epochs = df["txn_epoch_sec"].to_numpy(dtype=np.int64)
    # Group boundaries on pre-sorted (card_id, txn_epoch_sec)
    card_ids = df["card_id"].to_numpy()

    n = len(df)
    start = 0
    while start < n:
        end = start + 1
        cid = card_ids[start]
        while end < n and card_ids[end] == cid:
            end += 1

        left = start
        right = start
        for i in range(start, end):
            t_i = epochs[i]
            while left < end and epochs[left] < t_i - VELOCITY_WINDOW_SEC:
                left += 1
            # Include all peer timestamps equal to t_i (SQL RANGE semantics)
            while right < end and epochs[right] <= t_i:
                right += 1
            counts[i] = right - left
        start = end

    return counts


def apply_fraud_rules(
    cleaned_df: pd.DataFrame | None = None,
    merchants_df: pd.DataFrame | None = None,
    cardholders_df: pd.DataFrame | None = None,
    persist: bool = True,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Compute statistical features, evaluate 5 fraud rules, and assign risk tiers."""
    if cleaned_df is None:
        cleaned_df = pd.read_csv(CLEANED_DIR / "fact_transactions_cleaned.csv")
    if merchants_df is None:
        merchants_df = pd.read_csv(RAW_DIR / "merchants_dim.csv")
    if cardholders_df is None:
        cardholders_df = pd.read_csv(RAW_DIR / "cardholders_dim.csv")

    df = cleaned_df.copy()
    df["txn_ts"] = pd.to_datetime(df["txn_timestamp"])
    df = df.sort_values(["card_id", "txn_epoch_sec", "txn_id"], kind="mergesort").reset_index(drop=True)

    # Enrich with merchant MCC & risk tier
    df = df.merge(
        merchants_df[["merchant_id", "mcc_code", "mcc_category", "risk_tier"]],
        on="merchant_id",
        how="left",
    )

    # ---- Rule 1: Rolling 10-Minute Velocity Burst (midnight-safe epoch window) ----
    df["txns_in_10min"] = _compute_rolling_velocity_10m(df)
    df["rule_r1_velocity"] = (df["txns_in_10min"] >= VELOCITY_MIN_TXNS).astype(int)

    # ---- Rule 2: Personal Card Amount Z-Score & MCC P95 Outlier ----
    card_stats = (
        df.groupby("card_id")["amount_usd"]
        .agg(
            card_txn_count="count",
            card_mean_amt="mean",
            card_std_amt=lambda s: float(s.std(ddof=1)) if len(s) > 1 else 0.0,
            card_median_amt="median",
        )
        .reset_index()
    )
    df = df.merge(card_stats, on="card_id", how="left")

    # Robust MAD for diagnostic outlier analysis
    abs_dev = (df["amount_usd"] - df["card_median_amt"]).abs()
    card_mad = (
        abs_dev.groupby(df["card_id"])
        .median()
        .rename("card_mad_amt")
        .reset_index()
    )
    df = df.merge(card_mad, on="card_id", how="left")
    df["robust_mad_zscore"] = np.where(
        df["card_mad_amt"] > 0,
        0.6745 * (df["amount_usd"] - df["card_median_amt"]) / df["card_mad_amt"],
        0.0,
    ).round(3)

    df["amount_zscore"] = np.where(
        df["card_std_amt"] > 0,
        (df["amount_usd"] - df["card_mean_amt"]) / df["card_std_amt"],
        0.0,
    ).round(3)

    mcc_p95 = (
        df.groupby("mcc_category")["amount_usd"]
        .quantile(0.95)
        .rename("mcc_p95_amt")
        .reset_index()
    )
    df = df.merge(mcc_p95, on="mcc_category", how="left")

    df["rule_r2_amount_outlier"] = (
        (df["card_txn_count"] >= 5)
        & (df["card_std_amt"] > 0)
        & (df["amount_zscore"] >= ZSCORE_OUTLIER_THRESHOLD)
        & (df["amount_usd"] >= AMOUNT_OUTLIER_MIN_USD)
        & (df["amount_usd"] >= MCC_P95_MULTIPLIER * df["mcc_p95_amt"])
    ).astype(int)

    # ---- Rule 3: Midnight High-Risk Card-Not-Present (00:00–04:59) ----
    df["rule_r3_midnight_cnp"] = (
        (df["txn_hour"] >= MIDNIGHT_START_HOUR)
        & (df["txn_hour"] <= MIDNIGHT_END_HOUR)
        & (df["channel"].isin(["ECOM", "IN_APP"]))
        & (df["mcc_category"].isin(HIGH_RISK_MCCS))
        & (df["amount_usd"] >= MIDNIGHT_MIN_AMOUNT_USD)
        & ((df["auth_method"] == "NO_3DS") | (df["is_foreign_ip"] == 1))
    ).astype(int)

    # ---- Lag Features for Rules 4 & 5 (Strictly Causal per Card) ----
    df["prev_epoch_sec"] = df.groupby("card_id")["txn_epoch_sec"].shift(1)
    df["prev_city"] = df.groupby("card_id")["txn_city"].shift(1)
    df["prev_lat"] = df.groupby("card_id")["txn_lat"].shift(1)
    df["prev_lon"] = df.groupby("card_id")["txn_lon"].shift(1)
    df["prev_channel"] = df.groupby("card_id")["channel"].shift(1)
    df["prev_amount_usd"] = df.groupby("card_id")["amount_usd"].shift(1)

    df["sec_since_prev_txn"] = df["txn_epoch_sec"] - df["prev_epoch_sec"]

    valid_coords = df["prev_lat"].notna() & df["txn_lat"].notna()
    travel_km = np.zeros(len(df), dtype=float)
    travel_km[valid_coords] = haversine_km(
        df.loc[valid_coords, "prev_lat"].to_numpy(),
        df.loc[valid_coords, "prev_lon"].to_numpy(),
        df.loc[valid_coords, "txn_lat"].to_numpy(),
        df.loc[valid_coords, "txn_lon"].to_numpy(),
    )
    df["travel_km_from_prev"] = np.round(travel_km, 2)

    # ---- Rule 4: Impossible Physical Travel (<45 min, >=500 km, POS/ATM) ----
    df["rule_r4_impossible_travel"] = (
        df["prev_epoch_sec"].notna()
        & (df["sec_since_prev_txn"] > 0)
        & (df["sec_since_prev_txn"] <= IMPOSSIBLE_TRAVEL_WINDOW_SEC)
        & (df["prev_city"] != df["txn_city"])
        & (df["prev_city"] != "UNKNOWN")
        & (df["txn_city"] != "UNKNOWN")
        & (df["channel"].isin(PHYSICAL_CHANNELS))
        & (df["prev_channel"].isin(PHYSICAL_CHANNELS))
        & (df["travel_km_from_prev"] >= IMPOSSIBLE_TRAVEL_MIN_KM)
    ).astype(int)

    # ---- Rule 5: Micro-Probe (<= $5) -> High-Value Cashout (>= $380) within 15 min ----
    df["rule_r5_micro_probe_cashout"] = (
        df["prev_epoch_sec"].notna()
        & (df["sec_since_prev_txn"] >= 0)
        & (df["sec_since_prev_txn"] <= MICRO_PROBE_WINDOW_SEC)
        & (df["prev_amount_usd"] <= MICRO_PROBE_MAX_USD)
        & (df["amount_usd"] >= MICRO_PROBE_CASHOUT_MIN_USD)
    ).astype(int)

    # ---- Composite Weighted Risk Score & Alert Classification ----
    df["rules_triggered_count"] = (
        df["rule_r1_velocity"]
        + df["rule_r2_amount_outlier"]
        + df["rule_r3_midnight_cnp"]
        + df["rule_r4_impossible_travel"]
        + df["rule_r5_micro_probe_cashout"]
    )

    df["composite_risk_score"] = (
        df["rule_r1_velocity"] * RULE_WEIGHTS["R1_VELOCITY_BURST"]
        + df["rule_r2_amount_outlier"] * RULE_WEIGHTS["R2_HIGH_AMOUNT_ZSCORE"]
        + df["rule_r3_midnight_cnp"] * RULE_WEIGHTS["R3_MIDNIGHT_HIGH_RISK_ECOM"]
        + df["rule_r4_impossible_travel"] * RULE_WEIGHTS["R4_IMPOSSIBLE_TRAVEL"]
        + df["rule_r5_micro_probe_cashout"] * RULE_WEIGHTS["R5_MICRO_PROBE_CASHOUT"]
    ).clip(upper=100)

    df["is_flagged_fraud"] = (df["composite_risk_score"] >= COMPOSITE_ALERT_THRESHOLD).astype(int)

    df["risk_band"] = np.select(
        [
            df["composite_risk_score"] >= HIGH_RISK_THRESHOLD,
            df["composite_risk_score"] >= COMPOSITE_ALERT_THRESHOLD,
            df["composite_risk_score"] > 0,
        ],
        ["Critical (Auto-Hold)", "High (Analyst Review)", "Monitor (Low Score)"],
        default="Normal",
    )

    def _primary_rule(row: pd.Series) -> str:
        tags = []
        if row["rule_r4_impossible_travel"]:
            tags.append("R4_IMPOSSIBLE_TRAVEL")
        if row["rule_r5_micro_probe_cashout"]:
            tags.append("R5_MICRO_PROBE_CASHOUT")
        if row["rule_r1_velocity"]:
            tags.append("R1_VELOCITY_BURST")
        if row["rule_r2_amount_outlier"]:
            tags.append("R2_HIGH_AMOUNT_ZSCORE")
        if row["rule_r3_midnight_cnp"]:
            tags.append("R3_MIDNIGHT_HIGH_RISK_ECOM")
        return "|".join(tags) if tags else "NONE"

    df["triggered_rules_list"] = df.apply(_primary_rule, axis=1)
    df["primary_rule_triggered"] = df["triggered_rules_list"].str.split("|").str[0]

    # Evaluation outcome category per transaction for Power BI drill-down
    df["alert_outcome"] = np.select(
        [
            (df["is_flagged_fraud"] == 1) & (df["is_fraud_label"] == 1),
            (df["is_flagged_fraud"] == 1) & (df["is_fraud_label"] == 0),
            (df["is_flagged_fraud"] == 0) & (df["is_fraud_label"] == 1),
        ],
        ["True Positive", "False Positive", "False Negative"],
        default="True Negative",
    )

    # Daily summary table
    daily_summary = (
        df.groupby("txn_date", as_index=False)
        .agg(
            total_txns=("txn_id", "count"),
            total_volume_usd=("amount_usd", "sum"),
            labelled_fraud_txns=("is_fraud_label", "sum"),
            flagged_fraud_txns=("is_flagged_fraud", "sum"),
            true_positive_txns=("alert_outcome", lambda s: int((s == "True Positive").sum())),
            false_positive_txns=("alert_outcome", lambda s: int((s == "False Positive").sum())),
            fraud_loss_exposed_usd=("amount_usd", lambda s: float(s[df.loc[s.index, "is_fraud_label"] == 1].sum())),
            fraud_loss_prevented_usd=("amount_usd", lambda s: float(s[df.loc[s.index, "alert_outcome"] == "True Positive"].sum())),
        )
    )
    daily_summary["total_volume_usd"] = daily_summary["total_volume_usd"].round(2)
    daily_summary["fraud_loss_exposed_usd"] = daily_summary["fraud_loss_exposed_usd"].round(2)
    daily_summary["fraud_loss_prevented_usd"] = daily_summary["fraud_loss_prevented_usd"].round(2)

    if persist:
        PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
        df.drop(columns=["txn_ts"]).to_csv(PROCESSED_DIR / "fact_transactions_scored.csv", index=False)
        daily_summary.to_csv(PROCESSED_DIR / "daily_fraud_summary.csv", index=False)

    return df, daily_summary


if __name__ == "__main__":
    scored_df, daily_df = apply_fraud_rules()
    print(f"Scored {len(scored_df)} transactions.")
    print("Alert outcome breakdown:\n", scored_df["alert_outcome"].value_counts())
