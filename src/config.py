"""Centralized configuration, file paths, and fraud rule thresholds."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
CLEANED_DIR = DATA_DIR / "cleaned"
PROCESSED_DIR = DATA_DIR / "processed"
POWERBI_DIR = DATA_DIR / "powerbi_exports"

REPORTS_DIR = BASE_DIR / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"
DASHBOARD_DIR = BASE_DIR / "dashboard"

RANDOM_SEED = 20260717
N_CARDHOLDERS = 1800
N_MERCHANTS = 320
N_BASELINE_TXNS = 48500

# Date horizon: 90-day window
START_DATE = "2026-07-01"
END_DATE = "2026-09-29"

# Duplicate & Data Quality thresholds
NEAR_DUPLICATE_WINDOW_SEC = 5

# Fraud Rule Thresholds (Domain-calibrated)
VELOCITY_WINDOW_SEC = 600          # 10-minute rolling window
VELOCITY_MIN_TXNS = 3              # >= 3 txns in 10 minutes

ZSCORE_OUTLIER_THRESHOLD = 3.2     # Personal card Z-score threshold
AMOUNT_OUTLIER_MIN_USD = 650.0     # Minimum dollar floor for Z-score spike
MCC_P95_MULTIPLIER = 1.35          # Must also exceed 1.35x MCC 95th percentile

MIDNIGHT_START_HOUR = 0
MIDNIGHT_END_HOUR = 4              # 00:00:00 through 04:59:59
MIDNIGHT_MIN_AMOUNT_USD = 350.0
HIGH_RISK_MCCS = {
    "Electronics & Gadgets",
    "Digital Goods & Gaming",
    "Luxury Retail",
    "Wire & Quasi-Cash",
}

IMPOSSIBLE_TRAVEL_WINDOW_SEC = 2700  # 45 minutes between distinct cities
IMPOSSIBLE_TRAVEL_MIN_KM = 500.0     # Minimum distance (km) to trigger travel alert
PHYSICAL_CHANNELS = {"POS", "ATM"}

MICRO_PROBE_MAX_USD = 5.00
MICRO_PROBE_CASHOUT_MIN_USD = 380.0
MICRO_PROBE_WINDOW_SEC = 900         # 15 minutes from probe to cashout

# Composite Risk Scoring Weights (Total max = 100)
RULE_WEIGHTS = {
    "R1_VELOCITY_BURST": 30,
    "R2_HIGH_AMOUNT_ZSCORE": 25,
    "R3_MIDNIGHT_HIGH_RISK_ECOM": 20,
    "R4_IMPOSSIBLE_TRAVEL": 35,
    "R5_MICRO_PROBE_CASHOUT": 30,
}

COMPOSITE_ALERT_THRESHOLD = 20       # Alert when risk_score >= 20 (any calibrated rule fires)
HIGH_RISK_THRESHOLD = 45             # Escalate for immediate auto-hold (multi-rule)
