# Wealth Recon

**Local-first personal wealth consolidation and audit platform.** Ingest statements from Indian brokers, depositories, US brokers, Indian banks, EPF passbooks, and payslips into PostgreSQL — reconciling holdings, cashflows, taxes, and retirement transfers on `127.0.0.1` with zero cloud uploads.

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16%2B-4169E1?logo=postgresql&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=0f172a)
![License](https://img.shields.io/badge/License-MIT-green)

[Quick Start](#quick-start) · [Supported Formats](#supported-platforms--formats) · [Documentation](#documentation) · [Website](https://g-aki.github.io/wealth-recon/)

---

## What Wealth Recon Does

<p align="center">
  <img src="website/assets/images/dashboard-overview.svg" alt="Wealth Recon Overview Dashboard" width="92%" />
</p>

| | |
| --- | --- |
| **Unified Net Worth**<br/>India brokers (`Groww`, `Paytm Money`, `Zerodha`), US stocks (`Schwab`, `Fidelity`), **EPF**, and manual balance-sheet assets in one INR/USD view. | **Independent Audits**<br/>Cross-verifies holdings against **CDSL CAS** & **CAMS/KFintech** and matches **HDFC / IDFC / SBI** bank rows to ledgers (`SETTLED` reversals included). |
| **Safe Two-Step Imports**<br/>Preview → inline edit → atomic single-transaction commit with `422` row validation, balance checks, `row_fingerprint` dedup & snapshot guards. | **Tax, FIFO & XIRR**<br/>Shared corporate-action FIFO (`SPLIT`/`BONUS`), dated tax rules (`s.50AA`, 23 Jul 2024 split, `Rule 115`), fund classifier & XIRR with exclusions. |
| **EPF & Salary Intelligence**<br/>Multi-employer passbooks, **Interest & Transfer Audits**, Form 31/19/10C (**G.S.R. 326(E)**)/10D, payslip-to-bank & RSU/ESPP reconciliation. | **Local-First Privacy**<br/>Runs on `127.0.0.1` with zero telemetry, per-launch `X-Wealth-Recon-Token`, API-boundary masking (with reveal), and isolated **Demo DB mode**. |

<details>
<summary><b>Explore charts & workflows (Audits, EPF & Salary, Architecture)</b></summary>
<br/>

![3-Way Audit & Reconciliation](website/assets/images/audit-reconciliation.svg)
![EPF & Salary Analytics](website/assets/images/epf-salary-analytics.svg)
![System Architecture](website/assets/images/architecture-diagram.svg)

</details>

<details>
<summary><b>Technical deep dive (Tax Rules, EPF Rules, Deduplication & FX)</b></summary>
<br/>

#### Capital-Gains Tax Rules ([`tax_rules.py`](backend/app/tax_rules.py) & [`fund_classifier.py`](backend/app/fund_classifier.py))
| Asset Category | Holding Threshold | Pre-23 Jul 2024 | From 23 Jul 2024 | Notes |
| --- | --- | --- | --- | --- |
| **Listed Equity & Equity MF** | `> 12 months` | ST `15%` / LT `10%` (₹1L exempt) | ST `20%` / LT `12.5%` (₹1.25L exempt) | `s.112A` grandfathering helper (`31 Jan 2018` FMV) |
| **Debt MF** *(bought ≥ 1 Apr 2023)* | Always STCG | Slab (`s.50AA`) | Slab (`s.50AA`) | Pre-Apr-2023 debt MFs retain legacy LTCG (`> 36m` / `> 24m`) |
| **Gold ETF / Gold MF** | `> 12m` ETF / `> 24m` MF | `s.50AA` transitional *(to 31 Mar 2025)* | LT `12.5%` *(from 1 Apr 2025)* | Separated from equity in both tax & rebalancing |
| **Listed Bonds** | `> 12 months` | LT `10%` | LT `12.5%` | Unlisted bonds sold ≥ 23 Jul 2024 are always STCG |
| **Foreign / US Equity** | `> 24 months` | LT `20%` (no `s.112A`) | LT `12.5%` (no `s.112A`) | **Rule 115** prev. month-end FX date + ESPP FMV helper |

#### EPF & EPS Engine ([`backend/app/epf/`](backend/app/epf/))
- **EPS Form 10C (June 2024 `G.S.R. 326(E)`):** Month-wise **Table D** completed-months formula (allows `< 6` months service; e.g., 29 months at ₹15,000 → **₹36,000** vs legacy ₹29,850).
- **EPF Form 31 (reported `G.S.R. 525(E)`):** Standardized 12-month service & 25% minimum balance retention, housing withdrawal cap updated to **`5`**, and leap-day safe age-50/58 pension dates.
- **Identity & Legacy Repair:** Raw `uan`, `member_id`, and `particulars` stay server-side so transfer matching never double-counts; API responses mask all three. Repair legacy masked DB rows with `python -m app.epf.repair_masked_ids` (`--apply` after dry-run).

#### Shared FIFO, Deduplication, FX Warnings & Security
- **Shared corporate-action FIFO ([`fifo_engine.py`](backend/app/fifo_engine.py)):** Applies `APPROVED` `SPLIT` (proportional qty/cost, original date) and `BONUS` (NIL cost, `ex_date`) uniformly across Indian/US capital gains and holding horizons.
- **Import safety & dedup:** Atomic single-transaction commit, typed Pydantic `422` validation, bank/ledger running-balance checks, `SHA-256` file hash + `row_fingerprint` partial unique indexes (`0002_row_fingerprint.sql`), snapshot replacement with older-snapshot guard, and `UNKNOWN_SYMBOL` prompt for RSU CSVs.
- **FX transparency & local guards:** `FxWarningCollector` + `FxWarningBanner` flag any `DEFAULT_FALLBACK` or `NEAREST_FUTURE` USD/INR rate. Mutating `/api/` calls require `X-Wealth-Recon-Token` (`GET /api/bootstrap`), `TrustedHostMiddleware` enforces `localhost`/`127.0.0.1`, and `X-DB-Mode: demo` isolates synthetic data.

</details>

---

## Supported Platforms & Formats

| Domain | Source / Platform | Supported Formats |
| --- | --- | --- |
| **Indian Brokers** | Groww (MF, Stocks/ETF/Bonds, Fund Ledger) | `.xlsx` |
| **Indian Brokers** | Paytm Money (MF, Demat, Tradebook, ATS, Fund Ledger) | `.pdf`, `.xlsx` |
| **Indian Brokers** | Zerodha (Console Holdings, EQ Tradebook) | `.xlsx` |
| **Depositories & RTAs** | CDSL CAS (Demat + CAMS & KFintech SoA MFs) | `.pdf` (encrypted supported via `.env`) |
| **Depositories & RTAs** | CAMS (CAS PDF, Valuation & Transaction `.xls`) | `.pdf`, `.xls` |
| **Foreign Brokers (USD / INR)** | Charles Schwab (Equity & ESPP Lots), Fidelity (RSU Lots & Dividend/NRA Tax PDFs) | `.csv`, `.pdf` |
| **Indian Banks** | HDFC Bank, IDFC FIRST Bank, State Bank of India (SBI) | `.csv`, `.tsv`, `.txt`, `.xls`, `.xlsx` |
| **Retirement (EPF / EPS)** | EPFO Member Passbooks (Annual & Consolidated Multi-Year) | `.pdf`, `.xlsx`, `.xls`, `.csv` |
| **Salary & Payslips** | Multi-employer payslips (with masked PAN, UAN, Bank A/C & Emp ID) | `.pdf` |

---

## Project Structure

<details>
<summary><b>View repository layout</b> (full module map in <a href="docs/ARCHITECTURE.md">docs/ARCHITECTURE.md</a>)</summary>

```text
wealth-recon/
├── backend/
│   ├── app/             # FastAPI routers, analytics, FIFO, tax rules, EPF/salary engines & parsers
│   ├── migrations/      # Versioned SQL migrations (0001_baseline_schema, 0002_row_fingerprint)
│   ├── tests/           # Unit, API & real-PG integration tests (+ conftest live-DB guard)
│   └── schema.sql       # PostgreSQL DDL source of truth (25 tables)
├── frontend/
│   └── src/             # React 18 + TS pages, charts, apiToken/demoMode interceptors & Vitest tests
├── docs/                # INSTALLATION, ARCHITECTURE, DATABASE, API, PARSERS & LIMITATIONS
├── website/             # Static GitHub Pages docs & synthetic SVG diagrams
└── start.sh             # Local launcher (backend :8000 + frontend :5173)
```

</details>

> **Local-first notice:** Runs strictly on `127.0.0.1` with zero telemetry, a per-launch local API token, and API-boundary PII masking. It does not provide multi-user login passwords, TLS, or encryption at rest — see [Known Limitations & Security](docs/LIMITATIONS.md) before use.

---

## Quick Start

### 1. Prerequisites
- **Python 3.11+**
- **Node.js 18+**
- **PostgreSQL 16+**

### 2. Database Setup
```bash
createdb wealth_recon_db
psql -d wealth_recon_db -f backend/schema.sql
```

### 3. Backend Setup
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # Update PGUSER / CAS_PDF_PASSWORD if needed
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 4. Frontend Setup
```bash
cd frontend
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```

Open `http://127.0.0.1:5173`, click **Upload / Users** in the header to create a portfolio profile, and upload your broker, CAS, or bank statements (or choose **Auto-detect by Parser**).

### 5. Running Tests
```bash
# Backend unit & regression tests (conftest.py blocks accidental connections to wealth_recon_db)
backend/.venv/bin/pip install -r backend/requirements-dev.txt
backend/.venv/bin/pytest backend/tests/ -v

# Including real PostgreSQL integration tests against an isolated test DB
cd backend && TEST_DATABASE_URL="postgresql://localhost/wealth_recon_test" REQUIRE_PG_TESTS=1 .venv/bin/pytest tests/ -q

# Frontend tests & production build check
cd frontend && npm test && npm run build
```

---

## Documentation

| Doc | What's inside |
| --- | --- |
| [INSTALLATION.md](docs/INSTALLATION.md) | Cross-platform setup, `.env` variables, migrations, repair CLI & troubleshooting |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | System diagrams, full module layout, ingestion & reconciliation pipelines |
| [DATABASE.md](docs/DATABASE.md) | PostgreSQL 25-table schema, `row_fingerprint` dedup indexes & PII storage rules |
| [API.md](docs/API.md) | Complete REST API reference, auth header (`X-Wealth-Recon-Token`) & Demo DB mode |
| [PARSERS.md](docs/PARSERS.md) | Supported formats, parser warnings, normalization & adding a new parser |
| [LIMITATIONS.md](docs/LIMITATIONS.md) | Known calculation limits, format gaps & security/deployment boundaries |
| [Documentation Website](https://g-aki.github.io/wealth-recon/) | Public static GitHub Pages documentation site |

## License

[MIT](LICENSE)
