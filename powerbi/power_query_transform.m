// ============================================================================
// Power Query (M) Script for fact_card_transactions
// Update ProjectRootPath to your local repository path before refreshing.
// ============================================================================
let
    ProjectRootPath = "C:\Users\HP\.gemini\antigravity\scratch\credit-card-fraud-analytics\data\powerbi_exports\",
    Source = Csv.Document(
        File.Contents(ProjectRootPath & "fact_card_transactions.csv"),
        [Delimiter=",", Columns=31, Encoding=65001, QuoteStyle=QuoteStyle.Csv]
    ),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    TypedTable = Table.TransformColumnTypes(PromotedHeaders, {
        {"txn_id", type text},
        {"card_id", type text},
        {"merchant_id", type text},
        {"txn_date", type date},
        {"date_key", type date},
        {"txn_timestamp", type datetime},
        {"txn_hour", Int64.Type},
        {"is_midnight_window", Int64.Type},
        {"amount_usd", Currency.Type},
        {"channel", type text},
        {"txn_city", type text},
        {"auth_method", type text},
        {"is_foreign_ip", Int64.Type},
        {"txns_in_10min", Int64.Type},
        {"amount_zscore", type number},
        {"robust_mad_zscore", type number},
        {"travel_km_from_prev", type number},
        {"sec_since_prev_txn", type number},
        {"rule_r1_velocity", Int64.Type},
        {"rule_r2_amount_outlier", Int64.Type},
        {"rule_r3_midnight_cnp", Int64.Type},
        {"rule_r4_impossible_travel", Int64.Type},
        {"rule_r5_micro_probe_cashout", Int64.Type},
        {"rules_triggered_count", Int64.Type},
        {"composite_risk_score", Int64.Type},
        {"risk_band", type text},
        {"primary_rule_triggered", type text},
        {"triggered_rules_list", type text},
        {"is_flagged_fraud", Int64.Type},
        {"is_fraud_label", Int64.Type},
        {"alert_outcome", type text}
    })
in
    TypedTable
