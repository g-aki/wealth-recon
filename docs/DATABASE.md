# Wealth Recon Database Reference

**Engine:** PostgreSQL 16+ (`wealth_recon_db`)  
**Connection Layer:** `backend/app/db.py` (`ThreadedConnectionPool`, `PgConnection`, `apply_migrations`)  
**DDL Source:** [schema.sql](../backend/schema.sql) (single source of truth for all 25 tables, constraints, and indexes).

---

## 1. Database Format & Design Principles

1. **Multi-User Isolation:** Every portfolio, transaction, bank, EPF, balance sheet, planning, and salary table includes `user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE`. Deleting a user cascades to all their imported and derived records.
2. **Idempotent SHA-256 Ingestion:** `source_files` enforces `UNIQUE (user_id, file_hash)`. Re-syncing or re-uploading an unchanged file is skipped automatically; deleting a `source_files` row cascades to its imported rows (`ON DELETE CASCADE`, except `salary_records.source_file_id` which uses `ON DELETE SET NULL`).
3. **Exact Monetary Precision:** Quantities use `NUMERIC(20, 6)` and monetary amounts use `NUMERIC(20, 2)` (with `NUMERIC(10, 4)` for FX rates and percentages) to avoid floating-point rounding drift.
4. **Connection Pooling & Batching:** `db.py` manages a thread-safe `psycopg2.pool.ThreadedConnectionPool` (up to 32 concurrent connections guarded by a `BoundedSemaphore`) with `execute_batch` (`PgConnection.executemany`) for bulk ingestion.
5. **Schema Initialization & Migrations:** `init_db()` applies [schema.sql](../backend/schema.sql) idempotently (`CREATE TABLE IF NOT EXISTS` / `CREATE INDEX IF NOT EXISTS`) and then runs `apply_migrations()` for all versioned `.sql` files in `backend/migrations/` (`0001_baseline_schema.sql`, `0002_row_fingerprint.sql`), recording applied filenames in `schema_migrations`.
6. **PII Protection:** `salary_records` stores only masked identifiers (`pan_masked`, `uan_masked`, `pf_number_masked`, `bank_account_masked`, `employee_id_masked`) and omits `employee_name`. `epf_passbook_entries` stores raw `uan`, `member_id`, and `particulars` server-side so transfer matching and eligibility deduplication stay exact, and masks all three strictly at the API boundary via `app/privacy.py`. Legacy DBs with masked EPF rows can be repaired locally via `python -m app.epf.repair_masked_ids` (dry-run by default; `--apply` to commit). Balance-sheet `account_or_policy_no` is similarly stored raw and masked on every list/summary/create/update response (with explicit `POST .../reveal`).

---

## 2. Core & Ingestion Tables

### `users`
Portfolio profiles for multi-user isolation.

| Column | Type | Constraints / Default | Description |
| :--- | :--- | :--- | :--- |
| `id` | `BIGSERIAL` | `PRIMARY KEY` | User ID (`1` is the primary default portfolio) |
| `name` | `TEXT` | `NOT NULL UNIQUE` | Display name |
| `slug` | `TEXT` | `NOT NULL UNIQUE` | Filesystem folder slug under `data/users/<slug>/` |
| `email` | `TEXT` | Nullable | Optional profile email |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Creation timestamp |

### `source_files`
Tracks every imported statement file per user for SHA-256 deduplication and audit lineage.

