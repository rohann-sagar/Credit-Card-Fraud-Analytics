# Problem Statement & KPI Definitions

## 1. Business Context & Problem Statement
Payment card issuers face asymmetric risk: fraudulent transactions represent only **~1.6%** of total volume, yet account for disproportionate financial chargebacks and reputational damage. Conversely, aggressive rule thresholds trigger excessive **False Positives**, causing legitimate cardholders to experience embarrassing point-of-sale declines ("false insult") and overwhelming fraud-operations review queues.

Traditional single-threshold alerts fail on three operational edge cases:
1. **Cross-midnight velocity bursts:** Attackers execute rapid card-testing or cashout sequences between `23:55` and `00:05`, breaking naive date-partitioned or hour-grouped SQL aggregations.
2. **Gateway duplicate retries:** Network timeouts generate near-duplicate POS retries (`2–4 seconds` apart) that mimic velocity fraud unless quarantined upstream.
3. **Class imbalance distortion:** Reporting overall "Accuracy" (`>98%` even for a model predicting zero fraud) hides detection failure; evaluation must use **Precision**, **Recall**, **F1-Score**, **False Positive Rate**, **Lift**, and **Dollar Value Capture**.

**Objective:** Design and verify an end-to-end analytical pipeline across **Python**, **Oracle SQL**, and **Power BI** that cleans raw transaction feeds, implements **5 explainable fraud rules** + statistical outlier scoring, reconciles flagged transactions against labelled fraud with **100% SQL-vs-Python parity**, and delivers an interactive investigation dashboard.

---

## 2. Formal KPI & Metric Definitions

| KPI | Formula / Definition | Target / Interpretation |
|---|---|---|
| **Labelled Fraud Rate (%)** | `Labelled Fraud Txns / Cleaned Txns * 100` | Baseline prevalence (`1.61%`) confirming severe class imbalance |
| **Alert Rate (%)** | `Flagged Txns / Cleaned Txns * 100` | Operational review load (`1.51%`, tightly aligned to fraud prevalence) |
| **Precision (PPV)** | `TP / (TP + FP)` | Share of flagged alerts that are truly fraudulent (`72.25%` composite) |
| **Recall (Sensitivity)** | `TP / (TP + FN)` | Share of all labelled fraud caught (`67.88%` composite) |
| **F1-Score** | `2 * (Precision * Recall) / (Precision + Recall)` | Harmonic balance of alert quality & coverage (`0.7000`) |
| **False Positive Rate (FPR)** | `FP / (FP + TN)` | Share of legitimate spend falsely disrupted (`0.43%`) |
| **Lift Over Random** | `Precision / Baseline Fraud Rate` | Signal strength multiplier (`44.87x`) |
| **Fraud Value Capture (%)** | `Fraud $ Caught (TP) / Total Fraud $ Exposed * 100` | Financial protection rate (`91.67%` of dollar exposure prevented) |
| **Midnight Fraud Rate (%)** | `Fraud Txns (00:00-04:59) / Total Txns (00:00-04:59)` | Quantifies off-hours Card-Not-Present vulnerability |
