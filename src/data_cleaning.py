"""Deterministic data cleaning, validation, and duplicate quarantine pipeline."""

from __future__ import annotations

import json
from typing import Dict, Tuple
import pandas as pd

from src.config import (
    CLEANED_DIR,
    NEAR_DUPLICATE_WINDOW_SEC,
    RAW_DIR,
)


def _parse_mixed_timestamps(series: pd.Series) -> pd.Series:
    """Parse ISO-8601 and DD/MM/YYYY timestamp strings into UTC-naive datetime64[ns]."""
    cleaned = series.astype(str).str.strip()
    parsed = pd.to_datetime(cleaned, format="%Y-%m-%d %H:%M:%S", errors="coerce")
    mask_na = parsed.isna()
    if mask_na.any():
        parsed.loc[mask_na] = pd.to_datetime(
            cleaned.loc[mask_na], format="%d/%m/%Y %H:%M:%S", errors="coerce"
        )
    return parsed


def clean_transactions(
    raw_df: pd.DataFrame | None = None,
    cardholders_df: pd.DataFrame | None = None,
    merchants_df: pd.DataFrame | None = None,
    persist: bool = True,
) -> Tuple[pd.DataFrame, Dict]:
    """Clean raw card transactions, quarantine duplicates/anomalies, and return DQ metrics."""
    if raw_df is None:
        raw_df = pd.read_csv(RAW_DIR / "card_transactions_raw.csv")
    if cardholders_df is None:
        cardholders_df = pd.read_csv(RAW_DIR / "cardholders_dim.csv")
    if merchants_df is None:
        merchants_df = pd.read_csv(RAW_DIR / "merchants_dim.csv")

    df = raw_df.copy()
    dq_metrics: Dict = {
        "raw_row_count": int(len(df)),
        "raw_fraud_count": int(df["is_fraud_label"].sum()),
    }

    # 1. String standardization & missing-value audit flags
    df["channel_raw"] = df["channel"]
    df["channel"] = df["channel"].astype(str).str.strip().str.upper()
    casing_fixed = int((df["channel_raw"].astype(str) != df["channel"]).sum())
    df.drop(columns=["channel_raw"], inplace=True)

    missing_city_count = int(df["txn_city"].isna().sum())
    missing_auth_count = int(df["auth_method"].isna().sum())
    df["txn_city"] = df["txn_city"].fillna("UNKNOWN").astype(str).str.strip()
    df["auth_method"] = df["auth_method"].fillna("UNKNOWN").astype(str).str.strip().str.upper()

    # 2. Mixed timestamp parsing
    df["txn_ts"] = _parse_mixed_timestamps(df["txn_timestamp"])
    invalid_ts_mask = df["txn_ts"].isna()
    invalid_ts_df = df.loc[invalid_ts_mask].copy()
    invalid_ts_df["anomaly_reason"] = "INVALID_TIMESTAMP"
    df = df.loc[~invalid_ts_mask].copy()

    # Exact integer epoch seconds regardless of pandas datetime resolution ([s]/[us]/[ns])
    df["txn_epoch_sec"] = ((df["txn_ts"] - pd.Timestamp("1970-01-01")) // pd.Timedelta("1s")).astype("int64")
    df["txn_date"] = df["txn_ts"].dt.strftime("%Y-%m-%d")
    df["txn_hour"] = df["txn_ts"].dt.hour.astype(int)
    df["is_midnight_window"] = df["txn_hour"].between(0, 4).astype(int)

    # 3. Non-positive amount anomalies (<= 0)
    non_pos_mask = df["amount_usd"].isna() | (df["amount_usd"] <= 0)
    non_pos_df = df.loc[non_pos_mask].copy()
    non_pos_df["anomaly_reason"] = "NON_POSITIVE_OR_NULL_AMOUNT"
    df = df.loc[~non_pos_mask].copy()

    # 4. Exact duplicate txn_id removal
    df = df.sort_values(["txn_epoch_sec", "txn_id"], kind="mergesort").reset_index(drop=True)
    exact_dup_mask = df.duplicated(subset=["txn_id"], keep="first")
    exact_dup_df = df.loc[exact_dup_mask].copy()
    exact_dup_df["dup_type"] = "EXACT_TXN_ID"
    df = df.loc[~exact_dup_mask].copy()

    # 5. Near-duplicate POS/gateway retry removal (same card, merchant, amount within <= 5s)
    df = df.sort_values(
        ["card_id", "merchant_id", "amount_usd", "txn_epoch_sec", "txn_id"],
        kind="mergesort",
    ).reset_index(drop=True)

    same_key = (
        (df["card_id"] == df["card_id"].shift(1))
        & (df["merchant_id"] == df["merchant_id"].shift(1))
        & (df["amount_usd"] == df["amount_usd"].shift(1))
    )
    sec_diff = df["txn_epoch_sec"] - df["txn_epoch_sec"].shift(1)
    near_dup_mask = same_key & (sec_diff >= 0) & (sec_diff <= NEAR_DUPLICATE_WINDOW_SEC)

    near_dup_df = df.loc[near_dup_mask].copy()
    near_dup_df["dup_type"] = "NEAR_DUP_RETRY"
    df = df.loc[~near_dup_mask].copy()

    # 6. Referential integrity check against dimensions
    valid_cards = set(cardholders_df["card_id"])
    valid_merchs = set(merchants_df["merchant_id"])
    orphan_mask = (~df["card_id"].isin(valid_cards)) | (~df["merchant_id"].isin(valid_merchs))
    orphan_df = df.loc[orphan_mask].copy()
    orphan_df["anomaly_reason"] = "ORPHAN_FOREIGN_KEY"
    df = df.loc[~orphan_mask].copy()

    # Canonical chronological order per card for downstream window rules
    df = df.sort_values(["card_id", "txn_epoch_sec", "txn_id"], kind="mergesort").reset_index(drop=True)
    df["txn_timestamp"] = df["txn_ts"].dt.strftime("%Y-%m-%d %H:%M:%S")

    quarantine_dups = pd.concat([exact_dup_df, near_dup_df], ignore_index=True)
    anomaly_audit = pd.concat([invalid_ts_df, non_pos_df, orphan_df], ignore_index=True)

    dq_metrics.update(
        {
            "casing_standardized_count": casing_fixed,
            "missing_city_imputed": missing_city_count,
            "missing_auth_imputed": missing_auth_count,
            "invalid_timestamp_quarantined": int(len(invalid_ts_df)),
            "non_positive_amount_quarantined": int(len(non_pos_df)),
            "exact_duplicates_quarantined": int(len(exact_dup_df)),
            "near_duplicates_quarantined": int(len(near_dup_df)),
            "orphan_fk_quarantined": int(len(orphan_df)),
            "cleaned_row_count": int(len(df)),
            "cleaned_fraud_count": int(df["is_fraud_label"].sum()),
            "cleaned_fraud_rate_pct": round(float(df["is_fraud_label"].mean() * 100), 4),
        }
    )

    if persist:
        CLEANED_DIR.mkdir(parents=True, exist_ok=True)
        export_cols = [
            "txn_id", "card_id", "merchant_id", "txn_timestamp", "txn_epoch_sec",
            "txn_date", "txn_hour", "is_midnight_window", "amount_usd", "currency",
            "channel", "txn_city", "txn_lat", "txn_lon", "auth_method",
            "is_foreign_ip", "is_fraud_label", "injected_pattern",
        ]
        df[export_cols].to_csv(CLEANED_DIR / "fact_transactions_cleaned.csv", index=False)
        quarantine_dups.to_csv(CLEANED_DIR / "dq_quarantine_duplicates.csv", index=False)
        anomaly_audit.to_csv(CLEANED_DIR / "dq_anomaly_audit.csv", index=False)
        with open(CLEANED_DIR / "dq_metrics.json", "w", encoding="utf-8") as f:
            json.dump(dq_metrics, f, indent=2)

    return df, dq_metrics


if __name__ == "__main__":
    cleaned_df, metrics = clean_transactions()
    print("Data Quality Summary:", json.dumps(metrics, indent=2))
