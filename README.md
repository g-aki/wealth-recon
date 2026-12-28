# Wealth Recon

**Wealth Recon** is a local-first personal wealth consolidation and audit platform. It ingests raw statements from Indian brokers, depositories, US brokers, Indian banks, and EPF accounts into PostgreSQL—reconciling every unit, cashflow, and retirement transfer across independent sources.

---

## What Wealth Recon Does

- **Unified Wealth Overview (India INR + Foreign Stocks + EPF):** Consolidates Indian investments (`Groww`, `Paytm Money`, `Zerodha`), Foreign equities & ESPP (`Charles Schwab`, `Fidelity`), and **EPF** into a single dashboard with combined Asset/Platform allocation (historical **SBI TT Buy** FX conversion), a scalable **Indian Brokers Hub** (`All Brokers`, `Groww`, `Paytm Money`, `Zerodha`, `CAMS`, `CDSL CAS`), and collapsible paginated tables.
- **Two-Step Upload & Review Flow:** Stages uploaded statements for **Parse & Review → Inline Edit → Approve or Discard** before writing to PostgreSQL, flags missing tickers (`UNKNOWN_SYMBOL`), and automatically replaces prior US lot snapshots (`us_schwab_lots`, `us_espp_purchases`, `us_rsu_lots`) on re-upload to prevent double-counting.
- **Independent Holdings & Capital Gains Audit:** Cross-verifies broker holdings against **CDSL CAS** (Demat + SoA MFs), **CAMS/KFintech** RTA records, and **FIFO** tradebooks—plus FY-wise **Year-Wise Purchases (Buy / Sell / Net)** and **Realized Capital Gains (STCG / LTCG)** across Indian brokers.
- **3-Way Bank Cashflow Reconciliation:** Matches **HDFC, IDFC FIRST, and SBI** bank transactions against broker fund ledgers, direct UPI MF/IPO orders, dividends, and reversed debits (`SETTLED`).
- **EPF Consolidation, Interest Audit & Withdrawal Eligibility:** Merges multi-year, multi-employer EPFO passbooks, audits inter-employer PF transfers, validates credited interest per FY against EPFO's monthly opening-balance formula (**Interest Audit**), calculates **Form 31, Form 19, Form 10C, Form 10D**, and **Section 192A tax** eligibility, and masks sensitive identifiers (`uan`, `member_id`) in API responses.
- **Salary & Payslip Analytics:** Parses multi-employer payslips (with masked PAN, UAN, bank account, and employee IDs), reconciles net pay against bank credits and RSU/ESPP perquisites against US stock lots, and detects payroll anomalies.
- **Foreign Stocks, Dividends & SBI TT FX:** Tracks Schwab/Fidelity lots & ESPP, computes **Unrealized Capital Gains** (India **2-year** ST/LT rule in USD & INR; US sale/realized-gain parsing is not yet supported), parses **Fidelity NetBenefits Dividend & NRA Withholding Tax PDFs**, and converts cost basis/dividends using historical **SBI TT Buy** card rates.
- **True Returns & Gap Detection:** Computes **Newton-Raphson XIRR**, dynamic **365-day** (India) ST/LT horizons, and flags missing statement timelines (including a **Bank × Financial Year** coverage matrix) across brokers, banks, and EPF.
- **Multi-User, Themeable & Export Ready:** Isolated per-user vaults and PostgreSQL records, Light/Dark theme toggle with theme-aware charts (`ChartTooltip`), standardized tabular typography, expandable tables with pagination (`10/25/50/100/250`), checkbox multi-select filters, and CSV export on every table.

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

