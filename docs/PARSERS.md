# Parsers & Document Ingestion

Wealth Recon uses isolated `BasePlatformParser` implementations in [backend/app/parsers/](../backend/app/parsers/) and salary parsers in [backend/app/parsers/salary/](../backend/app/parsers/salary/).

---

## 1. Supported Institutions & Formats

| Domain | Platform / Institution | Parser Module | Formats |
| --- | --- | --- | --- |
| **Indian Brokers** | Groww (MF, Stocks/ETF/Bonds, Fund Ledger) | `groww_xlsx.py` | `.xlsx` |
| **Indian Brokers** | Paytm Money (MF, Demat, Tradebook, ATS, Ledger) | `paytm_parser.py` | `.pdf`, `.xlsx` |
| **Indian Brokers** | Zerodha (Console Holdings, EQ Tradebook) | `zerodha_parser.py` | `.xlsx` |
| **Depositories & RTAs** | CDSL CAS (Demat + CAMS & KFintech SoA MFs) | `cdsl_cas_parser.py` | `.pdf` (encrypted supported) |
| **Depositories & RTAs** | CAMS (CAS PDF, Valuation & Transaction) | `cams_parser.py` | `.pdf`, `.xls` |
| **Foreign Brokers** | Charles Schwab (Equity & ESPP Lots), Fidelity (RSU Lots & Dividend/NRA Tax PDFs) | `us_stocks_parser.py` | `.csv`, `.pdf` |
| **Indian Banks** | HDFC Bank, IDFC FIRST Bank, State Bank of India (SBI) | `bank_parser.py` | `.csv`, `.tsv`, `.txt`, `.xls`, `.xlsx` |
| **Retirement (EPF)** | EPFO Member Passbooks (Annual & Consolidated) | `epf_parser.py` | `.pdf`, `.xlsx`, `.xls`, `.csv` |
| **Salary & Payslips** | Flipkart (`flipkart_v1.py`), Microsoft India (`microsoft_india.py`), VMware India (`vmware_india.py`) | `parsers/salary/` | `.pdf` |

---

## 2. Detection & Processing Workflow

1. **Resolution (`resolve_parser` in `parsers/base.py`):**
   - Matches parent folder name against `folder_names` + `supported_extensions`.
   - Falls back to `_auto_detect_platform(file_path)` filename heuristics (for `Auto/` uploads), then probes registered parsers supporting the file extension (`detect_actual_parser`).
2. **Two-Step Staged Ingestion (`routers/users_ingest.py`):**
   - `POST /api/users/{user_id}/upload/preview` writes files to `data/users/<slug>/_staging/<batch_id>/` and returns parsed `ParsedStatement` rows with masked PII.
   - `POST /api/users/{user_id}/upload/commit` validates typed Pydantic row models (`422`), restores raw EPF `member_id`/`uan`/`particulars` from the staged file, copies approved files to `data/users/<slug>/<platform>/`, inserts records inside a single atomic DB transaction (rolling back copied files and preserving `_staging/<batch_id>/` on any error), and removes `_staging/<batch_id>/` only after commit succeeds.
   - `DELETE /api/users/{user_id}/upload/preview/{batch_id}` explicitly discards staged files without importing.

---

## 3. Data Normalization & Validation

- **Unified Output:** All parsers return a `ParsedStatement` dataclass (`statement_type`, `holdings`, `transactions`, `fund_ledger`, `us_lots`, `bank_transactions`, `epf_entries`, `period_start`, `period_end`, `warnings`).
- **Parser Warnings:** Bank parsers report unreadable amounts and ambiguous/mixed `DD/MM` vs `MM/DD` dates in `warnings`, and preview runs `verify_running_balance()` across bank statements and broker fund ledgers. CAMS `.xls` recognizes `Systematic Investment`, `Switch-In`/`Switch-Out`, `Dividend/IDCW Reinvest`, `Additional Purchase`, and `SWP`, treating cancellations/reversals before `amount < 0` so reversed purchases are never classified as `SELL`.
- **PII Masking:** `backend/app/privacy.py` (`mask_pan`, `mask_identifier`, `mask_epf_particulars`, `mask_epf_entries_for_output`, `mask_balance_sheet_item_for_output`) masks PAN, UAN, EPF Member ID, embedded EPF `particulars` IDs, Bank A/C, Employee IDs, and balance-sheet `account_or_policy_no` strictly at the API boundary.
- **Ticker Validation:** Missing equity symbols are flagged as `UNKNOWN_SYMBOL` and must be resolved in the UI before `/upload/commit` succeeds. `UsRsuLotParser` always returns `UNKNOWN_SYMBOL` with a confirmation warning instead of guessing from filename stems.
- **Deduplication:** `source_files` enforces `UNIQUE (user_id, file_hash)` (SHA-256), and `0002_row_fingerprint.sql` enforces partial `UNIQUE (user_id, row_fingerprint)` across transactions, fund ledger, and bank tables. Updated US lot snapshots and Indian holdings snapshots (`cdsl_cas`, `cams_pdf_cas`, `cams_xls_holdings`) replace prior matching snapshots without overwriting newer snapshots with older ones.

---

## 4. Adding a New Parser

1. Create a module in `backend/app/parsers/` subclassing `BasePlatformParser` (`backend/app/parsers/base.py`).
2. Define `platform_name`, `folder_names`, and `supported_extensions`, and implement `parse(self, file_path: Path) -> ParsedStatement`.
3. Register the instance with `register_parser(...)` and import the module in `backend/app/parsers/__init__.py`.
4. Add synthetic, anonymized test fixtures (no real PII) under `backend/tests/`.

---

## 5. Regression Testing

Run the backend parser and API test suite using synthetic fixtures:

```bash
backend/.venv/bin/pytest backend/tests/ -v
```
