"""End-to-end orchestrator for Credit Card Transaction and Fraud Pattern Analysis."""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Ensure project root is on sys.path when invoked directly
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.chart_generator import generate_charts
from src.dashboard_builder import build_interactive_dashboard
from src.data_cleaning import clean_transactions
from src.data_generator import generate_raw_dataset
from src.evaluation import evaluate_fraud_engine
from src.fraud_rules import apply_fraud_rules
from src.powerbi_exporter import export_powerbi_star_schema
from src.sql_verifier import verify_sql_python_parity


def main() -> None:
    print("=== [1/6] Generating Realistic Synthetic Banking Dataset ===")
    cardholders_df, merchants_df, raw_df = generate_raw_dataset()
    print(f"Raw transactions: {len(raw_df):,} | Cardholders: {len(cardholders_df):,} | Merchants: {len(merchants_df):,}")

    print("\n=== [2/6] Running Cleaning & Duplicate Quarantine Pipeline ===")
    cleaned_df, dq_metrics = clean_transactions(raw_df, cardholders_df, merchants_df, persist=True)
    print(json.dumps(dq_metrics, indent=2))

    print("\n=== [3/6] Applying 5 Fraud Rules & Statistical Outlier Scoring ===")
    scored_df, _ = apply_fraud_rules(cleaned_df, merchants_df, cardholders_df, persist=True)

    print("\n=== [4/6] Evaluating Precision, Recall, F1 & Financial Capture ===")
    metrics_df, summary = evaluate_fraud_engine(scored_df, persist=True)
    print(metrics_df[["rule_name", "flagged_txns", "tp", "fp", "fn", "precision", "recall", "f1_score", "value_capture_pct"]].to_string(index=False))

    print("\n=== [5/6] Verifying SQL Window-Function Parity vs Python ===")
    parity = verify_sql_python_parity(cleaned_df, merchants_df, scored_df)
    print(json.dumps(parity, indent=2))
    if not parity["all_checks_passed"]:
        raise RuntimeError("SQL vs Python parity check failed!")

    print("\n=== [6/6] Exporting Power BI Star-Schema CSVs & Analytical Charts ===")
    export_powerbi_star_schema(cardholders_df, merchants_df, scored_df, metrics_df)
    generate_charts(scored_df, metrics_df)
    build_interactive_dashboard()
    print("Pipeline completed successfully.")


if __name__ == "__main__":
    main()
