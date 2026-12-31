# Wealth Recon REST API Reference

Base URL (local dev): `http://127.0.0.1:8000`  
Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`  
Related docs: [System Architecture](ARCHITECTURE.md) | [Database Schema](DATABASE.md)

### Conventions & Privacy Guarantees
- **Multi-User Scoping:** Portfolio, holding, transaction, and audit endpoints accept `user_id` (query/path parameter, default `1`). Consolidated endpoints also accept `user_ids` (comma-separated IDs or `"all"`).
- **Error Format:** Non-2xx responses return JSON `{ "detail": "<message>" }` with standard HTTP status codes (`400` validation error, `403` missing/invalid local API token, `404` not found, `409` conflict, `422` typed row schema validation error, `500` server error).
- **Local API Token:** Mutating requests (`POST`, `PUT`, `PATCH`, `DELETE`) under `/api/` require header `X-Wealth-Recon-Token` obtained from `GET /api/bootstrap` (`Cache-Control: no-store`). Set `REQUIRE_API_TOKEN=0` only for local scripting.
- **Demo Mode:** Optional `X-DB-Mode: demo` header routes requests to an isolated demo PostgreSQL database when `DEMO_DB_ENABLED=1` and `DEMO_DATABASE_URL` points to a non-primary DB.
- **PII Masking:** Salary endpoints mask PAN, UAN, PF number, bank account, and employee ID (`pan_masked`, `uan_masked`, etc.) and omit `employee_name`. EPF and preview endpoints mask `uan`, `member_id`, and embedded IDs/UANs inside free-text `particulars` via `app/privacy.py` while keeping raw values server-side. Balance-sheet responses mask `account_or_policy_no` (adding `has_account_or_policy_no`); use `POST /api/balance-sheet/items/{item_id}/reveal` to view a single raw value (`Cache-Control: no-store`).

---

## 1. Health & User Profiles

| Method | Endpoint | Description | Parameters / Body |
| --- | --- | --- | --- |
| `GET` | `/api/health` | Health check | — |
| `GET` | `/api/bootstrap` | Return per-launch `X-Wealth-Recon-Token` for same-origin UI (`Cache-Control: no-store`) | — |
| `POST` | `/api/demo/reset` | Reset & re-seed synthetic demo DB (only when `DEMO_DB_ENABLED=1` and `X-DB-Mode: demo`) | Header: `X-DB-Mode: demo` |
| `GET` | `/api/users` | List all portfolio users with file counts | — |
| `POST` | `/api/users` | Create a new user profile & storage folder | JSON: `{ "name": string, "email"?: string }` |
| `DELETE` | `/api/users/{user_id}` | Delete a non-primary user and their imported records | Path: `user_id` (`id != 1`) |

---

## 2. File Upload & Ingestion Sync

| Method | Endpoint | Description | Parameters / Body |
| --- | --- | --- | --- |
| `POST` | `/api/users/{user_id}/upload/preview` | Stage uploaded files and return parsed rows (with masked EPF `uan`/`member_id`) & warnings for user review/editing before DB commit | Multipart form: `files[]`, `platform`, `symbol_overrides` (optional JSON) |
| `POST` | `/api/users/{user_id}/upload/commit` | Atomically commit user-reviewed staged statements (single DB transaction, preserves `_staging/` on error, typed Pydantic `422` validation, restores raw EPF `member_id`/`uan`/`particulars` server-side) | JSON: `{ "batch_id": string, "platform": string, "approved_files": [...] }` (each file supports optional `replace_account: bool`) |
| `DELETE` | `/api/users/{user_id}/upload/preview/{batch_id}` | Discard a staged upload batch without importing | Path: `user_id`, `batch_id` |
| `POST` | `/api/users/{user_id}/upload` | Direct upload & parse without staging review (legacy/scripted) | Multipart form: `files[]`, `platform`, `symbol_overrides` (optional JSON) |
| `POST` | `/api/ingest/sync` | Re-sync statements from disk for a user | Query: `user_id`, `platform` (`All` or specific), `asset_type` (`All` or specific), `force_reparse` (`bool`) |

---

## 3. Portfolio, Holdings & Ledgers

| Method | Endpoint | Description | Query Parameters |
| --- | --- | --- | --- |
| `GET` | `/api/dashboard/summary` | Deduplicated India INR KPIs (primary broker holdings, falling back to latest `CDSL_CAS` snapshot if none exist), asset & platform allocation, cash balances, and `source_files` | `user_id` |
| `GET` | `/api/holdings` | List holdings across all or filtered source systems (annotates every row with `is_current_holding: bool`) | `user_id`, `user_ids` (optional comma-separated or `all`), `source_system` (`All`, `Groww`, `Paytm_PDF`, `Zerodha`, `CAMS_PDF`, `CDSL_CAS`), `asset_class` (`All` or specific), `deduplicated` (`bool`, default `false`) |
| `GET` | `/api/transactions` | List normalized buy/sell/dividend transactions | `user_id`, `user_ids` (optional comma-separated or `all`), `source_system`, `asset_class`, `search` |
| `GET` | `/api/transactions/linked-mf` | Cross-source linked MF events (deduplicating Groww, Paytm, CAMS PDF, CAMS XLS) | `user_id` |
| `GET` | `/api/fund-ledger` | Broker fund ledger entries (deposits, withdrawals, settlements) | `user_id`, `platform` (`All`, `Groww`, `Paytm Money`) |
| `GET` | `/api/us/portfolio` | Foreign Stocks summary, broker/symbol/asset allocation, tax lots, ESPP purchases, Fidelity dividends & NRA tax, realized FIFO capital gains (with Rule 115 FX dates), historical SBI TT Buy/Sell INR equivalents, and `fx_warnings` | `user_id`, `rate_type` (`tt_buy` / `tt_sell`), `default_fx_rate` |
| `GET` | `/api/fx/rates` | List stored historical SBI TT Buy / TT Sell FX rates | `currency` (default `USD`) |
| `POST` | `/api/fx/rates` | Upsert historical SBI TT Buy / TT Sell FX rates | JSON: `{ "currency": "USD", "source": "SBI_TT", "rates": [...] }` |

---

## 4. Audit & Reconciliation

| Method | Endpoint | Description | Query Parameters |
| --- | --- | --- | --- |
| `GET` | `/api/compare/mf` | Groww vs. CAMS Mutual Fund holdings & transaction overlap audit | `user_id` |
| `GET` | `/api/audit/paytm-mf` | Paytm Money vs. CAMS Mutual Fund holdings & transaction overlap audit | `user_id` |
| `GET` | `/api/audit/groww-stocks` | Groww Equity/ETF FIFO cost audit (Holdings vs. Order History) | `user_id` |
| `GET` | `/api/audit/paytm-reconciliation` | Paytm 3-Way Equity audit (Demat Holdings ↔ Tradebook+ATS ↔ Fund Ledger) | `user_id` |
| `GET` | `/api/audit/timeline-coverage` | Statement timeline coverage & missing gap detection for Paytm Equity, Paytm Fund Ledger, and Bank Statements (per bank & Indian FY) | `user_id` |
| `GET` | `/api/audit/cashflow-reconciliation` | 3-Way Bank ↔ Broker Ledger ↔ Holdings cashflow audit (`MATCHED`, `SETTLED`, `UNMATCHED`) | `user_id` |
| `GET` | `/api/audit/cdsl-cas` | Cross-verify Groww, Paytm Money, and Zerodha holdings against CDSL CAS depository snapshot | `user_id`, `as_of_date` (optional `YYYY-MM-DD`) |

---

## 5. Analytics

| Method | Endpoint | Description | Query Parameters |
| --- | --- | --- | --- |
| `GET` | `/api/analytics/holding-horizon` | Holding-horizon FIFO breakdown across All, Groww, Paytm Money, and Zerodha using the shared corporate-action FIFO engine and dated tax-rule thresholds | `user_id` |
| `GET` | `/api/analytics/xirr` | Newton-Raphson Cashflow XIRR restricted to holdings with matching cashflows (includes `matched_current_value`, `excluded_value`, `excluded_holdings`, and Paytm `ledger_excluded_mf_value`) | `user_id` |
| `GET` | `/api/analytics/indian-capital-gains` | FIFO realized STCG/LTCG by Indian FY using shared corporate-action FIFO, fund classification, and dated tax rules (`by_regime`, `rule_id`, `tax_rate_pct`, `is_bonus`, `grandfathering_fmv_missing`, `corporate_actions_applied`) | `user_id` |

---

## 6. EPF Passbooks & Withdrawal Eligibility

| Method | Endpoint | Description | Parameters / Body |
| --- | --- | --- | --- |
| `GET` | `/api/epf/summary` | Consolidated EPF corpus, employer & FY breakdowns, deduplicated ledger entries (with masked `uan`/`member_id`/embedded `particulars` IDs), transfer reconciliation audit, missing FY coverage, and FY-wise EPF Interest Audit | Query: `user_id` |
| `GET` | `/api/epf/eligibility` | Evaluate EPF/EPS eligibility using raw server-side entries (G.S.R. 326(E) completed-months Table D allowing `< 6` months; housing cap `5` per G.S.R. 525(E); leap-day safe; masked `member_id` in output) | Query: `user_id`, `calculation_date` (optional `YYYY-MM-DD`) |
| `POST` | `/api/epf/eligibility` | Evaluate Form 31, Form 19, Form 10C (Table D), Form 10D, and Section 192A tax eligibility with custom calculation date & member declarations | JSON: `{ "user_id": int, "calculation_date"?: string, "declarations": object }` |


---

## 7. Canonical Instruments, Historical Prices & Consolidated Rollup

| Method | Endpoint | Description | Parameters / Body |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/instruments` | List canonical instruments from `instrument_master` | Query: `search`, `asset_class`, `market` |
| `POST` | `/api/instruments/sync` | Idempotently populate `instrument_master` from holdings & US lots | Query: `user_id`, `user_ids` (default `all`) |
| `GET` | `/api/instruments/{instrument_id}/prices` | List stored historical prices for an instrument | Path: `instrument_id` |
| `POST` | `/api/prices` | Upsert historical prices (`MANUAL`, `CSV_IMPORT`, `STATEMENT`) | JSON: `{ "prices": [{ "instrument_id": int, "price_date": string, "close_price": float, "currency"?: string, "source"?: string }] }` |
| `GET` | `/api/portfolio/consolidated` | Multi-user consolidated wealth rollup across India INR, US USD, and EPF | Query: `user_id`, `user_ids` (default `all`) |


