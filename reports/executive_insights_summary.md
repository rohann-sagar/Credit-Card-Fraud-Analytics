# Executive Insights & Fraud Pattern Analysis Summary

## 1. Key Findings at a Glance
- **Severe Class Imbalance Handled Properly:** Across **49,314** cleaned transactions (**1,800** cardholders, **320** merchants over 90 days), labelled fraud represents **1.61%** (**794** transactions).
- **High Financial Protection with Controlled Alert Load:** The composite 5-rule engine flagged **746** transactions (**1.51%** alert rate), achieving **72.25% Precision**, **67.88% Recall**, **0.7000 F1-Score**, **0.43% False Positive Rate**, and **91.67% Fraud Value Capture** (**44.87x Lift** over random review).
- **Zero-Drift SQL & Python Execution:** Automated verification across all **49,314** rows confirms **100% exact parity** between Python pandas/NumPy scoring and SQL window functions (`RANGE BETWEEN` rolling 10-minute windows and `LAG()` sequence checks).

---

## 2. Rule-by-Rule Precision, Recall & Value Capture

| Rule / Engine | Flagged | TP | FP | FN | Precision | Recall | F1-Score | Value Capture (%) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **R1: Rolling 10-Min Velocity (`>=3 txns`)** | 92 | 92 | 0 | 702 | 100.00% | 11.59% | 0.2077 | 3.57% |
| **R2: Personal Z-Score `>=3.2` & `>=1.35x` MCC P95** | 321 | 154 | 167 | 640 | 47.98% | 19.40% | 0.2762 | 58.82% |
| **R3: Midnight (`00-04h`) High-Risk CNP** | 245 | 225 | 20 | 569 | 91.84% | 28.34% | 0.4331 | 27.73% |
| **R4: Impossible Physical Travel (`>=500km, <=45m`)** | 98 | 76 | 22 | 718 | 77.55% | 9.57% | 0.1704 | 6.23% |
| **R5: Micro-Probe (`<=$5`) -> Cashout (`>=$380`)** | 70 | 70 | 0 | 724 | 100.00% | 8.82% | 0.1620 | 9.15% |
| **Composite Risk Engine (`Score >= 20`)** | **746** | **539** | **207** | **255** | **72.25%** | **67.88%** | **0.7000** | **91.67%** |

![Rule Precision, Recall & F1](figures/01_rule_precision_recall_f1.png)

---

## 3. Behavioral Fraud Patterns Uncovered

1. **Midnight Vulnerability Spike (`00:00–04:59`):**
   - Although overnight hours represent a small fraction of total card volume, Card-Not-Present attacks lacking 3DS authentication (`NO_3DS`) or originating from foreign IPs drive a massive fraud-rate surge between midnight and `04:59`.
   - Crucially, epoch-second / `INTERVAL` windowing caught **12 velocity bursts** and **10 micro-probe sequences** that crossed `23:55 -> 00:05`, which naive date-grouped queries miss.
   ![Hourly Fraud Midnight Pattern](figures/02_hourly_fraud_midnight_pattern.png)

2. **High-Ticket Outliers Drive Dollar Loss:**
   - While `R2_HIGH_AMOUNT_ZSCORE` has the lowest standalone precision (**47.98%**) due to legitimate travel/luxury purchases, it captures **58.82%** of total fraud dollar exposure—justifying its role as an analyst-review trigger (`weight = 25`) rather than an automatic card freeze.
   ![Alert Outcomes & Financial Impact](figures/03_alert_outcomes_and_financial_impact.png)

3. **Channel & MCC Concentration:**
   - High-risk MCCs (`Electronics & Gadgets`, `Digital Goods & Gaming`, `Luxury Retail`, `Wire & Quasi-Cash`) combined with `ECOM`/`IN_APP` channels concentrate the majority of losses, while `POS`/`ATM` fraud predominantly surfaces as cloned-card impossible travel (`77.55%` precision).
   ![MCC Channel Heatmap](figures/04_mcc_channel_fraud_heatmap.png)

---

## 4. Operational Recommendations
1. **Two-Tier Actioning:** Auto-hold transactions in `Critical (Auto-Hold)` (`composite_risk_score >= 45`, where 2+ rules co-fire) via real-time step-up OTP, while routing `score 20–44` alerts to human analysts.
2. **Mandate 3DS Step-Up Overnight:** Enforcing mandatory 3DS/biometric challenge on `NO_3DS` e-commerce orders `>= $350` between `00:00–04:59` in high-risk MCCs addresses the single highest-precision fraud vector (`91.84%` precision).
3. **Stateful Velocity Counters in Production:** Keep rolling 10-minute counters and `LAG(amount_usd)` probe memory keyed strictly by `card_id` in UTC epoch seconds rather than calendar-day buckets.
