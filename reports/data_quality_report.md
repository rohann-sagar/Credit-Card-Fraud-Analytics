# Data Quality & Reconciliation Report

**Pipeline Run Source:** `data/raw/card_transactions_raw.csv` -> `data/cleaned/fact_transactions_cleaned.csv`  
**Audit Artifacts:** `data/cleaned/dq_quarantine_duplicates.csv`, `data/cleaned/dq_anomaly_audit.csv`

---

## 1. End-to-End Volume Reconciliation

| Pipeline Stage | Record Count | Labelled Fraud Count | Fraud Rate (%) | Disposition |
|---|---:|---:|---:|---|
| **Raw Ingestion Feed** | 49,604 | 794 | 1.6007% | Source landing (`stg_card_transactions`) |
| **Quarantined: Non-Positive Amounts (`<= $0`)** | -55 | 0 | 0.00% | Moved to `dq_anomaly_audit.csv` |
| **Quarantined: Exact Duplicate `txn_id`** | -140 | 0* | — | Deduplicated (`EXACT_TXN_ID`) |
| **Quarantined: Near-Duplicate POS Retries (`<= 5s`)** | -95 | 0 | 0.00% | Deduplicated (`NEAR_DUP_RETRY`) |
| **Quarantined: Invalid Timestamp / Orphan FK** | 0 | 0 | — | Referential integrity 100% verified |
| **Cleaned Analytical Fact Table** | **49,314** | **794** | **1.6101%** | Loaded to `fact_transactions_cleaned.csv` |

*\*Exact duplicate replay rows carried zero unique incremental fraud events; all 794 unique labelled fraud events were preserved.*

---

## 2. Standardization & Imputation Audit

| Quality Dimension | Defect Observed | Remediation Applied | Rows Affected |
|---|---|---|---:|
| **Channel Casing & Whitespace** | Mixed lowercase & padded strings (`" ecom "`, `" pos "`) | Trimmed and uppercased to canonical `POS`, `ECOM`, `IN_APP`, `ATM` | 150 |
| **Timestamp Format Drift** | Mixed ISO (`YYYY-MM-DD HH:MM:SS`) & `DD/MM/YYYY HH:MM:SS` | Dual-format parser + integer `txn_epoch_sec` for midnight-safe intervals | 180 |
| **Missing City Values** | `NULL` / empty `txn_city` | Imputed as `"UNKNOWN"` and excluded from geo-velocity (`R4`) false alarms | 95 |
| **Missing Auth Method** | `NULL` / empty `auth_method` | Imputed as `"UNKNOWN"` so `NO_3DS` rules do not conflate nulls with bypasses | 70 |

---

## 3. Why Near-Duplicate Quarantine Matters for Fraud Analytics
Without separating `NEAR_DUP_RETRY` events (`same card_id, merchant_id, amount_usd` within `<= 5 seconds`), legitimate cardholders experiencing a flaky POS terminal retry would be falsely flagged by the 10-minute velocity check (`R1_VELOCITY_BURST`). Quarantining those 95 retries upstream preserved `100.00%` precision on Rule `R1`.
