# Wealth Recon Architecture

Wealth Recon is a local-first, multi-user portfolio auditing and reconciliation platform designed to verify broker-reported holdings against independent depository, RTA, and bank records without leaking personal financial data.

---

## 1. High-Level System Architecture

```mermaid
flowchart TD
    UI["React + Vite + Tailwind UI<br/>Lazy-Loaded Pages, apiToken & demoMode Interceptors"] -->|"REST JSON /api/* (+ X-Wealth-Recon-Token)"| API["FastAPI App (main.py)<br/>TrustedHost, Local Token & DB-Mode Middleware, 6 APIRouters"]

    API -->|"/upload/preview, /upload/commit, /ingest/sync"| ING

    subgraph Ingestion["Pluggable Two-Step Ingestion Pipeline"]
        ING["ingest.py + privacy.py (PII Masking)"] --> REG["Parser Registry (parsers/base.py, parsers/salary/)"]
        REG --> P1["Indian Brokers: Groww, Paytm, Zerodha"]
        REG --> P2["Depositories and RTAs: CDSL CAS, CAMS"]
        REG --> P3["Foreign Stocks: Schwab, Fidelity"]
        REG --> P4["Banks, EPF, Salary: HDFC, IDFC, SBI, EPFO, Payslips"]
    end

    subgraph Storage["PostgreSQL (wealth_recon_db)"]
        DB[("25 Tables and Indexes in backend/schema.sql<br/>ThreadedConnectionPool and execute_batch")]
    end

    subgraph Engines["Audit, Analytics and Planning Engines"]
        E1["Cross-Source Reconciliation (compare.py)<br/>Groww vs CAMS | Paytm 3-Way | CDSL CAS | Timeline Gaps"]
        E2["Cashflow, Capital Gains and FX (fifo_engine.py, tax_rules.py, fund_classifier.py, analytics.py, fx_rates.py)<br/>3-Way Bank Audit | Corporate-Action FIFO | Dated Tax Rules | XIRR Exclusions | SBI TT & Rule 115"]
        E3["EPF and Salary (epf/, salary/)<br/>Form 31, 19, 10C, 10D | Sec 192A | Bank and RSU Recon"]
        E4["Net Worth, Intelligence and Planning<br/>balance_sheet.py | wealth_history.py | intelligence.py | planning.py | forecasting.py"]
    end

    ING -->|"SHA-256 Idempotent Batch Insert"| DB
    DB --> E1
    DB --> E2
    DB --> E3
    DB --> E4
    E1 --> API
    E2 --> API
    E3 --> API
    E4 --> API
```

---

## 2. Database Schema (`backend/schema.sql`)

All tables are scoped by `user_id` for strict multi-profile isolation and linked to `source_files` for `SHA-256` deduplication and clean re-syncing. For the complete 25-table schema, constraints, and index reference, see [DATABASE.md](DATABASE.md).

```mermaid
erDiagram
    users ||--o{ source_files : owns
    users ||--o{ consolidated_holdings : owns
    users ||--o{ consolidated_transactions : owns
    users ||--o{ broker_fund_ledger : owns
    users ||--o{ us_stock_lots : owns
    users ||--o{ bank_transactions : owns
    users ||--o{ epf_passbook_entries : owns

    source_files ||--o{ consolidated_holdings : imports
    source_files ||--o{ consolidated_transactions : imports
    source_files ||--o{ broker_fund_ledger : imports
    source_files ||--o{ us_stock_lots : imports
    source_files ||--o{ bank_transactions : imports
    source_files ||--o{ epf_passbook_entries : imports

    users {
        int id PK
        text name
        text slug UK
        text email
    }
    source_files {
        int id PK
        int user_id FK
        text filename
        text statement_type
        text file_hash
        int rows_parsed
        text period_start
        text period_end
    }
    consolidated_holdings {
        int id PK
        int user_id FK
        text source_system
        text asset_class
        text instrument_name
        text isin
        text folio_no
        numeric quantity
        numeric invested_value
        numeric current_value
        text market
        text currency
    }
    consolidated_transactions {
        int id PK
        int user_id FK
        text source_system
        text asset_class
        text transaction_type
        numeric quantity
        numeric gross_amount
        date execution_date
    }
    broker_fund_ledger {
        int id PK
        int user_id FK
        text source_platform
        date transaction_date
        numeric debit
        numeric credit
        numeric balance
        text segment_type
    }
    us_stock_lots {
        int id PK
        int user_id FK
        text broker_platform
        text symbol
        date acquired_date
        numeric quantity
        numeric cost_basis
        numeric market_value
    }
    bank_transactions {
        int id PK
        int user_id FK
        text bank_name
        date transaction_date
        text category
        text matched_platform
        numeric debit
        numeric credit
    }
    epf_passbook_entries {
        int id PK
        int user_id FK
        text uan
        text member_id
        text company_name
        text financial_year
        date transaction_date
        text tx_type
        numeric ee_deposit
        numeric er_deposit
        numeric eps_contribution
        numeric ee_withdrawal
        numeric er_withdrawal
    }
```

