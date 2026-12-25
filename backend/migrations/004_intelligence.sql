-- Phase 5 Intelligence: Fund Disclosures (Overlap) & Target Allocations (Rebalancing)

CREATE TABLE IF NOT EXISTS fund_disclosures (
    id               BIGSERIAL PRIMARY KEY,
    user_id          BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    fund_name        TEXT NOT NULL,
    fund_isin        TEXT,
    disclosure_date  DATE NOT NULL,
    stock_name       TEXT NOT NULL,
    stock_isin       TEXT,
    stock_symbol     TEXT,
    sector           TEXT,
    weight_pct       NUMERIC(8, 4) NOT NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_fund_disclosures_user_fund ON fund_disclosures(user_id, fund_name, disclosure_date DESC);

CREATE TABLE IF NOT EXISTS allocation_targets (
    id           BIGSERIAL PRIMARY KEY,
    user_id      BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    bucket_name  TEXT NOT NULL,
    target_pct   NUMERIC(6, 2) NOT NULL,
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, bucket_name)
);
