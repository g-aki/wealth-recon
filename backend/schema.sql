-- Wealth Recon Multi-User PostgreSQL Schema
-- Target Database: wealth_recon_db (PostgreSQL 16+)

CREATE TABLE IF NOT EXISTS users (
    id          BIGSERIAL PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,
    slug        TEXT NOT NULL UNIQUE,
    email       TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS source_files (
    id              BIGSERIAL PRIMARY KEY,
    user_id         BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    filename        TEXT NOT NULL,
    file_path       TEXT NOT NULL,
    statement_type  TEXT NOT NULL,
    file_hash       TEXT NOT NULL,
    rows_parsed     INTEGER NOT NULL DEFAULT 0,
    imported_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    period_start    DATE,
    period_end      DATE,
    UNIQUE (user_id, file_hash)
);

CREATE TABLE IF NOT EXISTS consolidated_holdings (
    id               BIGSERIAL PRIMARY KEY,
    user_id          BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    source_file_id   BIGINT NOT NULL REFERENCES source_files(id) ON DELETE CASCADE,
    source_system    TEXT NOT NULL DEFAULT 'Groww',
    asset_class      TEXT NOT NULL,
    instrument_name  TEXT NOT NULL,
    isin             TEXT,
    symbol           TEXT,
    amc_or_exchange  TEXT,
    category         TEXT,
    sub_category     TEXT,
    folio_no         TEXT,
    source_platform  TEXT NOT NULL DEFAULT 'Groww',
    quantity         NUMERIC(20, 6) NOT NULL,
    avg_buy_price    NUMERIC(20, 6),
    invested_value   NUMERIC(20, 2) NOT NULL,
    current_price    NUMERIC(20, 6),
    current_value    NUMERIC(20, 2) NOT NULL,
    unrealized_pnl   NUMERIC(20, 2) NOT NULL,
    xirr_pct         NUMERIC(10, 4),
    as_of_date       DATE,
    market           TEXT NOT NULL DEFAULT 'IN',
    currency         TEXT NOT NULL DEFAULT 'INR'
);

CREATE TABLE IF NOT EXISTS consolidated_transactions (
    id                 BIGSERIAL PRIMARY KEY,
    user_id            BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    source_file_id     BIGINT NOT NULL REFERENCES source_files(id) ON DELETE CASCADE,
    source_system      TEXT NOT NULL DEFAULT 'Groww',
    asset_class        TEXT NOT NULL,
    instrument_name    TEXT NOT NULL,
    isin               TEXT,
    symbol             TEXT,
    folio_no           TEXT,
    transaction_type   TEXT NOT NULL CHECK (transaction_type IN ('BUY', 'SELL', 'DIVIDEND', 'TAX_WITHHOLDING')),
    quantity           NUMERIC(20, 6) NOT NULL,
    unit_price         NUMERIC(20, 6) NOT NULL,
    gross_amount       NUMERIC(20, 2) NOT NULL,
    exchange           TEXT,
    external_order_id  TEXT,
    execution_date     DATE NOT NULL,
    order_status       TEXT NOT NULL DEFAULT 'Executed',
    market             TEXT NOT NULL DEFAULT 'IN',
    currency           TEXT NOT NULL DEFAULT 'INR'
);

CREATE TABLE IF NOT EXISTS us_stock_lots (
    id                       BIGSERIAL PRIMARY KEY,
    user_id                  BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    source_file_id           BIGINT NOT NULL REFERENCES source_files(id) ON DELETE CASCADE,
    source_system            TEXT NOT NULL,
    broker_platform          TEXT NOT NULL,
    asset_class              TEXT NOT NULL,
    symbol                   TEXT NOT NULL,
    instrument_name          TEXT NOT NULL,
    plan_id                  TEXT,
    share_source             TEXT,
    acquired_date            DATE NOT NULL,
    grant_date               DATE,
    holding_period_met_date  DATE,
    quantity                 NUMERIC(20, 6) NOT NULL,
    available_to_sell        NUMERIC(20, 6),
    cost_per_share           NUMERIC(20, 6) NOT NULL,
    cost_basis               NUMERIC(20, 2) NOT NULL,
    current_price            NUMERIC(20, 6) NOT NULL,
    market_value             NUMERIC(20, 2) NOT NULL,
    gain_loss                NUMERIC(20, 2) NOT NULL,
    gain_loss_pct            NUMERIC(10, 4),
    holding_period           TEXT NOT NULL,
    currency                 TEXT NOT NULL DEFAULT 'USD'
);

CREATE TABLE IF NOT EXISTS bank_transactions (
    id                BIGSERIAL PRIMARY KEY,
    user_id           BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    source_file_id    BIGINT NOT NULL REFERENCES source_files(id) ON DELETE CASCADE,
    bank_name         TEXT NOT NULL DEFAULT 'Bank',
    transaction_date  DATE NOT NULL,
    narration         TEXT,
    reference_no      TEXT,
    debit             NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    credit            NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    balance           NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    category          TEXT NOT NULL DEFAULT 'OTHER',
    matched_platform  TEXT
);

CREATE TABLE IF NOT EXISTS broker_fund_ledger (
    id                BIGSERIAL PRIMARY KEY,
    user_id           BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    source_file_id    BIGINT NOT NULL REFERENCES source_files(id) ON DELETE CASCADE,
    source_platform   TEXT NOT NULL DEFAULT 'Groww',
    transaction_date  DATE NOT NULL,
    settlement_date   DATE,
    segment_type      TEXT,
    transaction_type  TEXT,
    narration         TEXT,
    bill_no           TEXT,
    voucher_no        TEXT,
    debit             NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    credit            NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    balance           NUMERIC(20, 2) NOT NULL DEFAULT 0.00
);

CREATE TABLE IF NOT EXISTS epf_passbook_entries (
    id                BIGSERIAL PRIMARY KEY,
    user_id           BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    source_file_id    BIGINT NOT NULL REFERENCES source_files(id) ON DELETE CASCADE,
    uan               TEXT,
    member_id         TEXT NOT NULL,
    company_name      TEXT NOT NULL,
    financial_year    TEXT NOT NULL,
    wage_month        TEXT,
    transaction_date  DATE NOT NULL,
    particulars       TEXT NOT NULL,
    tx_type           TEXT NOT NULL DEFAULT 'CONTRIBUTION',
    ee_deposit        NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    er_deposit        NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    eps_contribution  NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    ee_withdrawal     NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    er_withdrawal     NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    ee_balance        NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    er_balance        NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    pension_balance   NUMERIC(20, 2) NOT NULL DEFAULT 0.00
);

-- Multi-user & query performance indexes
CREATE INDEX IF NOT EXISTS idx_source_files_user ON source_files(user_id);
CREATE INDEX IF NOT EXISTS idx_holdings_user_source ON consolidated_holdings(user_id, source_system);
CREATE INDEX IF NOT EXISTS idx_holdings_user_asset ON consolidated_holdings(user_id, asset_class);
CREATE INDEX IF NOT EXISTS idx_tx_user_source ON consolidated_transactions(user_id, source_system);
CREATE INDEX IF NOT EXISTS idx_tx_user_asset ON consolidated_transactions(user_id, asset_class);
CREATE INDEX IF NOT EXISTS idx_tx_user_date ON consolidated_transactions(user_id, execution_date);
CREATE INDEX IF NOT EXISTS idx_ledger_user_date ON broker_fund_ledger(user_id, transaction_date);
CREATE INDEX IF NOT EXISTS idx_us_lots_user_symbol ON us_stock_lots(user_id, symbol);
CREATE INDEX IF NOT EXISTS idx_bank_tx_user_date ON bank_transactions(user_id, transaction_date);
CREATE INDEX IF NOT EXISTS idx_epf_user_member_date ON epf_passbook_entries(user_id, member_id, transaction_date);

-- Ensure columns exist on already-created databases
ALTER TABLE consolidated_holdings ADD COLUMN IF NOT EXISTS market TEXT NOT NULL DEFAULT 'IN';
ALTER TABLE consolidated_holdings ADD COLUMN IF NOT EXISTS currency TEXT NOT NULL DEFAULT 'INR';
ALTER TABLE consolidated_transactions ADD COLUMN IF NOT EXISTS market TEXT NOT NULL DEFAULT 'IN';
ALTER TABLE consolidated_transactions ADD COLUMN IF NOT EXISTS currency TEXT NOT NULL DEFAULT 'INR';

ALTER TABLE consolidated_transactions DROP CONSTRAINT IF EXISTS consolidated_transactions_transaction_type_check;
ALTER TABLE consolidated_transactions ADD CONSTRAINT consolidated_transactions_transaction_type_check CHECK (transaction_type IN ('BUY', 'SELL', 'DIVIDEND', 'TAX_WITHHOLDING'));

CREATE TABLE IF NOT EXISTS fx_rates (
    id          BIGSERIAL PRIMARY KEY,
    rate_date   DATE NOT NULL,
    currency    TEXT NOT NULL DEFAULT 'USD',
    tt_buy      NUMERIC(10, 4) NOT NULL,
    tt_sell     NUMERIC(10, 4) NOT NULL,
    source      TEXT NOT NULL DEFAULT 'SBI_TT',
    UNIQUE (rate_date, currency, source)
);
CREATE INDEX IF NOT EXISTS idx_fx_rates_currency_date ON fx_rates(currency, rate_date DESC);
