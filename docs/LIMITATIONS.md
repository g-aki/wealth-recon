# Known Limitations

This document summarizes current operational, parser, calculation, and security boundaries verified against the Wealth Recon codebase.

---

## 1. Experimental Functionality

- **Additional Employer Payslip Templates:** Built-in salary parsers under `backend/app/parsers/salary/` target Flipkart, Microsoft India, and VMware India formats. Generic or new employer layouts may require a new parser or manual component mapping.
- **Corporate Actions Adjustments:** Approved `SPLIT`/`BONUS` corporate actions now run inside the shared FIFO engine (`backend/app/fifo_engine.py`) across Indian/US capital gains and holding-horizon views. However, there is no automated external corporate-action feed—actions must be entered and approved manually.

---

## 2. Unsupported Formats

- Brokers, depositories, banks, and payroll formats outside the registered parsers in [PARSERS.md](PARSERS.md) are not supported without adding a `BasePlatformParser` implementation.
- Upstream broker/bank PDF or Excel layout changes can break column/header matching until the corresponding parser is updated.

---

## 3. Known Calculation Limitations

- **No Live Market Price or Live FX Feed:** Foreign equity INR conversions use seeded historical SBI TT Buy/Sell rates in `backend/app/fx_rates.py` (`fx_rates` table). Portfolio valuations reflect prices from your latest ingested statements or manually recorded `historical_prices`.
- **No US Realized-Gain Parsing Yet:** Current US parsers import holdings lots and dividend/withholding PDFs, not `SELL` executions; US capital gains views reflect unrealized lots only.
- **Tax-Rule Fields Not Yet Persisted on Transactions:** `consolidated_transactions` does not yet store `fmv_2018_01_31` (s.112A grandfathering flags missing FMV) or `fmv_at_purchase` (ESPP step-up helper is ready when supplied). In addition, `forecasting.py` stress testing still treats all Indian holdings as `"Indian Equity"` even though rebalancing classifies Debt/Gold/Hybrid holdings via `fund_classifier.py`.
- **Deterministic Forecasting Only:** `backend/app/forecasting.py` computes deterministic growth projections and scenario stress tests; probabilistic Monte Carlo simulation is not yet implemented.
- **Unmatched Sell / Timeline Gaps:** FIFO capital gains and 3-way cashflow audits depend on complete historical statement uploads; missing quarters or prior-FY tradebooks are flagged as unmatched sells or timeline gaps rather than estimated.
- **Data-Quality `NOT_SCANNED` State:** Without a dedicated scan-history table, a completed scan that produces `0` rows in `data_quality_issues` still reports `NOT_SCANNED` until at least one issue row (including `RESOLVED`) exists.

---

## 4. Security & Deployment Restrictions

- **No Multi-User Login or TLS:** A per-launch local API token header (`X-Wealth-Recon-Token` via `GET /api/bootstrap`) blocks cross-site simple POSTs, and `TrustedHostMiddleware` restricts hosts to `localhost` / `127.0.0.1`. However, user profiles remain local workspaces without password login or TLS—never bind FastAPI (`8000`) or Vite (`5173`) to `0.0.0.0` or expose them to untrusted networks.
- **No Application-Level Encryption at Rest:** PostgreSQL tables (`wealth_recon_db`) and archived files under `data/users/` are stored unencrypted by the app; rely on OS full-disk encryption (FileVault, BitLocker, LUKS) and filesystem permissions.

---

## 5. Planned Direction

- Additional `BasePlatformParser` implementations for community-requested Indian/US brokers and banks.
- Deeper multi-FY tax-loss harvesting and rebalancing simulations building on `backend/app/intelligence.py`.