| Column | Type | Constraints / Default | Description |
| :--- | :--- | :--- | :--- |
| `id` | `BIGSERIAL` | `PRIMARY KEY` | Source file ID |
| `user_id` | `BIGINT` | `NOT NULL FK -> users(id) ON DELETE CASCADE` | Owning user |
| `filename` | `TEXT` | `NOT NULL` | Base filename |
| `file_path` | `TEXT` | `NOT NULL` | Local disk path |
| `statement_type` | `TEXT` | `NOT NULL` | Parser-assigned type (e.g. `groww_mf_holdings`, `cdsl_cas_pdf`) |
| `file_hash` | `TEXT` | `NOT NULL` | SHA-256 hex digest (`UNIQUE (user_id, file_hash)`) |
| `rows_parsed` | `INTEGER` | `NOT NULL DEFAULT 0` | Total rows persisted |
| `imported_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Import timestamp |
| `period_start` | `DATE` | Nullable | Statement coverage start date |
| `period_end` | `DATE` | Nullable | Statement coverage end date |

### `schema_migrations`
Created and updated automatically by `apply_migrations()` to track versioned `.sql` migrations (`0001_baseline_schema.sql`, `0002_row_fingerprint.sql`, etc.).

| Column | Type | Constraints / Default | Description |
| :--- | :--- | :--- | :--- |
| `version` | `TEXT` | `PRIMARY KEY` | Migration filename |
| `applied_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Application timestamp |

---

## 3. Indian Holdings, Transactions & Broker Ledgers

### `consolidated_holdings`
Normalized holdings across Indian brokers (`Groww`, `Paytm_PDF`, `Zerodha`), RTAs (`CAMS_PDF`), and depositories (`CDSL_CAS`).

| Column | Type | Constraints / Default | Description |
| :--- | :--- | :--- | :--- |
| `id` | `BIGSERIAL` | `PRIMARY KEY` | Holding ID |
| `user_id` | `BIGINT` | `NOT NULL FK -> users(id) ON DELETE CASCADE` | Owning user |
| `source_file_id` | `BIGINT` | `NOT NULL FK -> source_files(id) ON DELETE CASCADE` | Source file |
| `source_system` | `TEXT` | `NOT NULL DEFAULT 'Groww'` | `Groww`, `Paytm_PDF`, `Zerodha`, `CAMS_PDF`, `CDSL_CAS`, etc. |
| `asset_class` | `TEXT` | `NOT NULL` | `Mutual Fund`, `Equity`, `ETF`, `Bond` |
| `instrument_name` | `TEXT` | `NOT NULL` | Scheme or stock name |
| `isin` | `TEXT` | Nullable | ISIN identifier |
| `symbol` | `TEXT` | Nullable | Exchange ticker symbol |
| `amc_or_exchange` | `TEXT` | Nullable | AMC or exchange name |
| `category` / `sub_category` | `TEXT` | Nullable | Fund/asset classification |
| `folio_no` | `TEXT` | Nullable | Mutual fund folio or DP ID |
| `source_platform` | `TEXT` | `NOT NULL DEFAULT 'Groww'` | Originating platform (`Groww`, `External`, etc.) |
| `quantity` | `NUMERIC(20, 6)` | `NOT NULL` | Units or shares |
| `avg_buy_price` | `NUMERIC(20, 6)` | Nullable | Average buy price |
| `invested_value` | `NUMERIC(20, 2)` | `NOT NULL` | Cost basis |
| `current_price` | `NUMERIC(20, 6)` | Nullable | Latest NAV / market price |
| `current_value` | `NUMERIC(20, 2)` | `NOT NULL` | Current market value |
| `unrealized_pnl` | `NUMERIC(20, 2)` | `NOT NULL` | Unrealized P&L |
| `xirr_pct` | `NUMERIC(10, 4)` | Nullable | Reported XIRR if provided |
| `as_of_date` | `DATE` | Nullable | Snapshot valuation date |
| `market` | `TEXT` | `NOT NULL DEFAULT 'IN'` | `IN` or `US` |
| `currency` | `TEXT` | `NOT NULL DEFAULT 'INR'` | `INR` or `USD` |

### `consolidated_transactions`
Normalized buy, sell, dividend, and withholding tax events across Indian and US statements.