---

## 8. Corporate Actions & Unified Data-Quality Engine

| Method | Endpoint | Description | Parameters / Body |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/corporate-actions` | List corporate actions for a user | Query: `user_id`, `status` |
| `POST` | `/api/corporate-actions` | Create a corporate action (`SPLIT`, `BONUS`, `RIGHTS`, `MERGER`, `DEMERGER`, etc.) | Query: `user_id`; JSON body |
| `POST` | `/api/corporate-actions/bulk` | Bulk create corporate actions | Query: `user_id`; JSON: `{ "actions": [...] }` |
| `PATCH` | `/api/corporate-actions/{action_id}` | Update corporate action status (`APPROVED`, `REJECTED`, `PENDING_APPROVAL`) | Query: `user_id`; JSON: `{ "status": string, "notes"?: string }` |
| `GET` | `/api/corporate-actions/reconciliation` | Compute corporate-action-adjusted quantities vs. reported holdings | Query: `user_id` |
| `GET` | `/api/data-quality/issues` | List persisted data-quality issues | Query: `user_id`, `status`, `severity` |
| `GET` | `/api/data-quality/completeness` | Data completeness summary (`NOT_SCANNED`, `ATTENTION_NEEDED`, or `COMPLETE`, plus `has_scanned`) | Query: `user_id` |
| `POST` | `/api/data-quality/scan` | Run deterministic anomaly & coverage scan and persist issues | Query: `user_id` |
| `PATCH` | `/api/data-quality/issues/{issue_id}` | Acknowledge or resolve a data-quality issue | Query: `user_id`; JSON: `{ "status": string, "resolution_notes"?: string }` |


---

## 9. Balance Sheet, Dividends & Stock Compensation Analytics

| Method | Endpoint | Description | Parameters / Body |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/balance-sheet/registry` | List supported balance sheet categories & sub-types (`FD`, `BOND`, `PPF`, `SSY`, `NPS`, `LOAN`, `INSURANCE`, `REAL_ESTATE`, `GOLD`) | — |
| `GET` | `/api/balance-sheet/items` | List user's balance sheet items (`account_or_policy_no` masked + `has_account_or_policy_no`) | Query: `user_id`, `category` |
| `POST` | `/api/balance-sheet/items` | Add a balance sheet item (response masked) | Query: `user_id`; JSON body |
| `PATCH` | `/api/balance-sheet/items/{item_id}` | Update an existing balance sheet item (ignores echoed masked `account_or_policy_no`) | Path: `item_id`; Query: `user_id`; JSON fields |
| `POST` | `/api/balance-sheet/items/{item_id}/reveal` | Explicitly reveal raw `account_or_policy_no` for a single item (`Cache-Control: no-store`, scoped by `user_id`) | Path: `item_id`; Query: `user_id` |
| `DELETE` | `/api/balance-sheet/items/{item_id}` | Delete a balance sheet item | Path: `item_id`; Query: `user_id` |
| `GET` | `/api/balance-sheet/summary` | True Net Worth (`Gross Assets - Outstanding Liabilities`) & insurance coverage summary (items masked) | Query: `user_id` |
| `GET` | `/api/analytics/dividends` | Unified India + US dividend income, withholding tax analytics & `fx_warnings` | Query: `user_id` |
| `GET` | `/api/analytics/stock-comp` | RSU & ESPP stock compensation analytics (cost basis, market value, unrealized gain, concentration) | Query: `user_id` |


