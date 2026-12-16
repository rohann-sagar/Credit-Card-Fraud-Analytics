"""Export star-schema tables formatted for Power BI Desktop & DirectQuery/Import."""

from __future__ import annotations

import pandas as pd

from src.config import POWERBI_DIR, PROCESSED_DIR, RAW_DIR, RULE_WEIGHTS


def export_powerbi_star_schema(
    cardholders_df: pd.DataFrame | None = None,
    merchants_df: pd.DataFrame | None = None,
    scored_df: pd.DataFrame | None = None,
    metrics_df: pd.DataFrame | None = None,
) -> None:
    """Create Star-Schema dimension and fact CSVs in data/powerbi_exports/."""
    if cardholders_df is None:
        cardholders_df = pd.read_csv(RAW_DIR / "cardholders_dim.csv")
    if merchants_df is None:
        merchants_df = pd.read_csv(RAW_DIR / "merchants_dim.csv")
    if scored_df is None:
        scored_df = pd.read_csv(PROCESSED_DIR / "fact_transactions_scored.csv")
    if metrics_df is None:
        metrics_df = pd.read_csv(PROCESSED_DIR / "rule_evaluation_metrics.csv")

    POWERBI_DIR.mkdir(parents=True, exist_ok=True)

    # 1. dim_cardholder
    dim_card = cardholders_df.copy()
    dim_card["credit_limit_band"] = pd.cut(
        dim_card["credit_limit_usd"],
        bins=[0, 5000, 15000, 35000, 100000],
        labels=["Up to $5K", "$5K-$15K", "$15K-$35K", "$35K+"],
    ).astype(str)
    dim_card.to_csv(POWERBI_DIR / "dim_cardholder.csv", index=False)

    # 2. dim_merchant
    merchants_df.to_csv(POWERBI_DIR / "dim_merchant.csv", index=False)

    # 3. dim_date
    dates = pd.date_range(scored_df["txn_date"].min(), scored_df["txn_date"].max(), freq="D")
    dim_date = pd.DataFrame({"date_key": dates.strftime("%Y-%m-%d")})
    dim_date["full_date"] = dates.strftime("%Y-%m-%d")
    dim_date["year"] = dates.year
    dim_date["month_num"] = dates.month
    dim_date["month_name"] = dates.strftime("%b %Y")
    dim_date["day_of_week_num"] = dates.dayofweek + 1
    dim_date["day_name"] = dates.strftime("%A")
    dim_date["is_weekend"] = dates.dayofweek.isin([5, 6]).astype(int)
    dim_date.to_csv(POWERBI_DIR / "dim_date.csv", index=False)

    # 4. dim_fraud_rule
    rule_meta = [
        ("NONE", "No Rule Triggered", 0, "Legitimate Baseline"),
        ("R1_VELOCITY_BURST", "Rolling 10-Min Velocity (>=3 Txns)", RULE_WEIGHTS["R1_VELOCITY_BURST"], "Velocity"),
        ("R2_HIGH_AMOUNT_ZSCORE", "Personal Z-Score >=3.2 & >=1.35x MCC P95", RULE_WEIGHTS["R2_HIGH_AMOUNT_ZSCORE"], "Amount Outlier"),
        ("R3_MIDNIGHT_HIGH_RISK_ECOM", "Midnight (00-04h) High-Risk CNP", RULE_WEIGHTS["R3_MIDNIGHT_HIGH_RISK_ECOM"], "Temporal / Channel"),
        ("R4_IMPOSSIBLE_TRAVEL", "Physical POS/ATM >=500km in <=45m", RULE_WEIGHTS["R4_IMPOSSIBLE_TRAVEL"], "Geo-Velocity"),
        ("R5_MICRO_PROBE_CASHOUT", "Probe <=$5 Followed by >=$380 in <=15m", RULE_WEIGHTS["R5_MICRO_PROBE_CASHOUT"], "Sequence Pattern"),
    ]
    dim_rule = pd.DataFrame(rule_meta, columns=["rule_code", "rule_description", "risk_weight", "rule_family"])
    dim_rule.to_csv(POWERBI_DIR / "dim_fraud_rule.csv", index=False)

    # 5. fact_card_transactions (lean star-schema fact table)
    fact_cols = [
        "txn_id", "card_id", "merchant_id", "txn_date", "txn_timestamp",
        "txn_hour", "is_midnight_window", "amount_usd", "channel",
        "txn_city", "auth_method", "is_foreign_ip", "txns_in_10min",
        "amount_zscore", "robust_mad_zscore", "travel_km_from_prev",
        "sec_since_prev_txn", "rule_r1_velocity", "rule_r2_amount_outlier",
        "rule_r3_midnight_cnp", "rule_r4_impossible_travel", "rule_r5_micro_probe_cashout",
        "rules_triggered_count", "composite_risk_score", "risk_band",
        "primary_rule_triggered", "triggered_rules_list", "is_flagged_fraud",
        "is_fraud_label", "alert_outcome",
    ]
    fact_df = scored_df[fact_cols].copy()
    fact_df["date_key"] = fact_df["txn_date"]
    fact_df.to_csv(POWERBI_DIR / "fact_card_transactions.csv", index=False)

    # 6. agg_rule_performance
    metrics_df.to_csv(POWERBI_DIR / "agg_rule_performance.csv", index=False)


if __name__ == "__main__":
    export_powerbi_star_schema()
    print("Exported Power BI star-schema CSVs to", POWERBI_DIR)
