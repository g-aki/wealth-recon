# Wealth Recon

**Wealth Recon** is a local-first personal wealth consolidation and audit platform. It ingests raw statements from Indian brokers, depositories, US brokers, Indian banks, and EPF accounts into PostgreSQL—reconciling every unit, cashflow, and retirement transfer across independent sources.

---

## What Wealth Recon Does

- **Unified Wealth Overview (India INR + Foreign Stocks + EPF):** Consolidates Indian investments (`Groww`, `Paytm Money`, `Zerodha`), Foreign equities & ESPP (`Charles Schwab`, `Fidelity`), and **EPF** into a single dashboard with combined Asset/Platform allocation (live **SBI TT Buy** FX conversion), a scalable **Indian Brokers Hub** (defaulting to **All Brokers**), and collapsible paginated tables.
- **Independent Holdings Audit:** Cross-verifies broker holdings against **CDSL CAS** (Demat + SoA MFs), **CAMS/KFintech** RTA records (across Groww & Paytm), and **FIFO** equity tradebooks without double-counting.
- **3-Way Bank Cashflow Reconciliation:** Matches **HDFC, IDFC FIRST, and SBI** bank transactions against broker fund ledgers, direct UPI MF/IPO orders, dividends, and reversed debits (`SETTLED`).
- **EPF Consolidation & Withdrawal Eligibility:** Merges multi-year, multi-employer EPFO passbooks, audits inter-employer PF transfers, and calculates **Form 31, Form 19, Form 10C, Form 10D**, and **Section 192A tax** eligibility using versioned regulatory rules.
- **Foreign Stocks, Dividends & SBI TT FX:** Tracks Schwab/Fidelity lots & ESPP, parses **Fidelity NetBenefits Dividend & NRA Withholding Tax PDFs** (with interactive ticker prompt when unspecified), converts cost basis/dividends using historical **SBI TT Buy** card rates, and computes India-tax **2-year** ST/LT horizons.
- **True Returns & Gap Detection:** Computes **Newton-Raphson XIRR**, dynamic **365-day** (India) ST/LT horizons, lot/FY breakdowns, and flags missing statement timelines (including a **Bank × Financial Year** coverage matrix) across brokers, banks, and EPF.
- **Multi-User, Themeable & Export Ready:** Isolated per-user vaults and PostgreSQL records, Light/Dark theme toggle, standardized tabular typography, expandable tables with pagination (`10/25/50/100/250`), checkbox multi-select filters, and CSV export on every table.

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

---

## Project Structure

```text
wealth-recon/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI REST API endpoints
│   │   ├── db.py                # PostgreSQL connection & schema init
│   │   ├── ingest.py            # SHA-256 idempotent ingestion pipeline
│   │   ├── compare.py           # MF, Equity FIFO, CDSL CAS, Timeline & Horizon audits
│   │   ├── analytics.py         # XIRR engine, 3-Way Bank audit & EPF transfer reconciliation
│   │   ├── fx_rates.py          # Historical SBI TT Buy / TT Sell USD-INR lookup engine
│   │   ├── epf/                 # Rule-based EPF/EPS withdrawal, pension & tax eligibility engine
│   │   └── parsers/             # Isolated BasePlatformParser implementations
│   ├── data/                    # Public reference datasets (e.g. SBI TT USD/INR CSV)
│   ├── schema.sql               # PostgreSQL DDL
│   ├── requirements.txt         # Python dependencies
│   └── .env.example             # Environment template
├── frontend/
│   ├── src/
│   │   ├── App.tsx              # Navigation, user switcher, re-sync controls
│   │   ├── pages/               # Wealth Overview, Indian Brokers Hub, Foreign Stocks, EPF, Audit, Transactions
│   │   └── components/          # Charts, multi-select filters, CSV export, upload modal
│   └── package.json
└── docs/
    ├── ARCHITECTURE.md          # System, ER & audit flow diagrams
    └── API.md                   # Complete REST API reference
```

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

---

## Documentation

- [Architecture & Data Flow](docs/ARCHITECTURE.md)
- [REST API Reference](docs/API.md)

## License

[MIT](LICENSE)
