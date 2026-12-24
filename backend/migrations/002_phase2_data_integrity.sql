-- Phase 2 Data Integrity: Corporate Actions & Unified Data-Quality Issues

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
