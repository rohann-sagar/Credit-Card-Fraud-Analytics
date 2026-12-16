# Power BI Desktop Build Guide (`Credit_Card_Fraud_Analytics.pbix`)

Because `.pbix` is a proprietary Power BI Desktop binary format, all cleaned star-schema datasets, Power Query M code, DAX measures, and the custom JSON theme are pre-generated for a clean 10-minute build (or direct Oracle connection via `sql/oracle/04_reporting_views.sql`).

## 1. Import Star-Schema Tables
Open **Power BI Desktop** -> **Get Data** -> **Text/CSV** and load all files from `data/powerbi_exports/`:
1. `fact_card_transactions.csv`
2. `dim_cardholder.csv`
3. `dim_merchant.csv`
4. `dim_date.csv`
5. `dim_fraud_rule.csv`
6. `agg_rule_performance.csv`

*(Optional: Import `powerbi/card_sentinel_theme.json` under **View -> Themes -> Browse for themes**.)*

## 2. Configure Star-Schema Relationships (Model View)
| From (Many) | Column | To (One) | Column | Cardinality | Cross-Filter |
|---|---|---|---|---|---|
| `fact_card_transactions` | `card_id` | `dim_cardholder` | `card_id` | Many-to-One (`*:1`) | Single |
| `fact_card_transactions` | `merchant_id` | `dim_merchant` | `merchant_id` | Many-to-One (`*:1`) | Single |
| `fact_card_transactions` | `date_key` | `dim_date` | `date_key` | Many-to-One (`*:1`) | Single |
| `fact_card_transactions` | `primary_rule_triggered` | `dim_fraud_rule` | `rule_code` | Many-to-One (`*:1`) | Single |

Mark `dim_date` as the Date Table (`date_key`).

## 3. Add DAX Measures
Create a `_Measures` table (**Enter Data** -> empty table) and copy the measures from `powerbi/dax_measures.dax`:
- Volume & Baseline: `Total Transactions`, `Total Transaction Volume ($)`, `Labelled Fraud Txns`, `Flagged Fraud Txns`
- Evaluation: `Precision`, `Recall (Detection Rate)`, `F1 Score`, `False Positive Rate (FPR)`, `Lift Over Random`
- Financial Impact: `Total Fraud Exposure ($)`, `Fraud Loss Prevented ($)`, `Fraud Value Capture (%)`

## 4. Recommended 3-Page Dashboard Layout

### Page 1: Executive Fraud Overview
- **Top KPI Cards (5):** `Total Transactions`, `Flagged Fraud Txns`, `Precision`, `Recall (Detection Rate)`, `Fraud Value Capture (%)`
- **Slicers (Left/Top):** `dim_date[month_label]`, `fact_card_transactions[channel]`, `dim_merchant[mcc_category]`, `dim_cardholder[card_tier]`
- **Visual 1 (Line & Clustered Column):** Daily `Total Transaction Volume ($)` vs `Flagged Fraud Txns` & `Labelled Fraud Txns`
- **Visual 2 (Clustered Bar):** `Fraud Loss Prevented ($)` vs `Missed Fraud Leakage ($)` by `dim_merchant[mcc_category]`
- **Visual 3 (Donut / Matrix):** `Flagged Fraud Txns` by `risk_band` (`Critical (Auto-Hold)` vs `High (Analyst Review)`)

### Page 2: Flagged Transaction Investigation Queue (Core Rubric Deliverable)
- **Slicers:** `risk_band`, `alert_outcome` (`True Positive`, `False Positive`), `primary_rule_triggered`, `is_midnight_window`
- **Main Investigation Table:** `txn_id`, `txn_timestamp`, `card_id`, `dim_merchant[merchant_name]`, `dim_merchant[mcc_category]`, `channel`, `amount_usd`, `txns_in_10min`, `amount_zscore`, `travel_km_from_prev`, `composite_risk_score`, `triggered_rules_list`, `alert_outcome`
- **Drill-Through Page:** Right-click `card_id` -> inspect complete 90-day card timeline, home city vs transaction cities, and prior probe charges!

### Page 3: Rule Precision, Recall & Midnight Velocity Diagnostics
- **Visual 1 (Clustered Column from `agg_rule_performance`):** `precision`, `recall`, `f1_score` across `R1`–`R5` and `Composite Engine`
- **Visual 2 (Combo Chart by `txn_hour`):** Transaction count (bars) vs `Labelled Fraud Rate (%)` & `Alert Rate (%)` (lines), highlighting hours `00–04`
- **Visual 3 (Scatter Plot):** `amount_zscore` vs `txns_in_10min` colored by `alert_outcome`