---

## 3. Pluggable Parser & Two-Step Ingestion Flow

1. **Isolation Contract:** Every parser subclasses `BasePlatformParser` (`backend/app/parsers/base.py`) and registers itself via `register_parser(...)`. Adding a new broker or bank requires zero changes to existing parsers.
2. **Parser Resolution (`resolve_parser`):**
   - **Folder Match:** Matches `file_path.parent.name` against each parser's `folder_names` + `supported_extensions`.
   - **Auto-Detect Fallback:** For files uploaded under `Auto/`, inspects filename signatures and falls back to probing parsers supporting the file extension.
3. **Staged Preview → Edit → Approve/Discard:** Interactive uploads stage files under `data/users/<slug>/_staging/<batch_id>/`, return parsed rows (with sensitive EPF `uan`/`member_id`/embedded `particulars` masked via `app/privacy.py`) and warnings (e.g., missing ticker symbols including RSU CSVs, bank unreadable/ambiguous-date warnings, balance discontinuities, older-snapshot notices, or superseded lot counts) via `/upload/preview`. `/upload/commit` validates rows via typed Pydantic models (`422`), restores raw EPF `member_id`/`uan`/`particulars` server-side, copies approved files and persists everything inside one atomic transaction (preserving `_staging/<batch_id>/` on any failure).
4. **Idempotent Re-Sync & Snapshot Replacement:** Each file's `SHA-256` hash is stored per `user_id` in `source_files`, and `0002_row_fingerprint.sql` adds nullable `row_fingerprint` partial unique indexes across `consolidated_transactions`, `broker_fund_ledger`, and `bank_transactions` so overlapping imports are deduplicated at the database level. Updated US lot snapshots (`us_schwab_lots`, `us_espp_purchases`, `us_rsu_lots`) and Indian holdings snapshots (`cdsl_cas`, `cams_pdf_cas`, `cams_xls_holdings`) replace prior matching snapshots without letting older snapshots overwrite newer ones; sold US symbols are dropped when quantity hits zero (or via `replace_account: true`).
5. **Database Pooling, Demo Mode & Migrations:** `db.py` manages a thread-safe `ThreadedConnectionPool` (with `execute_batch` bulk writes), supports isolated `X-DB-Mode: demo` routing when `DEMO_DB_ENABLED=1`, and applies `backend/schema.sql` followed by `apply_migrations()` (`0001_baseline_schema.sql`, `0002_row_fingerprint.sql`). `fx_rates.py` resolves historical SBI TT rates (including Rule 115 month-end dates) in $O(\log N)$ via `bisect_right` and collects `DEFAULT_FALLBACK` / `NEAREST_FUTURE` warnings via `FxWarningCollector`.

---

## 4. Audit & Reconciliation Pipelines

