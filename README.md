# SmartAuditor

**SmartAuditor** is a local-first, multi-broker portfolio consolidation and audit platform. It ingests raw statements from Indian brokers, depositories, US brokers, and Indian bank accounts into PostgreSQL and cross-verifies every unit, cash transfer, and holding across independent sources.

---

## What SmartAuditor Does

- **Consolidates Multi-Broker Portfolios (India INR + US USD):** Combines holdings and transactions from Groww, Paytm Money, Zerodha, CAMS/KFintech, CDSL CAS, Charles Schwab (including ESPP), and Fidelity (RSU/Stock Plan) without double-counting externally tracked funds.
- **Audits Holdings Against Independent Sources:**
  - **CDSL CAS Audit:** Cross-verifies broker-reported Equities, ETFs, Bonds/NCDs, Demat MFs, and CAMS/KFintech SoA Mutual Funds against official CDSL Consolidated Account Statements.
  - **Mutual Fund RTA Audit:** Compares Groww and Paytm Money MF units against CAMS/KFintech records (`MATCHED`, `UNIT_MISMATCH`, `ONLY_IN_GROWW`, `ONLY_IN_CAMS`).
  - **Equity FIFO Audit:** Reconciles Demat quantities and reported invested cost against FIFO order history (`Tradebook` + `ATS` + `Order History`).
- **Reconciles Bank Cashflows (3-Way Audit):**
  - Parses HDFC Bank, IDFC FIRST Bank, and SBI statements to track money leaving your bank (`TO_BROKER`), returning (`FROM_BROKER`), dividends, savings/NCD interest, and failed/reversed UPI debits (`SETTLED`).
  - Matches bank outflows against broker fund ledgers, direct UPI Mutual Fund orders (accounting for 0.005% RTA stamp duty), and IPO/Bond/NFO applications.
- **Detects Missing Statement Timelines:** Flags missing date ranges in equity tradebooks and missing Indian Financial Years (`Apr–Mar`) in bank statements.
- **Computes True Returns & Holding Horizons:**
  - **Newton-Raphson XIRR** across consolidated India, per-platform, per-holding, and US USD portfolios.
  - **Dynamic 365-Day Horizon Split** (Short-Term `< 1 Yr` vs. Long-Term `>= 1 Yr`).
  - **US Stock Lot & ESPP Analytics** with Calendar Year and Indian FY (`Apr–Mar`) purchase breakdowns.
- **Supports Multi-User Profiles & Export:** Isolated per-user file vaults and database records, with search, checkbox multi-select filters, and filtered RFC-4180 CSV export on every table.

---

## Supported Platforms & Formats

| Domain | Source / Platform | Supported Formats |
| --- | --- | --- |
| **Indian Brokers** | Groww (MF, Stocks/ETF/Bonds, Fund Ledger) | `.xlsx` |
| **Indian Brokers** | Paytm Money (MF, Demat, Tradebook, ATS, Fund Ledger) | `.pdf`, `.xlsx` |
| **Indian Brokers** | Zerodha (Console Holdings, EQ Tradebook) | `.xlsx` |
| **Depositories & RTAs** | CDSL CAS (Demat + CAMS & KFintech SoA MFs) | `.pdf` (encrypted supported via `.env`) |
| **Depositories & RTAs** | CAMS (CAS PDF, Valuation & Transaction `.xls`) | `.pdf`, `.xls` |
| **US Brokers (USD)** | Charles Schwab (Equity & ESPP Lots), Fidelity (RSU/SP Lots) | `.csv` |
| **Indian Banks** | HDFC Bank, IDFC FIRST Bank, State Bank of India (SBI) | `.csv`, `.tsv`, `.txt`, `.xls`, `.xlsx` |

---

## Project Structure

```text
SmartAuditor/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI REST API endpoints
│   │   ├── db.py                # PostgreSQL connection & schema init
│   │   ├── ingest.py            # SHA-256 idempotent ingestion pipeline
│   │   ├── compare.py           # MF, Equity FIFO, CDSL CAS, Timeline & Horizon audits
│   │   ├── analytics.py         # XIRR engine & 3-Way Bank Cashflow audit
│   │   └── parsers/             # Isolated BasePlatformParser implementations
│   ├── schema.sql               # PostgreSQL DDL
│   ├── requirements.txt         # Python dependencies
│   └── .env.example             # Environment template
├── frontend/
│   ├── src/
│   │   ├── App.tsx              # Navigation, user switcher, re-sync controls
│   │   ├── pages/               # Overview, Groww, Paytm, Zerodha, US Stocks, CAMS, Audit, Transactions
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
createdb smart_auditor_db
psql -d smart_auditor_db -f backend/schema.sql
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
