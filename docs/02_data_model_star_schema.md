# Data Model & Star-Schema Architecture

## 1. Dimensional Design Rationale
To support high-throughput **Oracle SQL window functions** (`PARTITION BY card_id ORDER BY txn_ts`) alongside fast **Power BI DirectQuery/Import slicing**, the warehouse separates transaction grain (`FACT_CARD_TRANSACTIONS`) from descriptive attributes (`DIM_CARDHOLDER`, `DIM_MERCHANT`, `DIM_DATE`, `DIM_FRAUD_RULE`) and isolates rejected records in `AUDIT_DQ_EXCEPTIONS`.

## 2. Star-Schema Diagram (Mermaid)

```mermaid
erDiagram
    DIM_CARDHOLDER ||--o{ FACT_CARD_TRANSACTIONS : "card_id (1:N)"
    DIM_MERCHANT ||--o{ FACT_CARD_TRANSACTIONS : "merchant_id (1:N)"
    DIM_DATE ||--o{ FACT_CARD_TRANSACTIONS : "date_key (1:N)"
    DIM_FRAUD_RULE ||--o{ FACT_CARD_TRANSACTIONS : "primary_rule_triggered (1:N)"

    DIM_CARDHOLDER {
        varchar2 card_id PK
        varchar2 customer_id
        varchar2 card_network
        varchar2 card_tier
        varchar2 home_city
        number credit_limit_usd
        number avg_monthly_spend_usd
        number is_enrolled_3ds
    }

    DIM_MERCHANT {
        varchar2 merchant_id PK
        varchar2 merchant_name
        varchar2 mcc_code
        varchar2 mcc_category
        varchar2 merchant_city
        varchar2 risk_tier
    }

    DIM_DATE {
        date date_key PK
        varchar2 full_date_str
        number calendar_year
        number month_num
        varchar2 month_label
        varchar2 day_name
        number is_weekend
    }

    DIM_FRAUD_RULE {
        varchar2 rule_code PK
        varchar2 rule_description
        number risk_weight
        varchar2 rule_family
    }

    FACT_CARD_TRANSACTIONS {
        varchar2 txn_id PK
        varchar2 card_id FK
        varchar2 merchant_id FK
        date date_key FK
        timestamp txn_ts
        number txn_epoch_sec
        number txn_hour
        number is_midnight_window
        number amount_usd
        varchar2 channel
        varchar2 txn_city
        varchar2 auth_method
        number is_foreign_ip
        number is_fraud_label
    }

    AUDIT_DQ_EXCEPTIONS {
        number exception_id PK
        varchar2 txn_id
        varchar2 card_id
        varchar2 exception_type
        number amount_usd
        timestamp detected_at
    }
```

## 3. Indexing & Partitioning Strategy (Oracle)
- **Composite Covering Index (`idx_fact_card_ts`):** `(card_id, txn_ts, txn_id)` eliminates expensive external sort spills during `PARTITION BY card_id ORDER BY txn_ts RANGE BETWEEN INTERVAL '10' MINUTE PRECEDING AND CURRENT ROW`.
- **Time-Range Partitioning:** Production deployments should partition `FACT_CARD_TRANSACTIONS` monthly on `date_key` for fast retention purging and partition pruning in Power BI incremental refresh.
