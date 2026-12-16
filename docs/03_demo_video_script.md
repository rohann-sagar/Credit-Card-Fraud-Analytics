# 3-Minute Project Demo Video Script

**Target Duration:** 2:45 – 3:15  
**Audience:** Senior Data Analyst Hiring Manager / Technical Review Panel

---

## [0:00 – 0:35] Problem Statement & Original Architecture
- **Screen:** `README.md` + `docs/02_data_model_star_schema.md`
- **Talking Points:**
  - "This project implements an end-to-end credit card fraud analytics pipeline in Python, Oracle SQL, and Power BI."
  - "Instead of relying on anonymized PCA columns where you can't run real SQL card-velocity queries, I modeled a 90-day banking star schema across 1,800 cardholders, 320 merchants, and 49,604 raw transactions with a realistic 1.61% fraud prevalence."

## [0:35 – 1:15] Data Cleaning & Edge-Case Handling
- **Screen:** `reports/data_quality_report.md` + terminal running `pytest -v`
- **Talking Points:**
  - "Before scoring fraud, the pipeline quarantines 290 defective rows: 140 exact duplicate IDs, 95 near-duplicate POS gateway retries within 5 seconds—which would otherwise trigger false velocity alerts—and 55 non-positive amounts."
  - "It also normalizes mixed ISO and European date strings into integer epoch seconds so rolling 10-minute windows work seamlessly across midnight boundaries like 23:57 to 00:02."

## [1:15 – 2:00] 5 Fraud Rules & Oracle SQL Window Parity
- **Screen:** `sql/oracle/03_velocity_and_fraud_queries.sql` + `src/run_pipeline.py` output
- **Talking Points:**
  - "I engineered five causal rules: 10-minute rolling velocity (`RANGE BETWEEN INTERVAL '10' MINUTE PRECEDING`), personal Z-score + MCC 95th percentile spikes, midnight high-risk CNP without 3DS, impossible physical POS/ATM travel via Haversine distance, and micro-probe-to-cashout sequences."
  - "Running automated parity tests proves 100% row-for-row agreement across all 49,314 cleaned transactions between Python and SQL window functions."

## [2:00 – 2:55] Precision/Recall Evaluation & Flagged Dashboard
- **Screen:** `dashboard/index.html` (or Power BI `.pbix`) + `reports/figures/`
- **Talking Points:**
  - "On imbalanced fraud data, accuracy is misleading—so we evaluate Precision (`72.25%`), Recall (`67.88%`), F1 (`0.700`), and Financial Value Capture (`91.67%` of fraud dollars prevented)."
  - *(Demo interactive slicers in `dashboard/index.html`: filter by `Midnight Only (00-04h)`, click `R5_MICRO_PROBE_CASHOUT`, inspect `True Positive` vs `False Positive` rows in the investigation queue.)*
  - "Thank you—full code, Oracle DDL/views, Power BI DAX measures, and test results are available in the repository."
