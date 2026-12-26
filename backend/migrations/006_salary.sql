-- Phase 4 & 5: Salary Analysis Master & Dynamic Component Tables (Optimized 4-Table Design)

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
