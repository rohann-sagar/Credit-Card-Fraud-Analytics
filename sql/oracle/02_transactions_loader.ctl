-- ============================================================================
-- Oracle SQL*Loader Control File: 02_transactions_loader.ctl
-- Usage: sqlldr userid=analyst/password@orclpdb control=02_transactions_loader.ctl
-- ============================================================================
OPTIONS (SKIP=1, ERRORS=500, DIRECT=FALSE)
LOAD DATA
INFILE '../../data/raw/card_transactions_raw.csv'
BADFILE 'stg_transactions.bad'
DISCARDFILE 'stg_transactions.dsc'
TRUNCATE INTO TABLE stg_card_transactions
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
TRAILING NULLCOLS
(
    txn_id              CHAR(30),
    card_id             CHAR(20),
    merchant_id         CHAR(20),
    txn_timestamp_raw   CHAR(40),
    amount_usd          DECIMAL EXTERNAL,
    currency            CHAR(10),
    channel_raw         CHAR(30),
    txn_city            CHAR(60),
    txn_lat             DECIMAL EXTERNAL,
    txn_lon             DECIMAL EXTERNAL,
    auth_method         CHAR(30),
    is_foreign_ip       INTEGER EXTERNAL,
    is_fraud_label      INTEGER EXTERNAL,
    injected_pattern    CHAR(40)
)