```text
wealth-recon/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI app initialization, CORS & lifespan startup
│   │   ├── routers/                 # Modular APIRouter modules (users_ingest, portfolio, audit_analytics, us_epf, wealth_planning, salary)
│   │   ├── db.py                    # PostgreSQL ThreadedConnectionPool, batching & schema init
│   │   ├── foundation.py            # Canonical instruments & multi-user consolidated rollup
│   │   ├── privacy.py               # Shared PII masking helpers (PAN, UAN, Member ID, Bank A/C)
│   │   ├── ingest.py                # Staged preview, SHA-256 idempotent ingestion & US lot replacement
│   │   ├── compare.py               # MF, Equity FIFO, CDSL CAS, Timeline & Horizon audits
│   │   ├── analytics.py             # XIRR, Indian/US Capital Gains, 3-Way Bank audit, EPF Transfer & Interest audits
│   │   ├── income_analytics.py      # Dividend & stock compensation analytics
│   │   ├── balance_sheet.py         # Personal balance sheet & net worth tracking
│   │   ├── wealth_history.py        # Historical wealth snapshots & attribution
│   │   ├── intelligence.py          # Rebalancing, tax simulation, overlap & disclosures
│   │   ├── planning.py              # Financial planning & goal tracking
│   │   ├── forecasting.py           # Deterministic wealth forecasting & stress testing
│   │   ├── corporate_actions.py     # Corporate actions tracking & reconciliation
│   │   ├── data_quality.py          # Automated data-quality scanner & issue management
│   │   ├── fx_rates.py              # Binary-search historical SBI TT Buy / TT Sell USD-INR lookup
│   │   ├── epf/                     # Rule-based EPF/EPS withdrawal, pension & tax eligibility engine
│   │   ├── salary/                  # Payslip analytics, bank & RSU reconciliation, anomaly insights & exports
│   │   └── parsers/                 # Isolated BasePlatformParser implementations (brokers, banks, EPF, salary/)
│   ├── tests/                       # Unit, API & synthetic golden-fixture tests (fixtures/salary/)
│   ├── schema.sql                   # Consolidated PostgreSQL DDL (tables & indexes)
│   ├── requirements.txt             # Python runtime dependencies
│   ├── requirements-dev.txt         # Python test/dev dependencies
│   └── .env.example                 # Environment template
├── frontend/
│   ├── public/                      # Static assets (favicon.svg)
│   ├── src/
│   │   ├── App.tsx                  # Lazy-loaded route views, user switcher, theme toggle & re-sync controls
│   │   ├── api/                     # Shared typed REST API client & ApiError handling
│   │   ├── hooks/                   # Custom React hooks (usePortfolioData, useTheme)
│   │   ├── pages/                   # Domain pages & decomposed sub-views (audit/, salary/, us_stocks/)
│   │   ├── components/              # Theme-aware charts, Capital Gains, Yearly Purchases & Upload Review Modal
│   │   ├── utils/                   # CSV export & formatting helpers
│   │   └── types.ts                 # Shared TypeScript interfaces
│   ├── package.json
│   └── vitest.config.ts
├── docs/
│   ├── INSTALLATION.md              # Cross-platform setup, .env & troubleshooting
│   ├── ARCHITECTURE.md              # System, ER & audit flow diagrams
│   ├── DATABASE.md                  # PostgreSQL schema & table reference
│   ├── API.md                       # Complete REST API reference
│   ├── PARSERS.md                   # Supported formats, normalization & adding parsers
│   └── LIMITATIONS.md               # Experimental features, calculation & security boundaries
├── website/                         # Static GitHub Pages documentation site
├── start.sh                         # Convenience dev script (starts backend :8000 and frontend :5173)
├── GEMINI.md                        # Local privacy & PII protection rules
└── LICENSE                          # MIT License
```

> **Privacy & Security:** Wealth Recon runs strictly on `127.0.0.1` with zero external telemetry or cloud uploads, and masks PAN, UAN, EPF Member ID, Bank A/C, and Employee IDs via `backend/app/privacy.py`. It does **not** provide built-in user authentication or encryption at rest—rely on OS full-disk encryption and never expose ports `8000`/`5173`/`5432` to untrusted networks.

**Tech Stack:** Python 3.9+ (FastAPI, `pdfplumber`, `openpyxl`, `xlrd`, `psycopg2-binary`), PostgreSQL 16+ (25 tables), React 18 + TypeScript + Vite + Tailwind CSS + Recharts.

---

## Known Limitations

- **Single-machine local use only:** No built-in login, session auth, or TLS.
- **Format-specific parsers:** Employer payslips currently target Flipkart, Microsoft India, and VMware India; upstream broker/bank layout changes require parser updates.
- **No live price/FX feed:** Foreign equity conversions use seeded historical SBI TT Buy rates (`fx_rates.py`).

See [docs/LIMITATIONS.md](docs/LIMITATIONS.md) for full details.

---

## Quick Start

### 1. Prerequisites
- **Python 3.9+**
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
# Backend unit & regression tests
backend/.venv/bin/pip install -r backend/requirements-dev.txt
backend/.venv/bin/pytest backend/tests/ -v

# Frontend tests & production build check
cd frontend && npm test && npm run build
```

---

## Documentation

- [Installation & Setup Guide](docs/INSTALLATION.md)
- [Architecture & Data Flow](docs/ARCHITECTURE.md)
- [Database Schema & Tables](docs/DATABASE.md)
- [REST API Reference](docs/API.md)
- [Parsers & Supported Formats](docs/PARSERS.md)
- [Known Limitations](docs/LIMITATIONS.md)
- [Public Documentation Website](https://g-aki.github.io/wealth-recon/)

## License

[MIT](LICENSE)