| Column | Type | Constraints / Default | Description |
| :--- | :--- | :--- | :--- |
| `id` | `BIGSERIAL` | `PRIMARY KEY` | Transaction ID |
| `user_id` | `BIGINT` | `NOT NULL FK -> users(id) ON DELETE CASCADE` | Owning user |
| `source_file_id` | `BIGINT` | `NOT NULL FK -> source_files(id) ON DELETE CASCADE` | Source file |
| `source_system` | `TEXT` | `NOT NULL DEFAULT 'Groww'` | `Groww`, `Paytm_EQ`, `Paytm_ATS`, `Paytm_PDF`, `Zerodha`, `CAMS_PDF`, `CAMS_XLS`, etc. |
| `asset_class` | `TEXT` | `NOT NULL` | `Mutual Fund`, `Equity`, `ETF`, `Bond` |
| `instrument_name` | `TEXT` | `NOT NULL` | Instrument name |
| `isin` / `symbol` / `folio_no` | `TEXT` | Nullable | Identifiers |
| `transaction_type` | `TEXT` | `CHECK IN ('BUY','SELL','DIVIDEND','TAX_WITHHOLDING')` | Normalized event type |
| `quantity` | `NUMERIC(20, 6)` | `NOT NULL` | Units/shares |
| `unit_price` | `NUMERIC(20, 6)` | `NOT NULL` | Price/NAV per unit |
| `gross_amount` | `NUMERIC(20, 2)` | `NOT NULL` | Gross transaction value |
| `exchange` / `external_order_id` | `TEXT` | Nullable | Exchange & broker order/trade ID |
| `execution_date` | `DATE` | `NOT NULL` | Trade/payout date |
| `order_status` | `TEXT` | `NOT NULL DEFAULT 'Executed'` | Execution status |
| `market` / `currency` | `TEXT` | `DEFAULT 'IN'` / `DEFAULT 'INR'` | Market & currency |
| `row_fingerprint` | `TEXT` | Nullable | SHA-256 occurrence fingerprint (`uq_tx_user_fingerprint` partial unique index from `0002_row_fingerprint.sql`) |

### `broker_fund_ledger`
Broker cash ledger entries (`Groww`, `Paytm Money`) for deposits, withdrawals, settlements, and idle cash.

| Column | Type | Constraints / Default | Description |
| :--- | :--- | :--- | :--- |
| `id` | `BIGSERIAL` | `PRIMARY KEY` | Ledger row ID |
| `user_id` | `BIGINT` | `NOT NULL FK -> users(id) ON DELETE CASCADE` | Owning user |
| `source_file_id` | `BIGINT` | `NOT NULL FK -> source_files(id) ON DELETE CASCADE` | Source file |
| `source_platform` | `TEXT` | `NOT NULL DEFAULT 'Groww'` | `Groww` or `Paytm Money` |
| `transaction_date` / `settlement_date` | `DATE` | `transaction_date NOT NULL` | Posting & settlement dates |
| `segment_type` / `transaction_type` | `TEXT` | Nullable | Segment & entry type |
| `narration` / `bill_no` / `voucher_no` | `TEXT` | Nullable | Ledger narration & references |
| `debit` / `credit` / `balance` | `NUMERIC(20, 2)` | `NOT NULL DEFAULT 0.00` | Amounts & running balance |
| `row_fingerprint` | `TEXT` | Nullable | SHA-256 occurrence fingerprint (`uq_ledger_user_fingerprint` partial unique index from `0002_row_fingerprint.sql`) |

---

## 4. US Stocks & Foreign Exchange

### `us_stock_lots`
Tax-lot-level holdings for Charles Schwab & Fidelity (Equity, ETF, RSU, ESPP).

