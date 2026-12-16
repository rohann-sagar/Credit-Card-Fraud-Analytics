"""Build a clean, portfolio-ready Jupyter Notebook for Project 7."""

from __future__ import annotations

from pathlib import Path
import nbformat as nbf


def build_notebook() -> None:
    nb = nbf.v4.new_notebook()
    cells = []

    cells.append(nbf.v4.new_markdown_cell(
        "# Credit Card Transaction and Fraud Pattern Analysis\n\n"
        "**Domain:** Banking & Finance | **Stack:** Python (`pandas`, `numpy`, `matplotlib`), Oracle SQL, Power BI\n\n"
        "This notebook walks through:\n"
        "1. Ingestion & Data Quality Quarantine (exact duplicates, 5-second POS retries, negative amounts, mixed timestamps)\n"
        "2. Exploratory Data Analysis under severe class imbalance (1.61% fraud prevalence)\n"
        "3. Five causal fraud detection rules + statistical Z-score / MAD outlier scoring\n"
        "4. Midnight-boundary window verification (`23:55 -> 00:05`) & SQL parity validation\n"
        "5. Precision, Recall, F1, Lift, and Financial Value Capture reconciliation"
    ))

    cells.append(nbf.v4.new_code_cell(
        "import json\n"
        "import sys\n"
        "from pathlib import Path\n\n"
        "import numpy as np\n"
        "import pandas as pd\n"
        "import matplotlib.pyplot as plt\n\n"
        "ROOT = Path.cwd().parent if Path.cwd().name == 'notebooks' else Path.cwd()\n"
        "if str(ROOT) not in sys.path:\n"
        "    sys.path.insert(0, str(ROOT))\n\n"
        "from src.data_cleaning import clean_transactions\n"
        "from src.fraud_rules import apply_fraud_rules\n"
        "from src.evaluation import evaluate_fraud_engine\n"
        "from src.sql_verifier import verify_sql_python_parity\n\n"
        "print('Project Root:', ROOT)"
    ))

    cells.append(nbf.v4.new_markdown_cell("## 1. Load Raw Feed & Audit Data Quality"))
    cells.append(nbf.v4.new_code_cell(
        "raw_df = pd.read_csv(ROOT / 'data/raw/card_transactions_raw.csv')\n"
        "cards_df = pd.read_csv(ROOT / 'data/raw/cardholders_dim.csv')\n"
        "merch_df = pd.read_csv(ROOT / 'data/raw/merchants_dim.csv')\n\n"
        "cleaned_df, dq_metrics = clean_transactions(raw_df, cards_df, merch_df, persist=False)\n"
        "print(json.dumps(dq_metrics, indent=2))"
    ))

    cells.append(nbf.v4.new_markdown_cell("## 2. Run 5-Rule Fraud Engine & Verify Midnight-Crossing Sequences"))
    cells.append(nbf.v4.new_code_cell(
        "scored_df, daily_df = apply_fraud_rules(cleaned_df, merch_df, cards_df, persist=False)\n"
        "midnight_alerts = scored_df[(scored_df['is_midnight_window'] == 1) & (scored_df['is_flagged_fraud'] == 1)]\n"
        "print(f'Midnight (00-04h) flagged alerts: {len(midnight_alerts)} | '\n"
        "      f'True Positives: {(midnight_alerts[\"is_fraud_label\"] == 1).sum()}')\n"
        "midnight_alerts[['txn_id', 'card_id', 'txn_timestamp', 'amount_usd', 'txns_in_10min', 'triggered_rules_list', 'alert_outcome']].head(10)"
    ))

    cells.append(nbf.v4.new_markdown_cell("## 3. Precision, Recall, F1 & Financial Value Capture"))
    cells.append(nbf.v4.new_code_cell(
        "metrics_df, summary = evaluate_fraud_engine(scored_df, persist=False)\n"
        "display_cols = ['rule_name', 'flagged_txns', 'tp', 'fp', 'fn', 'precision', 'recall', 'f1_score', 'value_capture_pct']\n"
        "print(metrics_df[display_cols].to_string(index=False))\n"
        "print('\\nOverall Summary:', json.dumps(summary, indent=2))"
    ))

    cells.append(nbf.v4.new_markdown_cell("## 4. Verify 100% SQL Window-Function Parity"))
    cells.append(nbf.v4.new_code_cell(
        "parity = verify_sql_python_parity(cleaned_df, merch_df, scored_df)\n"
        "print(json.dumps(parity, indent=2))\n"
        "assert parity['all_checks_passed'], 'SQL parity verification failed!'"
    ))

    nb["cells"] = cells
    out_path = Path(__file__).resolve().parent.parent / "notebooks" / "01_fraud_pattern_analysis.ipynb"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        nbf.write(nb, f)
    print("Generated notebook:", out_path)


if __name__ == "__main__":
    build_notebook()
