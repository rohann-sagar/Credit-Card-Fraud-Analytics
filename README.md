# Credit Card Transaction & Fraud Pattern Analysis (`CardSentinel`)

An end-to-end **Banking & Finance Data Analytics** solution combining **Python**, **Oracle SQL**, and **Power BI** to detect credit card fraud under realistic class imbalance (**1.61%** fraud prevalence), quarantine duplicate gateway retries, enforce midnight-safe rolling velocity windows, and reconcile rule precision/recall against labelled fraud.

---

## Architecture & Data Pipeline

```mermaid
flowchart LR
    A[Raw Banking Feed\n49,604 Txns] --> B[Python Cleaning &\nDQ Quarantine]
    B -->|290 Defective Rows| C[DQ Audit & Duplicate\nQuarantine Tables]
    B -->|49,314 Valid Txns| D[5-Rule Fraud Engine &\nStatistical Outliers]
    D --> E[SQLite / Oracle SQL\nWindow Parity Check]
    E -->|100% Verified| F[Star-Schema Exports\n& Oracle Views]
    F --> G[Power BI Kit &\nInteractive Dashboard]
```

---

## Verified Evaluation Results (49,314 Cleaned Transactions)

| Rule / Engine | Flagged | True Pos | False Pos | Precision | Recall | F1-Score | Value Capture ($) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `R1_VELOCITY_BURST` (10m `>=3` txns) | 92 | 92 | 0 | **100.00%** | 11.59% | 0.2077 | 3.57% |
| `R2_HIGH_AMOUNT_ZSCORE` (`Z>=3.2` & `>=1.35x` P95) | 321 | 154 | 167 | 47.98% | 19.40% | 0.2762 | **58.82%** |
| `R3_MIDNIGHT_HIGH_RISK_ECOM` (`00–04h`, no 3DS) | 245 | 225 | 20 | **91.84%** | **28.34%** | 0.4331 | 27.73% |
| `R4_IMPOSSIBLE_TRAVEL` (`>=500km` in `<=45m` POS/ATM) | 98 | 76 | 22 | 77.55% | 9.57% | 0.1704 | 6.23% |
| `R5_MICRO_PROBE_CASHOUT` (`<=$5` -> `>=$380` in `<=15m`) | 70 | 70 | 0 | **100.00%** | 8.82% | 0.1620 | 9.15% |
| **Composite Engine (`Score >= 20`)** | **746** | **539** | **207** | **72.25%** | **67.88%** | **0.7000** | **91.67%** |

- **SQL vs Python Parity:** `49,314 / 49,314` rows (**100% exact agreement** across all 5 rules and 10-minute rolling velocity counts).
- **Lift Over Random:** `44.87x` (`0.43%` False Positive Rate).

---

## Key Analytical Differentiators
1. **Midnight-Safe Rolling Windows:** Uses true integer Unix epoch seconds in Python and `RANGE BETWEEN INTERVAL '10' MINUTE PRECEDING` in Oracle SQL so attacks crossing `23:55 -> 00:05` are captured accurately.
2. **Causal Inference Integrity:** Rules `R4` and `R5` strictly rely on `LAG()` (historical context only), avoiding future look-ahead leakage.
3. **Gateway Retry Quarantine:** Separates near-duplicate POS retries (`<= 5s`, identical card/merchant/amount) into `dq_quarantine_duplicates.csv` before velocity checks so terminal glitches do not inflate false positives.
4. **Imbalance-First Evaluation:** Reports Precision, Recall, F1, FPR, Lift, and Dollar Value Capture rather than misleading raw accuracy.

---

## Repository Structure

```text
credit-card-fraud-analytics/
├── dashboard/
│   └── index.html                        # Offline interactive Flagged Transaction Dashboard
├── data/
│   ├── raw/                              # Raw synthetic feed + cardholder & merchant dims
│   ├── cleaned/                          # Cleaned fact table, DQ quarantine & metrics JSON
│   ├── processed/                        # Scored transactions, rule metrics & daily summary
│   └── powerbi_exports/                  # Star-schema CSVs ready for Power BI Desktop
├── docs/
│   ├── 01_problem_statement_and_kpis.md
│   ├── 02_data_model_star_schema.md
│   └── 03_demo_video_script.md
├── notebooks/
│   └── 01_fraud_pattern_analysis.ipynb   # Narrative EDA & rule verification notebook
├── powerbi/
│   ├── README_POWERBI_BUILD.md           # Step-by-step .pbix build guide
│   ├── dax_measures.dax                  # Complete DAX KPI & confusion matrix library
│   ├── power_query_transform.m           # Typed Power Query ingestion script
│   └── card_sentinel_theme.json          # Custom Power BI executive theme
├── reports/
│   ├── data_quality_report.md
│   ├── executive_insights_summary.md
│   └── figures/                          # 4 high-resolution matplotlib charts
├── sql/oracle/
│   ├── 01_ddl_star_schema.sql            # Oracle 19c+ Star Schema DDL & indexes
│   ├── 02_transactions_loader.ctl        # SQL*Loader control file
│   ├── 02_load_and_staging.sql           # Staging deduplication, DQ audit & MERGE
│   ├── 03_velocity_and_fraud_queries.sql # Analytical window functions & P/R evaluation
│   └── 04_reporting_views.sql            # Production views for Power BI
├── src/
│   ├── config.py
│   ├── data_generator.py
│   ├── data_cleaning.py
│   ├── fraud_rules.py
│   ├── evaluation.py
│   ├── sql_verifier.py
│   ├── powerbi_exporter.py
│   ├── chart_generator.py
│   ├── dashboard_builder.py
│   └── run_pipeline.py
└── tests/
    └── test_fraud_pipeline.py            # Automated pytest suite (edge cases + parity)
```

---

## Quickstart

```powershell
# 1. Activate environment and run full pipeline
.\.venv\Scripts\python.exe src\run_pipeline.py

# 2. Run automated test suite (imbalance, duplicates, midnight rollover, SQL parity)
.\.venv\Scripts\pytest.exe -v

# 3. Open interactive dashboard in default browser
start dashboard\index.html
```
