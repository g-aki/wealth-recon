# Known Limitations

This document summarizes current operational, parser, calculation, and security boundaries verified against the Wealth Recon codebase.

---

## 1. Experimental Functionality

- **Additional Employer Payslip Templates:** Built-in salary parsers under `backend/app/parsers/salary/` target Flipkart, Microsoft India, and VMware India formats. Generic or new employer layouts may require a new parser or manual component mapping.
- **Corporate Actions Adjustments:** `backend/app/corporate_actions.py` supports tracking and reconciliation, but automated split/bonus adjustments across all brokers remain iterative and should be reviewed during upload preview.

---

## 2. Unsupported Formats

- Brokers, depositories, banks, and payroll formats outside the registered parsers in [PARSERS.md](PARSERS.md) are not supported without adding a `BasePlatformParser` implementation.
- Upstream broker/bank PDF or Excel layout changes can break column/header matching until the corresponding parser is updated.

---

## 3. Known Calculation Limitations

- **No Live Market Price or Live FX Feed:** Foreign equity INR conversions use seeded historical SBI TT Buy/Sell rates in `backend/app/fx_rates.py` (`fx_rates` table). Portfolio valuations reflect prices from your latest ingested statements or manually recorded `historical_prices`.
- **No US Realized-Gain Parsing Yet:** Current US parsers import holdings lots and dividend/withholding PDFs, not `SELL` executions; US capital gains views reflect unrealized lots only.
- **Deterministic Forecasting Only:** `backend/app/forecasting.py` computes deterministic growth projections and scenario stress tests; probabilistic Monte Carlo simulation is not yet implemented.
- **Unmatched Sell / Timeline Gaps:** FIFO capital gains and 3-way cashflow audits depend on complete historical statement uploads; missing quarters or prior-FY tradebooks are flagged as unmatched sells or timeline gaps rather than estimated.

---

## 4. Security & Deployment Restrictions

- **No Built-In User Authentication or TLS:** User profiles in PostgreSQL are local workspaces without password login or session tokens. Never bind FastAPI (`8000`) or Vite (`5173`) to `0.0.0.0` or expose them to untrusted networks.
- **No Application-Level Encryption at Rest:** PostgreSQL tables (`wealth_recon_db`) and archived files under `data/users/` are stored unencrypted by the app; rely on OS full-disk encryption (FileVault, BitLocker, LUKS) and filesystem permissions.

---

## 5. Planned Direction

- Additional `BasePlatformParser` implementations for community-requested Indian/US brokers and banks.
- Deeper multi-FY tax-loss harvesting and rebalancing simulations building on `backend/app/intelligence.py`.