---

## 10. Historical Net Worth & Performance Attribution

| Method | Endpoint | Description | Parameters / Body |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/wealth/history` | Monthly historical net worth (`ACTUAL` snapshots + `RECONSTRUCTED` cost-basis history) with `valuation_basis`, `contributions_inr`, `market_growth_inr`, per-bucket breakdown, MoM deltas, peak/CAGR summary | Query: `user_id`, `months` (`3..120`, default `12`), `start_date`, `end_date` (optional `YYYY-MM-DD`) |
| `POST` | `/api/wealth/snapshots/capture` | Capture and persist an `ACTUAL` point-in-time net worth snapshot | Query: `user_id`, `granularity` (`DAILY`, `MONTHLY`, `YEARLY`) |
| `GET` | `/api/analytics/attribution` | Wealth creation attribution (contributions, market appreciation, RSU/ESPP, FX impact, EPF + withdrawal adjustments, memo dividends, US XIRR, `fx_warnings`) | Query: `user_id` |


---

## 11. Portfolio Intelligence (Overlap, Tax Harvesting & Rebalancing)

| Method | Endpoint | Description | Parameters / Body |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/intelligence/disclosures` | Upload local mutual fund / ETF portfolio disclosures | Query: `user_id`; JSON: `{ "disclosures": [...] }` |
| `GET` | `/api/intelligence/overlap` | Compute direct equity + mutual fund underlying stock & sector overlap | Query: `user_id` |
| `GET` | `/api/intelligence/tax-simulation` | Read-only unrealized gains, ST/LT split, `us_unrealized_loss_inr`, tax-loss harvesting simulation & `fx_warnings` | Query: `user_id` |
| `GET` | `/api/intelligence/rebalance` | Portfolio rebalancing plan (`FRESH_INVESTMENT` or `BUY_SELL` mode) using `fund_classifier.py` buckets & `fx_warnings` | Query: `user_id`, `mode` |
| `POST` | `/api/intelligence/rebalance/targets` | Replace full user target allocation set (rejects empty/negative targets; must sum to 100%) | Query: `user_id`; JSON: `{ "targets": { ... } }` |


