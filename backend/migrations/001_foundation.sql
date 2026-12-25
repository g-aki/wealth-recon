-- Phase 1 Foundation: Canonical Instruments, Historical Prices, Portfolio Snapshots, Calculation Audit Log

CREATE TABLE IF NOT EXISTS instrument_master (
    id               BIGSERIAL PRIMARY KEY,
    canonical_key    TEXT NOT NULL UNIQUE,
    instrument_name  TEXT NOT NULL,
    isin             TEXT,
    symbol           TEXT,
    amfi_code        TEXT,
    asset_class      TEXT NOT NULL,
    category         TEXT,
    sub_category     TEXT,
    market           TEXT NOT NULL DEFAULT 'IN',
    currency         TEXT NOT NULL DEFAULT 'INR',
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_instrument_master_isin ON instrument_master(isin);
CREATE INDEX IF NOT EXISTS idx_instrument_master_symbol_market ON instrument_master(symbol, market);

CREATE TABLE IF NOT EXISTS historical_prices (
    id             BIGSERIAL PRIMARY KEY,
    instrument_id  BIGINT NOT NULL REFERENCES instrument_master(id) ON DELETE CASCADE,
    price_date     DATE NOT NULL,
    close_price    NUMERIC(20, 6) NOT NULL,
    currency       TEXT NOT NULL DEFAULT 'INR',
    source         TEXT NOT NULL DEFAULT 'MANUAL' CHECK (source IN ('STATEMENT', 'MANUAL', 'CSV_IMPORT')),
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (instrument_id, price_date, source)
);

CREATE INDEX IF NOT EXISTS idx_historical_prices_inst_date ON historical_prices(instrument_id, price_date DESC);

CREATE TABLE IF NOT EXISTS portfolio_snapshots (
    id                 BIGSERIAL PRIMARY KEY,
    user_id            BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    snapshot_date      DATE NOT NULL,
    granularity        TEXT NOT NULL DEFAULT 'MONTHLY' CHECK (granularity IN ('DAILY', 'MONTHLY', 'YEARLY')),
    provenance         TEXT NOT NULL DEFAULT 'RECONSTRUCTED' CHECK (provenance IN ('ACTUAL', 'RECONSTRUCTED')),
    currency           TEXT NOT NULL DEFAULT 'INR',
    gross_assets       NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    total_liabilities  NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    net_worth          NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    breakdown_json     JSONB,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, snapshot_date, granularity, currency)
);

CREATE INDEX IF NOT EXISTS idx_portfolio_snapshots_user_date ON portfolio_snapshots(user_id, snapshot_date DESC);

CREATE TABLE IF NOT EXISTS calculation_audit_log (
    id               BIGSERIAL PRIMARY KEY,
    user_id          BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    calc_type        TEXT NOT NULL,
    rule_version     TEXT NOT NULL,
    effective_date   DATE,
    inputs_summary   JSONB,
    outputs_summary  JSONB,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_calc_audit_user_type ON calculation_audit_log(user_id, calc_type, created_at DESC);
