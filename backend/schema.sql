-- Wealth Recon Multi-User PostgreSQL Schema
-- Target Database: wealth_recon_db (PostgreSQL 16+)
-- Single source of truth for all tables, constraints, and indexes.

-- ============================================================================
-- 1. Core & Ingestion
-- ============================================================================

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

CREATE INDEX IF NOT EXISTS idx_source_files_user ON source_files(user_id);

-- ============================================================================
-- 2. Indian Holdings, Transactions & Broker Ledgers
-- ============================================================================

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

CREATE INDEX IF NOT EXISTS idx_holdings_user_source ON consolidated_holdings(user_id, source_system);
CREATE INDEX IF NOT EXISTS idx_holdings_user_asset ON consolidated_holdings(user_id, asset_class);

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
    currency           TEXT NOT NULL DEFAULT 'INR',
    row_fingerprint    TEXT
);

CREATE INDEX IF NOT EXISTS idx_tx_user_source ON consolidated_transactions(user_id, source_system);
CREATE INDEX IF NOT EXISTS idx_tx_user_asset ON consolidated_transactions(user_id, asset_class);
CREATE INDEX IF NOT EXISTS idx_tx_user_date ON consolidated_transactions(user_id, execution_date);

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
    balance           NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    row_fingerprint   TEXT
);

CREATE INDEX IF NOT EXISTS idx_ledger_user_date ON broker_fund_ledger(user_id, transaction_date);

-- ============================================================================
-- 3. US Stocks & Foreign Exchange
-- ============================================================================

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

CREATE INDEX IF NOT EXISTS idx_us_lots_user_symbol ON us_stock_lots(user_id, symbol);
CREATE INDEX IF NOT EXISTS idx_us_lots_user_sf_src_sym
    ON us_stock_lots(user_id, source_file_id, source_system, broker_platform, symbol);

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

-- ============================================================================
-- 4. Banking & EPF Passbooks
-- ============================================================================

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
    matched_platform  TEXT,
    row_fingerprint   TEXT
);

CREATE INDEX IF NOT EXISTS idx_bank_tx_user_date ON bank_transactions(user_id, transaction_date);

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

CREATE INDEX IF NOT EXISTS idx_epf_user ON epf_passbook_entries(user_id);
CREATE INDEX IF NOT EXISTS idx_epf_user_member_date ON epf_passbook_entries(user_id, member_id, transaction_date);

-- ============================================================================
-- 5. Canonical Instruments, Snapshots & Data Integrity
-- ============================================================================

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

CREATE TABLE IF NOT EXISTS corporate_actions (
    id                 BIGSERIAL PRIMARY KEY,
    user_id            BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    instrument_id      BIGINT REFERENCES instrument_master(id) ON DELETE SET NULL,
    symbol             TEXT,
    isin               TEXT,
    instrument_name    TEXT NOT NULL,
    action_type        TEXT NOT NULL CHECK (
        action_type IN (
            'SPLIT', 'BONUS', 'RIGHTS', 'MERGER', 'DEMERGER',
            'SPIN_OFF', 'BUYBACK', 'DELISTING', 'SYMBOL_CHANGE',
            'ISIN_CHANGE', 'MF_MERGER', 'DIVIDEND_REINVEST'
        )
    ),
    ex_date            DATE NOT NULL,
    record_date        DATE,
    ratio_numerator    NUMERIC(20, 6) NOT NULL DEFAULT 1,
    ratio_denominator  NUMERIC(20, 6) NOT NULL DEFAULT 1,
    new_symbol         TEXT,
    new_isin           TEXT,
    cash_component     NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    status             TEXT NOT NULL DEFAULT 'APPROVED' CHECK (status IN ('PENDING_APPROVAL', 'APPROVED', 'REJECTED')),
    source             TEXT NOT NULL DEFAULT 'MANUAL' CHECK (source IN ('MANUAL', 'CSV_IMPORT', 'SYSTEM')),
    notes              TEXT,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_corp_actions_user_date ON corporate_actions(user_id, ex_date DESC);
CREATE INDEX IF NOT EXISTS idx_corp_actions_isin_sym ON corporate_actions(user_id, isin, symbol);

CREATE TABLE IF NOT EXISTS data_quality_issues (
    id                    BIGSERIAL PRIMARY KEY,
    user_id               BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    issue_key             TEXT NOT NULL,
    rule_id               TEXT NOT NULL,
    severity              TEXT NOT NULL CHECK (severity IN ('HIGH', 'MEDIUM', 'LOW')),
    category              TEXT NOT NULL,
    title                 TEXT NOT NULL,
    description           TEXT NOT NULL,
    affected_entity       TEXT,
    affected_id           TEXT,
    supporting_evidence   JSONB,
    suggested_resolution  TEXT,
    status                TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'ACKNOWLEDGED', 'RESOLVED')),
    resolution_notes      TEXT,
    detected_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, issue_key)
);

