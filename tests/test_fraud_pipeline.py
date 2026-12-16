"""Automated pytest suite covering all rubric key test cases and acceptance criteria."""

from __future__ import annotations

import pandas as pd

from src.data_cleaning import clean_transactions
from src.evaluation import evaluate_fraud_engine
from src.fraud_rules import apply_fraud_rules
from src.sql_verifier import verify_sql_python_parity
from src.config import CLEANED_DIR, PROCESSED_DIR, RAW_DIR


def _sample_dims():
    cards = pd.DataFrame([
        {
            "card_id": "CARD_TEST_1",
            "customer_id": "CUST_1",
            "card_network": "VISA",
            "card_tier": "Gold",
            "home_city": "New York",
            "home_lat": 40.7128,
            "home_lon": -74.0060,
            "credit_limit_usd": 10000,
            "avg_monthly_spend_usd": 1800.0,
            "account_age_months": 24,
            "is_enrolled_3ds": 1,
        }
    ])
    merchs = pd.DataFrame([
        {
            "merchant_id": "MER_T1",
            "merchant_name": "Test Electronics",
            "mcc_code": "5732",
            "mcc_category": "Electronics & Gadgets",
            "merchant_city": "New York",
            "merchant_lat": 40.7128,
            "merchant_lon": -74.0060,
            "merchant_country": "US",
            "risk_tier": "High",
        }
    ])
    return cards, merchs


def test_imbalanced_classes_and_acceptance_criteria():
    """Verify realistic class imbalance and >=3 fraud rules with precision/recall reported."""
    scored_df = pd.read_csv(PROCESSED_DIR / "fact_transactions_scored.csv")
    metrics_df, summary = evaluate_fraud_engine(scored_df, persist=False)

    fraud_rate = summary["labelled_fraud_rate_pct"]
    assert 0.5 <= fraud_rate <= 3.0, f"Expected imbalanced fraud rate 0.5%-3.0%, got {fraud_rate}%"

    # At least 3 individual rules + composite engine evaluated
    rule_rows = metrics_df[~metrics_df["rule_name"].str.startswith("COMPOSITE")]
    assert len(rule_rows) >= 5
    assert (rule_rows["flagged_txns"] > 0).all()
    assert 0.5 <= summary["composite_precision"] <= 1.0
    assert 0.5 <= summary["composite_recall"] <= 1.0


def test_duplicate_and_near_duplicate_quarantine_prevents_false_velocity():
    """Exact duplicates and <=5s POS retries must be quarantined and NOT trigger velocity."""
    cards, merchs = _sample_dims()
    raw = pd.DataFrame([
        # 1 original txn + 1 exact duplicate + 1 near-duplicate 3s retry = 3 raw rows -> 1 cleaned row
        {
            "txn_id": "TXN_D1", "card_id": "CARD_TEST_1", "merchant_id": "MER_T1",
            "txn_timestamp": "2026-08-10 14:00:00", "amount_usd": 45.00, "currency": "USD",
            "channel": " pos ", "txn_city": "New York", "txn_lat": 40.7128, "txn_lon": -74.0060,
            "auth_method": "CHIP_PIN", "is_foreign_ip": 0, "is_fraud_label": 0, "injected_pattern": "LEGIT",
        },
        {
            "txn_id": "TXN_D1", "card_id": "CARD_TEST_1", "merchant_id": "MER_T1",
            "txn_timestamp": "2026-08-10 14:00:00", "amount_usd": 45.00, "currency": "USD",
            "channel": "POS", "txn_city": "New York", "txn_lat": 40.7128, "txn_lon": -74.0060,
            "auth_method": "CHIP_PIN", "is_foreign_ip": 0, "is_fraud_label": 0, "injected_pattern": "LEGIT",
        },
        {
            "txn_id": "TXN_D2", "card_id": "CARD_TEST_1", "merchant_id": "MER_T1",
            "txn_timestamp": "2026-08-10 14:00:03", "amount_usd": 45.00, "currency": "USD",
            "channel": "POS", "txn_city": "New York", "txn_lat": 40.7128, "txn_lon": -74.0060,
            "auth_method": "CHIP_PIN", "is_foreign_ip": 0, "is_fraud_label": 0, "injected_pattern": "LEGIT",
        },
    ])

    cleaned, dq = clean_transactions(raw, cards, merchs, persist=False)
    assert dq["exact_duplicates_quarantined"] == 1
    assert dq["near_duplicates_quarantined"] == 1
    assert len(cleaned) == 1

    scored, _ = apply_fraud_rules(cleaned, merchs, cards, persist=False)
    assert scored.loc[0, "txns_in_10min"] == 1
    assert scored.loc[0, "rule_r1_velocity"] == 0