| Column | Type | Constraints / Default | Description |
| :--- | :--- | :--- | :--- |
| `id` | `BIGSERIAL` | `PRIMARY KEY` | Lot ID |
| `user_id` | `BIGINT` | `NOT NULL FK -> users(id) ON DELETE CASCADE` | Owning user |
| `source_file_id` | `BIGINT` | `NOT NULL FK -> source_files(id) ON DELETE CASCADE` | Source file |
| `source_system` | `TEXT` | `NOT NULL` | `us_schwab_lots`, `us_espp_purchases`, `us_rsu_lots` |
| `broker_platform` | `TEXT` | `NOT NULL` | `Schwab` or `Fidelity` |
| `asset_class` | `TEXT` | `NOT NULL` | `Equity` or `ETF` |
| `symbol` / `instrument_name` | `TEXT` | `NOT NULL` | Ticker & name |
| `plan_id` / `share_source` | `TEXT` | Nullable | `RSU`, `ESPP`, or plan ID |
| `acquired_date` | `DATE` | `NOT NULL` | Vest/purchase date |
| `grant_date` / `holding_period_met_date` | `DATE` | Nullable | Grant & LTCG qualifying dates |
| `quantity` / `available_to_sell` | `NUMERIC(20, 6)` | `quantity NOT NULL` | Share counts |
| `cost_per_share` / `current_price` | `NUMERIC(20, 6)` | `NOT NULL` | USD per-share prices |
| `cost_basis` / `market_value` / `gain_loss` | `NUMERIC(20, 2)` | `NOT NULL` | USD totals |
| `gain_loss_pct` | `NUMERIC(10, 4)` | Nullable | Unrealized % |
| `holding_period` | `TEXT` | `NOT NULL` | `Short Term` or `Long Term` |
| `currency` | `TEXT` | `NOT NULL DEFAULT 'USD'` | Currency |

### `fx_rates`
Historical SBI TT Buy / TT Sell USD→INR card rates (`backend/app/resources/sbi_tt_usd_inr.csv` + manual upserts).

| Column | Type | Constraints / Default | Description |
| :--- | :--- | :--- | :--- |
| `id` | `BIGSERIAL` | `PRIMARY KEY` | Rate ID |
| `rate_date` | `DATE` | `NOT NULL` | Effective date (`UNIQUE (rate_date, currency, source)`) |
| `currency` | `TEXT` | `NOT NULL DEFAULT 'USD'` | Foreign currency |
| `tt_buy` / `tt_sell` | `NUMERIC(10, 4)` | `NOT NULL` | SBI TT Buy / TT Sell rates |
| `source` | `TEXT` | `NOT NULL DEFAULT 'SBI_TT'` | Rate source |

---

## 5. Banking & EPF Passbooks

### `bank_transactions`
Normalized bank statement rows (`HDFC`, `IDFC FIRST`, `SBI`) for 3-way cashflow & salary reconciliation.

| Column | Type | Constraints / Default | Description |
| :--- | :--- | :--- | :--- |
| `id` | `BIGSERIAL` | `PRIMARY KEY` | Bank transaction ID |
| `user_id` | `BIGINT` | `NOT NULL FK -> users(id) ON DELETE CASCADE` | Owning user |
| `source_file_id` | `BIGINT` | `NOT NULL FK -> source_files(id) ON DELETE CASCADE` | Source file |
| `bank_name` | `TEXT` | `NOT NULL DEFAULT 'Bank'` | Bank name |
| `transaction_date` | `DATE` | `NOT NULL` | Transaction date |
| `narration` / `reference_no` | `TEXT` | Nullable | Narration & ref/UTR |
| `debit` / `credit` / `balance` | `NUMERIC(20, 2)` | `NOT NULL DEFAULT 0.00` | Amounts & balance |
| `category` | `TEXT` | `NOT NULL DEFAULT 'OTHER'` | Auto-classified category |
| `matched_platform` | `TEXT` | Nullable | Matched broker/source |
| `row_fingerprint` | `TEXT` | Nullable | SHA-256 occurrence fingerprint (`uq_bank_user_fingerprint` partial unique index from `0002_row_fingerprint.sql`) |

### `epf_passbook_entries`
Multi-employer EPFO passbook ledger entries.