### A. 3-Way Bank ↔ Broker ↔ Holdings Cashflow Audit
```mermaid
flowchart LR
    B["Leg 1: Bank Statements<br/>(HDFC, IDFC FIRST, SBI)"] -->|"Pre-pass: Exact Ref or Reversal to SETTLED"| S["SETTLED<br/>(Excluded from Net Outflow)"]
    B -->|"Match Deposit/Withdrawal (+/- 3 days)"| L["Leg 2: Broker Fund Ledgers<br/>(Groww, Paytm Money)"]
    B -->|"Fallback: Direct UPI MF BUY/SELL"| O["Direct Orders<br/>(MF, IPO, Bond, NFO)"]
    L --> H["Leg 3: Active Holdings and Idle Cash"]
    O --> H
```

### B. CDSL CAS Depository Cross-Verification
- Compares the latest `CDSL_CAS` snapshot (Demat Equity/ETF/Bond/MF + CAMS/KFintech SoA Mutual Funds) against `Groww`, `Paytm_PDF`, and `Zerodha` holdings.
- Matches Demat positions by `(DP/Broker, ISIN)` (with scheme-token fallback for Demat MFs without ISINs) and SoA Mutual Funds by `(ISIN, normalized folio)` + scheme-token overlap, deduplicating externally tracked folios across brokers.

---

## 5. Frontend Architecture (`frontend/src/`)

- **Top-Level Navigation & Code Splitting (`components/PageNav.tsx`, `App.tsx`, `api/client.ts`, `hooks/usePortfolioData.ts`):** Lazy-loaded (`React.lazy` + `Suspense`) domain views (`Overview`, `Indian Brokers`, `Foreign Stocks`, `EPF`, `Salary`, `Balance Sheet`, `Wealth History`, `Intelligence`, `Planning`, `Forecasting`, `Audit`, `Transactions`) backed by a shared typed API client (`api/client.ts`) and `AbortController`-cancelled portfolio fetches, a persistent user-profile switcher, two-step review upload modal (`UserPortfolioModal.tsx`), scoped re-sync menu, and Light/Dark theme toggle (`localStorage: wealth_recon_theme` + `html[data-theme="light"]` in `index.css`). Heavy pages (`SalaryPage`, `UsStocksPage`, `AuditPage`) are decomposed into domain sub-components under `pages/salary/`, `pages/us_stocks/`, and `pages/audit/`.
- **Scalable Broker Hub (`pages/IndianBrokersHub.tsx`):** Driven by a declarative `BROKER_REGISTRY` (`All Brokers`, `Groww`, `Paytm Money`, `Zerodha`, `CAMS`, `CDSL CAS`) with dedicated sub-tabs (`Holdings & Overview`, `Yearly Purchases`, `Capital Gains (FIFO)`).
- **Tabbed Domain Views (`UsStocksPage.tsx`, `EpfPage.tsx`):**
  - `UsStocksPage.tsx`: `Overview & Allocation`, `Yearly Purchases`, `Holdings & Tax Lots`, `Capital Gains` (Unrealized + FIFO Realized in USD/INR), `Dividends & Tax`.
  - `EpfPage.tsx`: `Overview & Charts`, `Withdrawal Eligibility`, `Transfer Audit`, `Passbook Ledger`, `Interest Audit`.
- **Shared UI Primitives (`components/`):**
  - `ChartTooltip.tsx`: Theme-aware Recharts tooltip with `%` share, period totals, and shared Light/Dark grid/cursor constants.
  - `IndianYearlyPurchasesSection.tsx` & `IndianCapitalGainsSection.tsx` / `UsCapitalGainsSection.tsx`: Reusable FY/Calendar purchase analytics (Buys/Sells/Net) and FIFO STCG/LTCG views.
  - `TablePagination.tsx`: `usePagination(items, 25)`, `<TablePagination />` (`10 / 25 / 50 / 100 / 250` rows/page), and `<CollapseToggleButton />` (`Expand` / `Close`) across all listing tables.
  - `MultiSelectDropdown.tsx` & `ExportCsvButton.tsx`: Uniform checkbox filters and RFC-4180 filtered CSV export.
  - `AssetAllocationSection.tsx` & `HoldingHorizonCard.tsx`: Recharts visualizations with consistent `sky-600` active states and `tabular-nums` typography.
  - `EpfEligibilityPanel.tsx`: Interactive Form 31, Form 19, Form 10C, Form 10D, and Section 192A calculator with historical rule-date switching and member declaration overrides.
