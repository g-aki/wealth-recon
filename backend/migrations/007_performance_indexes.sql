-- Performance indexes for frequently filtered user-scoped queries

CREATE INDEX IF NOT EXISTS idx_epf_user
    ON epf_passbook_entries(user_id);

CREATE INDEX IF NOT EXISTS idx_us_lots_user_sf_src_sym
    ON us_stock_lots(user_id, source_file_id, source_system, broker_platform, symbol);

CREATE INDEX IF NOT EXISTS idx_salary_records_user_sf
    ON salary_records(user_id, source_file_id);