def test_midnight_boundary_velocity_and_micro_probe_rollover():
    """Transactions crossing 23:57 -> 00:03 must trigger velocity & micro-probe rules cleanly."""
    cards, merchs = _sample_dims()
    raw = pd.DataFrame([
        {
            "txn_id": "TXN_M1", "card_id": "CARD_TEST_1", "merchant_id": "MER_T1",
            "txn_timestamp": "2026-08-15 23:57:00", "amount_usd": 2.00, "currency": "USD",
            "channel": "ECOM", "txn_city": "New York", "txn_lat": 40.7128, "txn_lon": -74.0060,
            "auth_method": "NO_3DS", "is_foreign_ip": 1, "is_fraud_label": 1, "injected_pattern": "FRAUD_MICRO_PROBE",
        },
        {
            "txn_id": "TXN_M2", "card_id": "CARD_TEST_1", "merchant_id": "MER_T1",
            "txn_timestamp": "15/08/2026 23:59:10", "amount_usd": 420.00, "currency": "USD",
            "channel": "ECOM", "txn_city": "New York", "txn_lat": 40.7128, "txn_lon": -74.0060,
            "auth_method": "NO_3DS", "is_foreign_ip": 1, "is_fraud_label": 1, "injected_pattern": "FRAUD_MICRO_CASHOUT",
        },
        {
            "txn_id": "TXN_M3", "card_id": "CARD_TEST_1", "merchant_id": "MER_T1",
            "txn_timestamp": "2026-08-16 00:01:40", "amount_usd": 390.00, "currency": "USD",
            "channel": "ECOM", "txn_city": "New York", "txn_lat": 40.7128, "txn_lon": -74.0060,
            "auth_method": "NO_3DS", "is_foreign_ip": 1, "is_fraud_label": 1, "injected_pattern": "FRAUD_VELOCITY_MIDNIGHT",
        },
    ])

    cleaned, _ = clean_transactions(raw, cards, merchs, persist=False)
    assert len(cleaned) == 3

    scored, _ = apply_fraud_rules(cleaned, merchs, cards, persist=False)
    scored = scored.sort_values("txn_id").reset_index(drop=True)

    # TXN_M2 (23:59:10) preceded by $2.00 probe at 23:57:00 -> R5 fires
    assert scored.loc[1, "rule_r5_micro_probe_cashout"] == 1
    # TXN_M3 (00:01:40) is 3rd txn in rolling 10-min window crossing midnight -> R1 & R3 fire
    assert scored.loc[2, "txns_in_10min"] == 3
    assert scored.loc[2, "rule_r1_velocity"] == 1
    assert scored.loc[2, "rule_r3_midnight_cnp"] == 1
    assert scored.loc[2, "is_flagged_fraud"] == 1


def test_sql_window_function_parity_on_full_dataset():
    """Verify 100% row-level parity between Python scoring and SQL window queries."""
    cleaned_df = pd.read_csv(CLEANED_DIR / "fact_transactions_cleaned.csv")
    merchants_df = pd.read_csv(RAW_DIR / "merchants_dim.csv")
    scored_df = pd.read_csv(PROCESSED_DIR / "fact_transactions_scored.csv")

    parity = verify_sql_python_parity(cleaned_df, merchants_df, scored_df)
    assert parity["all_checks_passed"] is True
    assert parity["total_rows_verified"] == len(cleaned_df)
