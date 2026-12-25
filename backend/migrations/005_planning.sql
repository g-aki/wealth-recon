-- Phase 6 Planning: Financial Goals, In-App Alerts, Saved Report Configs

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