| Column | Type | Constraints / Default | Description |
| :--- | :--- | :--- | :--- |
| `id` | `BIGSERIAL` | `PRIMARY KEY` | Entry ID |
| `user_id` | `BIGINT` | `NOT NULL FK -> users(id) ON DELETE CASCADE` | Owning user |
| `source_file_id` | `BIGINT` | `NOT NULL FK -> source_files(id) ON DELETE CASCADE` | Source file |
| `uan` | `TEXT` | Nullable | Raw UAN stored locally for reconciliation; masked (`XXXXXXXX1234`) at API boundary |
| `member_id` | `TEXT` | `NOT NULL` | Raw EPF Member ID stored locally; masked at API boundary |
| `company_name` / `financial_year` | `TEXT` | `NOT NULL` | Employer & FY (`FY YYYY-YY`) |
| `wage_month` | `TEXT` | Nullable | Wage month |
| `transaction_date` | `DATE` | `NOT NULL` | Entry date |
| `particulars` / `tx_type` | `TEXT` | `NOT NULL` | Raw passbook text (embedded member IDs/UANs masked at API boundary) & type (`CONTRIBUTION`, `INTEREST`, `TRANSFER_IN`, `TRANSFER_OUT`, `WITHDRAWAL`) |
| `ee_deposit` / `er_deposit` / `eps_contribution` | `NUMERIC(20, 2)` | `NOT NULL DEFAULT 0.00` | Deposits |
| `ee_withdrawal` / `er_withdrawal` | `NUMERIC(20, 2)` | `NOT NULL DEFAULT 0.00` | Withdrawals / transfers out |
| `ee_balance` / `er_balance` / `pension_balance` | `NUMERIC(20, 2)` | `NOT NULL DEFAULT 0.00` | Running balances |

---

## 6. Foundation & Data Integrity Tables

| Table | Purpose | Key Columns & Constraints |
| :--- | :--- | :--- |
| `instrument_master` | Canonical security registry across brokers/markets | `canonical_key` (`UNIQUE`), `instrument_name`, `isin`, `symbol`, `amfi_code`, `asset_class`, `market`, `currency` |
| `historical_prices` | Time-series prices per instrument | `instrument_id` (`FK -> instrument_master`), `price_date`, `close_price`, `source` (`STATEMENT`/`MANUAL`/`CSV_IMPORT`), `UNIQUE (instrument_id, price_date, source)` |
| `portfolio_snapshots` | Historical `ACTUAL` & `RECONSTRUCTED` net worth series | `user_id`, `snapshot_date`, `granularity` (`DAILY`/`MONTHLY`/`YEARLY`), `provenance`, `gross_assets`, `total_liabilities`, `net_worth`, `breakdown_json` (`JSONB`), `UNIQUE (user_id, snapshot_date, granularity, currency)` |
| `calculation_audit_log` | Versioned calculation audit trail | `user_id`, `calc_type`, `rule_version`, `effective_date`, `inputs_summary` (`JSONB`), `outputs_summary` (`JSONB`) |
| `corporate_actions` | Splits, bonuses, mergers, demergers, ISIN/symbol changes | `user_id`, `instrument_id` (`FK SET NULL`), `action_type` (12 types), `ex_date`, `ratio_numerator`, `ratio_denominator`, `cash_component`, `status` (`PENDING_APPROVAL`/`APPROVED`/`REJECTED`) |
| `data_quality_issues` | Persisted anomaly & coverage findings | `user_id`, `issue_key`, `rule_id`, `severity` (`HIGH`/`MEDIUM`/`LOW`), `category`, `supporting_evidence` (`JSONB`), `status` (`OPEN`/`ACKNOWLEDGED`/`RESOLVED`), `UNIQUE (user_id, issue_key)` |

---

## 7. Balance Sheet, Intelligence & Planning Tables