CREATE INDEX IF NOT EXISTS idx_dq_issues_user_status ON data_quality_issues(user_id, status, severity);

-- ============================================================================
-- 6. Balance Sheet, Portfolio Intelligence & Planning
-- ============================================================================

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

CREATE TABLE IF NOT EXISTS financial_goals (
    id                    BIGSERIAL PRIMARY KEY,
    user_id               BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name                  TEXT NOT NULL,
    category              TEXT NOT NULL DEFAULT 'WEALTH',
    target_amount         NUMERIC(20, 2) NOT NULL,
    target_date           DATE NOT NULL,
    allocated_corpus      NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    monthly_contribution  NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    annual_step_up_pct    NUMERIC(6, 2) NOT NULL DEFAULT 0.00,
    expected_return_pct   NUMERIC(6, 2) NOT NULL DEFAULT 12.00,
    inflation_pct         NUMERIC(6, 2) NOT NULL DEFAULT 6.00,
    earmarked_bucket      TEXT,
    notes                 TEXT,
    created_at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_goals_user_date ON financial_goals(user_id, target_date ASC);

CREATE TABLE IF NOT EXISTS in_app_alerts (
    id             BIGSERIAL PRIMARY KEY,
    user_id        BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    alert_key      TEXT NOT NULL,
    category       TEXT NOT NULL,
    title          TEXT NOT NULL,
    due_date       DATE,
    severity       TEXT NOT NULL DEFAULT 'MEDIUM' CHECK (severity IN ('HIGH', 'MEDIUM', 'LOW')),
    status         TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'DISMISSED')),
    source_entity  TEXT,
    source_id      TEXT,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, alert_key)
);

CREATE INDEX IF NOT EXISTS idx_alerts_user_status ON in_app_alerts(user_id, status, due_date ASC);

CREATE TABLE IF NOT EXISTS saved_reports (
    id             BIGSERIAL PRIMARY KEY,
    user_id        BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name           TEXT NOT NULL,
    filters_json   JSONB NOT NULL DEFAULT '{}'::jsonb,
    sections_json  JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- 7. Salary & Payslips
-- ============================================================================

CREATE TABLE IF NOT EXISTS salary_employers (
    id                BIGSERIAL PRIMARY KEY,
    user_id           BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    employer_name     TEXT NOT NULL,
    legal_entity      TEXT,
    payroll_provider  TEXT,
    doj               TEXT,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, employer_name)
);