---

## 12. Goals, Alerts, Nominee Audit & Custom Reports

| Method | Endpoint | Description | Parameters / Body |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/planning/goals` | List financial goals with Conservative/Base/Optimistic projections | Query: `user_id` |
| `POST` | `/api/planning/goals` | Create a financial goal | Query: `user_id`; JSON body |
| `DELETE` | `/api/planning/goals/{goal_id}` | Delete a financial goal | Path: `goal_id`; Query: `user_id` |
| `GET` | `/api/planning/alerts` | Refresh and list upcoming maturity/expiry alerts | Query: `user_id`, `horizon_days` (default `90`) |
| `PATCH` | `/api/planning/alerts/{alert_id}` | Dismiss an in-app alert | Path: `alert_id`; Query: `user_id` |
| `GET` | `/api/planning/nominee-audit` | Informational nominee & succession completeness audit | Query: `user_id` |
| `GET` | `/api/reports/configs` | List saved custom report configurations | Query: `user_id` |
| `POST` | `/api/reports/configs` | Save a custom report configuration | Query: `user_id`; JSON: `{ "name", "sections", "filters" }` |
| `POST` | `/api/reports/generate` | Generate a structured multi-section personal wealth report | Query: `user_id`; JSON: `{ "sections": [...] }` |
| `POST` | `/api/reports/export` | Export selected wealth report sections as an Excel (`.xlsx`) workbook | Query: `user_id`; JSON: `{ "sections": [...] }` |


---

## 13. Forecasting, Stress Testing & Portfolio Health Score

| Method | Endpoint | Description | Parameters / Body |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/forecasting/simulate` | Shared Retirement, FI/FIRE, Coast FIRE, and Nominal vs. Real wealth projection | Query: `user_id`; JSON scenario parameters |
| `POST` | `/api/forecasting/stress-test` | Simultaneous equity, USD/INR FX, and debt shock stress test (includes `fx_warnings`) | Query: `user_id`; JSON shock parameters |
| `GET` | `/api/analytics/health-score` | Explainable component-level Portfolio Health Score with missing-data guards | Query: `user_id` |


