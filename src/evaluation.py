"""Precision, recall, F1, false-positive rate, and financial capture evaluation."""

from __future__ import annotations

import json
from typing import Dict, List
import pandas as pd

from src.config import PROCESSED_DIR


RULE_COLUMNS: List[tuple[str, str]] = [
    ("R1_VELOCITY_BURST", "rule_r1_velocity"),
    ("R2_HIGH_AMOUNT_ZSCORE", "rule_r2_amount_outlier"),
    ("R3_MIDNIGHT_HIGH_RISK_ECOM", "rule_r3_midnight_cnp"),
    ("R4_IMPOSSIBLE_TRAVEL", "rule_r4_impossible_travel"),
    ("R5_MICRO_PROBE_CASHOUT", "rule_r5_micro_probe_cashout"),
    ("COMPOSITE_ENGINE (Score>=20)", "is_flagged_fraud"),
]


def compute_binary_metrics(y_true: pd.Series, y_pred: pd.Series, amounts: pd.Series, name: str) -> Dict:
    """Compute confusion matrix and imbalance-aware fraud metrics."""
    tp = int(((y_true == 1) & (y_pred == 1)).sum())
    fp = int(((y_true == 0) & (y_pred == 1)).sum())
    fn = int(((y_true == 1) & (y_pred == 0)).sum())
    tn = int(((y_true == 0) & (y_pred == 0)).sum())

    total = len(y_true)
    base_rate = float(y_true.mean()) if total > 0 else 0.0
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    alert_rate = (tp + fp) / total if total > 0 else 0.0
    lift = precision / base_rate if base_rate > 0 else 0.0

    total_fraud_usd = float(amounts[y_true == 1].sum())
    caught_fraud_usd = float(amounts[(y_true == 1) & (y_pred == 1)].sum())
    false_alarm_usd = float(amounts[(y_true == 0) & (y_pred == 1)].sum())
    value_capture_pct = (caught_fraud_usd / total_fraud_usd * 100.0) if total_fraud_usd > 0 else 0.0

    return {
        "rule_name": name,
        "total_txns": total,
        "labelled_fraud": tp + fn,
        "flagged_txns": tp + fp,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1_score": round(f1, 4),
        "false_positive_rate": round(fpr, 6),
        "alert_rate_pct": round(alert_rate * 100, 3),
        "lift_over_random": round(lift, 2),
        "fraud_usd_caught": round(caught_fraud_usd, 2),
        "fraud_usd_total": round(total_fraud_usd, 2),
        "value_capture_pct": round(value_capture_pct, 2),
        "false_alarm_volume_usd": round(false_alarm_usd, 2),
    }


def evaluate_fraud_engine(scored_df: pd.DataFrame | None = None, persist: bool = True) -> tuple[pd.DataFrame, Dict]:
    """Evaluate all 5 rules, composite engine, and threshold sensitivity."""
    if scored_df is None:
        scored_df = pd.read_csv(PROCESSED_DIR / "fact_transactions_scored.csv")

    y_true = scored_df["is_fraud_label"]
    amounts = scored_df["amount_usd"]

    rows = [compute_binary_metrics(y_true, scored_df[col], amounts, name) for name, col in RULE_COLUMNS]
    metrics_df = pd.DataFrame(rows)

    # Threshold sensitivity for executive tuning
    threshold_rows = []
    for thr in [20, 25, 30, 50, 55]:
        pred_thr = (scored_df["composite_risk_score"] >= thr).astype(int)
        threshold_rows.append(
            compute_binary_metrics(y_true, pred_thr, amounts, f"SCORE_THRESHOLD>={thr}")
        )
    threshold_df = pd.DataFrame(threshold_rows)

    composite_row = metrics_df[metrics_df["rule_name"].str.startswith("COMPOSITE_ENGINE")].iloc[0].to_dict()
    summary = {
        "dataset_total_txns": int(len(scored_df)),
        "labelled_fraud_txns": int(y_true.sum()),
        "labelled_fraud_rate_pct": round(float(y_true.mean() * 100), 4),
        "composite_flagged_txns": int(composite_row["flagged_txns"]),
        "composite_precision": composite_row["precision"],
        "composite_recall": composite_row["recall"],
        "composite_f1": composite_row["f1_score"],
        "composite_fpr": composite_row["false_positive_rate"],
        "composite_value_capture_pct": composite_row["value_capture_pct"],
        "midnight_labelled_fraud": int(scored_df.loc[scored_df["is_midnight_window"] == 1, "is_fraud_label"].sum()),
        "midnight_flagged_fraud": int(scored_df.loc[scored_df["is_midnight_window"] == 1, "is_flagged_fraud"].sum()),
    }

    if persist:
        PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
        metrics_df.to_csv(PROCESSED_DIR / "rule_evaluation_metrics.csv", index=False)
        threshold_df.to_csv(PROCESSED_DIR / "threshold_sensitivity.csv", index=False)
        with open(PROCESSED_DIR / "evaluation_summary.json", "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2)

    return metrics_df, summary


if __name__ == "__main__":
    mdf, summ = evaluate_fraud_engine()
    print(mdf[["rule_name", "flagged_txns", "tp", "fp", "fn", "precision", "recall", "f1_score"]].to_string(index=False))
    print("\nSummary:", json.dumps(summ, indent=2))