| Table | Purpose | Key Columns & Constraints |
| :--- | :--- | :--- |
| `balance_sheet_items` | Off-broker assets, liabilities & insurance policies | `user_id`, `category` (`FIXED_INCOME`/`RETIREMENT`/`LIABILITY`/`INSURANCE`/`REAL_ESTATE`/`GOLD`), `sub_type`, `name`, `principal_or_cost`, `current_value`, `outstanding_balance`, `interest_rate`, `maturity_date`, `coverage_amount`, `nominee_name`, `metadata_json` (`JSONB`) |
| `fund_disclosures` | Mutual fund / ETF underlying stock weights for overlap | `user_id`, `fund_name`, `fund_isin`, `disclosure_date`, `stock_name`, `stock_isin`, `stock_symbol`, `sector`, `weight_pct` |
| `allocation_targets` | User target asset-class weights for rebalancing | `user_id`, `bucket_name`, `target_pct`, `UNIQUE (user_id, bucket_name)` |
| `financial_goals` | Goal targets & deterministic projections | `user_id`, `name`, `category`, `target_amount`, `target_date`, `allocated_corpus`, `monthly_contribution`, `annual_step_up_pct`, `expected_return_pct`, `inflation_pct`, `earmarked_bucket` |
| `in_app_alerts` | Maturity, expiry, and compliance alerts | `user_id`, `alert_key`, `category`, `title`, `due_date`, `severity`, `status` (`OPEN`/`DISMISSED`), `UNIQUE (user_id, alert_key)` |
| `saved_reports` | Saved custom wealth report configurations | `user_id`, `name`, `filters_json` (`JSONB`), `sections_json` (`JSONB`) |

---

## 8. Salary & Payslips Tables

| Table | Purpose | Key Columns & Constraints |
| :--- | :--- | :--- |
| `salary_employers` | Distinct employers per user | `user_id`, `employer_name`, `legal_entity`, `payroll_provider`, `doj`, `UNIQUE (user_id, employer_name)` |
| `salary_records` | Monthly payslip header & totals (all PII masked) | `user_id`, `employer_id` (`FK -> salary_employers`), `source_file_id` (`FK SET NULL`), `pay_period`, `payslip_month`, `payslip_year`, `designation`, `employee_id_masked`, `pan_masked`, `uan_masked`, `pf_number_masked`, `bank_account_masked`, `total_earnings`, `total_deductions`, `net_salary`, `employer_contributions_total`, `parser_name`, `format_id`, `parse_status`, `warnings_json` (`JSONB`), `edit_history_json` (`JSONB`) |
| `salary_components` | Line-item earnings, deductions, employer PF, and stock perqs | `user_id`, `salary_record_id` (`FK -> salary_records ON DELETE CASCADE`), `original_label`, `normalized_name`, `category`, `component_type` (`EARNING`/`DEDUCTION`/`EMPLOYER_CONTRIBUTION`/`STATUTORY_SUMMARY`), `amount`, `arrear_amount`, `ytd_amount`, `is_non_cash_perq`, `is_unknown`, `confidence` |
| `salary_component_mappings` | User-saved overrides for unknown payslip labels | `user_id`, `original_label`, `component_type`, `normalized_name`, `category`, `is_non_cash_perq`, `UNIQUE (user_id, original_label, component_type)` |

---

## 9. Performance Indexes (`schema.sql`)

- **Core & Portfolio:** `idx_source_files_user`, `idx_holdings_user_source`, `idx_holdings_user_asset`, `idx_tx_user_source`, `idx_tx_user_asset`, `idx_tx_user_date`, `uq_tx_user_fingerprint` (partial unique from `0002`), `idx_ledger_user_date`, `uq_ledger_user_fingerprint` (partial unique from `0002`), `idx_us_lots_user_symbol`, `idx_us_lots_user_sf_src_sym`, `idx_fx_rates_currency_date`.
- **Banking & EPF:** `idx_bank_tx_user_date`, `uq_bank_user_fingerprint` (partial unique from `0002`), `idx_epf_user`, `idx_epf_user_member_date`.
- **Foundation & Data Integrity:** `idx_instrument_master_isin`, `idx_instrument_master_symbol_market`, `idx_historical_prices_inst_date`, `idx_portfolio_snapshots_user_date`, `idx_calc_audit_user_type`, `idx_corp_actions_user_date`, `idx_corp_actions_isin_sym`, `idx_dq_issues_user_status`.
- **Balance Sheet, Intelligence, Planning & Salary:** `idx_bs_items_user_cat`, `idx_bs_items_maturity`, `idx_fund_disclosures_user_fund`, `idx_goals_user_date`, `idx_alerts_user_status`, `idx_salary_records_user_period`, `idx_salary_records_employer`, `idx_salary_records_user_sf`, `idx_salary_components_record`, `idx_salary_components_user_cat`.