---

## 14. Salary & Payslips

| Method | Endpoint | Description | Parameters / Body |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/users/{user_id}/salary/upload/preview` | Stage payslip PDFs and return parsed preview rows (with masked PAN/UAN/bank account/employee ID) | Path: `user_id`; Multipart form: `files[]` |
| `POST` | `/api/users/{user_id}/salary/upload/commit` | Commit reviewed payslip records and components into PostgreSQL | Path: `user_id`; JSON commit payload |
| `DELETE` | `/api/users/{user_id}/salary/upload/preview/{batch_id}` | Discard a staged salary upload batch | Path: `user_id`, `batch_id` |
| `GET` | `/api/users/{user_id}/salary/records` | List saved salary records for a user | Path: `user_id` |
| `GET` | `/api/users/{user_id}/salary/records/{record_id}` | Fetch detailed components and metadata for a salary record | Path: `user_id`, `record_id` |
| `DELETE` | `/api/users/{user_id}/salary/records/{record_id}` | Delete a salary record | Path: `user_id`, `record_id` |
| `POST` | `/api/users/{user_id}/salary/records/{record_id}/reprocess` | Reprocess a stored salary record with updated mappings | Path: `user_id`, `record_id` |
| `GET` | `/api/users/{user_id}/salary/analytics` | FY/monthly salary earnings, deductions, tax, and take-home analytics | Path: `user_id`; Query filters |
| `GET` | `/api/users/{user_id}/salary/reconciliation` | Reconcile payslip net pay against bank statement salary credits | Path: `user_id`; Query filters |
| `GET` | `/api/users/{user_id}/salary/rsu-reconciliation` | Reconcile payslip RSU/ESPP perquisites against US stock lots | Path: `user_id`; Query filters |
| `GET` | `/api/users/{user_id}/salary/insights` | Salary anomalies, YoY growth, and deduction insights | Path: `user_id`; Query filters |
| `POST` | `/api/users/{user_id}/salary/mappings` | Save custom salary component category mappings | Path: `user_id`; JSON mapping payload |
| `POST` | `/api/users/{user_id}/salary/anomalies/status` | Update salary anomaly review status | Path: `user_id`; JSON status payload |
| `GET` | `/api/users/{user_id}/salary/export` | Export salary records as CSV or Excel (`.xlsx`) | Path: `user_id`; Query: `format` (`csv` / `xlsx`) |
| `POST` | `/api/users/{user_id}/salary/backfill-epf` | Backfill employer PF contributions on salary records from EPF passbook data | Path: `user_id`; Query: `min_fy_start_year` |
