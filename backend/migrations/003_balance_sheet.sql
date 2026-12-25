-- Phase 3 Balance Sheet: Fixed Income, Retirement (PPF/SSY/NPS), Liabilities, Insurance, Real Estate & Gold

CREATE TABLE IF NOT EXISTS balance_sheet_items (
    id                    BIGSERIAL PRIMARY KEY,
    user_id               BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    category              TEXT NOT NULL CHECK (
        category IN ('FIXED_INCOME', 'RETIREMENT', 'LIABILITY', 'INSURANCE', 'REAL_ESTATE', 'GOLD')
    ),
    sub_type              TEXT NOT NULL,
    name                  TEXT NOT NULL,
    institution           TEXT,
    account_or_policy_no  TEXT,
    currency              TEXT NOT NULL DEFAULT 'INR',
    principal_or_cost     NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    current_value         NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    outstanding_balance   NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    interest_rate         NUMERIC(8, 4),
    start_date            DATE,
    maturity_date         DATE,
    emi_amount            NUMERIC(20, 2),
    coverage_amount       NUMERIC(20, 2),
    nominee_name          TEXT,
    ownership_pct         NUMERIC(5, 2) NOT NULL DEFAULT 100.00,
    metadata_json         JSONB,
    notes                 TEXT,
    created_at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_bs_items_user_cat ON balance_sheet_items(user_id, category, sub_type);
CREATE INDEX IF NOT EXISTS idx_bs_items_maturity ON balance_sheet_items(user_id, maturity_date);