CREATE TABLE IF NOT EXISTS salary_records (
    id                            BIGSERIAL PRIMARY KEY,
    user_id                       BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    employer_id                   BIGINT NOT NULL REFERENCES salary_employers(id) ON DELETE CASCADE,
    source_file_id                BIGINT REFERENCES source_files(id) ON DELETE SET NULL,
    pay_period                    TEXT NOT NULL,
    payslip_month                 INTEGER NOT NULL,
    payslip_year                  INTEGER NOT NULL,
    payment_date                  DATE,
    payslip_type                  TEXT NOT NULL DEFAULT 'REGULAR',
    designation                   TEXT,
    department                    TEXT,
    location                      TEXT,
    paid_days                     NUMERIC(6, 2),
    working_days                  NUMERIC(6, 2),
    lop_days                      NUMERIC(6, 2),
    arrear_paid_days              NUMERIC(6, 2),
    employee_id_masked            TEXT,
    pan_masked                    TEXT,
    uan_masked                    TEXT,
    pf_number_masked              TEXT,
    bank_name                     TEXT,
    bank_account_masked           TEXT,
    currency                      TEXT NOT NULL DEFAULT 'INR',
    total_earnings                NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    total_deductions              NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    net_salary                    NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    employer_contributions_total  NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    gross_compensation            NUMERIC(20, 2),
    ctc                           NUMERIC(20, 2),
    ytd_earnings                  NUMERIC(20, 2),
    ytd_deductions                NUMERIC(20, 2),
    parser_name                   TEXT NOT NULL,
    parser_version                TEXT NOT NULL,
    format_id                     TEXT NOT NULL,
    parse_status                  TEXT NOT NULL DEFAULT 'PARSED_OK',
    approval_status               TEXT NOT NULL DEFAULT 'APPROVED',
    warnings_json                 JSONB NOT NULL DEFAULT '[]'::jsonb,
    edit_history_json             JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at                    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at                    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_salary_records_user_period
    ON salary_records(user_id, payslip_year DESC, payslip_month DESC);
CREATE INDEX IF NOT EXISTS idx_salary_records_employer
    ON salary_records(user_id, employer_id);
CREATE INDEX IF NOT EXISTS idx_salary_records_user_sf
    ON salary_records(user_id, source_file_id);

CREATE TABLE IF NOT EXISTS salary_components (
    id                 BIGSERIAL PRIMARY KEY,
    user_id            BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    salary_record_id   BIGINT NOT NULL REFERENCES salary_records(id) ON DELETE CASCADE,
    original_label     TEXT NOT NULL,
    normalized_name    TEXT NOT NULL,
    category           TEXT NOT NULL,
    component_type     TEXT NOT NULL CHECK (
        component_type IN ('EARNING', 'DEDUCTION', 'EMPLOYER_CONTRIBUTION', 'STATUTORY_SUMMARY')
    ),
    amount             NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    arrear_amount      NUMERIC(20, 2),
    reference_amount   NUMERIC(20, 2),
    ytd_amount         NUMERIC(20, 2),
    currency           TEXT NOT NULL DEFAULT 'INR',
    is_non_cash_perq   BOOLEAN NOT NULL DEFAULT FALSE,
    is_unknown         BOOLEAN NOT NULL DEFAULT FALSE,
    source_page        INTEGER NOT NULL DEFAULT 1,
    extraction_method  TEXT NOT NULL DEFAULT 'pdfplumber_table',
    confidence         NUMERIC(4, 3) NOT NULL DEFAULT 1.000
);

CREATE INDEX IF NOT EXISTS idx_salary_components_record
    ON salary_components(salary_record_id);
CREATE INDEX IF NOT EXISTS idx_salary_components_user_cat
    ON salary_components(user_id, component_type, category);

CREATE TABLE IF NOT EXISTS salary_component_mappings (
    id                BIGSERIAL PRIMARY KEY,
    user_id           BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    original_label    TEXT NOT NULL,
    component_type    TEXT NOT NULL CHECK (
        component_type IN ('EARNING', 'DEDUCTION', 'EMPLOYER_CONTRIBUTION')
    ),
    normalized_name   TEXT NOT NULL,
    category          TEXT NOT NULL,
    is_non_cash_perq  BOOLEAN NOT NULL DEFAULT FALSE,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, original_label, component_type)
);
