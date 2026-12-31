-- 0002_row_fingerprint.sql
-- Add nullable row_fingerprint + partial UNIQUE (user_id, row_fingerprint) indexes
-- across consolidated_transactions, broker_fund_ledger, and bank_transactions so
-- overlapping statement imports are idempotent at the database level without
-- breaking existing legacy rows where row_fingerprint IS NULL.

ALTER TABLE consolidated_transactions
    ADD COLUMN IF NOT EXISTS row_fingerprint TEXT;

ALTER TABLE broker_fund_ledger
    ADD COLUMN IF NOT EXISTS row_fingerprint TEXT;

ALTER TABLE bank_transactions
    ADD COLUMN IF NOT EXISTS row_fingerprint TEXT;

CREATE UNIQUE INDEX IF NOT EXISTS uq_tx_user_fingerprint
    ON consolidated_transactions (user_id, row_fingerprint)
    WHERE row_fingerprint IS NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_ledger_user_fingerprint
    ON broker_fund_ledger (user_id, row_fingerprint)
    WHERE row_fingerprint IS NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_bank_user_fingerprint
    ON bank_transactions (user_id, row_fingerprint)
    WHERE row_fingerprint IS NOT NULL;
