# Wealth Recon REST API Reference

Base URL (local dev): `http://127.0.0.1:8000`  
Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

All portfolio, holding, transaction, and audit endpoints accept `user_id` (query parameter, default `1`) for strict multi-user isolation.

---

## 1. Health & User Profiles

| Method | Endpoint | Description | Parameters / Body |
| --- | --- | --- | --- |
| `GET` | `/api/health` | Health check | — |
| `GET` | `/api/users` | List all portfolio users with file counts | — |
| `POST` | `/api/users` | Create a new user profile & storage folder | JSON: `{ "name": string, "email"?: string }` |
| `DELETE` | `/api/users/{user_id}` | Delete a non-primary user and their imported records | Path: `user_id` (`id != 1`) |

---

## 2. File Upload & Ingestion Sync

| Method | Endpoint | Description | Parameters / Body |
| --- | --- | --- | --- |
| `POST` | `/api/users/{user_id}/upload` | Upload `.xlsx`, `.xls`, `.pdf`, `.csv`, `.tsv`, `.txt` statements and parse immediately (prompts for ticker symbol if indeterminate) | Multipart form: `files[]`, `platform` (`Auto`, `Groww`, `Paytm Money`, `Zerodha`, `US Stocks`, `Bank Statement`, `CAMS`, `CDSL_CAS`, `EPF`), `symbol_overrides` (optional JSON) |
| `POST` | `/api/ingest/sync` | Re-sync statements from disk for a user | Query: `user_id`, `platform` (`All` or specific), `asset_type` (`All` or specific), `force_reparse` (`bool`) |

---

## 3. Portfolio, Holdings & Ledgers

| Method | Endpoint | Description | Query Parameters |
| --- | --- | --- | --- |
| `GET` | `/api/dashboard/summary` | Deduplicated India INR KPIs, asset & platform allocation, cash balances, and imported `source_files` | `user_id` |
| `GET` | `/api/holdings` | List holdings across all or filtered source systems | `user_id`, `source_system` (`All`, `Groww`, `Paytm_PDF`, `Zerodha`, `CAMS_PDF`, `CDSL_CAS`), `asset_class` (`All` or specific) |
| `GET` | `/api/transactions` | List normalized buy/sell/dividend transactions | `user_id`, `source_system`, `asset_class`, `search` |
| `GET` | `/api/transactions/linked-mf` | Cross-source linked MF events (deduplicating Groww, Paytm, CAMS PDF, CAMS XLS) | `user_id` |
| `GET` | `/api/fund-ledger` | Broker fund ledger entries (deposits, withdrawals, settlements) | `user_id`, `platform` (`All`, `Groww`, `Paytm Money`) |
| `GET` | `/api/us/portfolio` | Foreign Stocks summary, broker/symbol/asset allocation, tax lots, ESPP purchases, Fidelity dividends & NRA tax, and historical SBI TT Buy/Sell INR equivalents | `user_id`, `rate_type` (`tt_buy` / `tt_sell`), `default_fx_rate` |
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
| `GET` | `/api/analytics/holding-horizon` | Dynamic 365-day Short-Term (`< 1 Yr`) vs. Long-Term (`>= 1 Yr`) FIFO horizon breakdown across All, Groww, Paytm Money, and Zerodha | `user_id` |
| `GET` | `/api/analytics/xirr` | Newton-Raphson Cashflow XIRR for India INR (consolidated, per-platform, per-holding) and US USD portfolios | `user_id` |

---

## 6. EPF Passbooks & Withdrawal Eligibility

| Method | Endpoint | Description | Parameters / Body |
| --- | --- | --- | --- |
| `GET` | `/api/epf/summary` | Consolidated EPF corpus, employer & FY breakdowns, deduplicated ledger entries, transfer reconciliation audit, and missing FY coverage | Query: `user_id` |
| `GET` | `/api/epf/eligibility` | Evaluate EPF/EPS withdrawal, pension, and Section 192A tax eligibility using default passbook-derived inputs | Query: `user_id`, `calculation_date` (optional `YYYY-MM-DD`) |
| `POST` | `/api/epf/eligibility` | Evaluate Form 31, Form 19, Form 10C (Table D), Form 10D, and Section 192A tax eligibility with custom calculation date & member declarations | JSON: `{ "user_id": int, "calculation_date"?: string, "declarations": object }` |
