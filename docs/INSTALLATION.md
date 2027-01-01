# Installation & Local Setup

Wealth Recon runs locally on `127.0.0.1` with a FastAPI backend, React frontend, and PostgreSQL database.

---

## 1. Prerequisites

- **Python 3.11+**
- **Node.js 18+** (with `npm`)
- **PostgreSQL 16+**

---

## 2. Database Configuration

Create the local database (`wealth_recon_db`) and apply [backend/schema.sql](../backend/schema.sql):

### macOS (Homebrew)
```bash
brew install postgresql@16 python node
brew services start postgresql@16
createdb wealth_recon_db
psql -d wealth_recon_db -f backend/schema.sql
```

### Linux (Ubuntu / Debian)
```bash
sudo apt update && sudo apt install -y postgresql python3-venv nodejs npm
sudo systemctl enable --now postgresql
sudo -u postgres createuser -s "$USER"
createdb wealth_recon_db
psql -d wealth_recon_db -f backend/schema.sql
```

### Windows (PowerShell)
```powershell
psql -U postgres -c "CREATE DATABASE wealth_recon_db;"
psql -U postgres -d wealth_recon_db -f backend\schema.sql
```

Verify PostgreSQL is accepting connections:
```bash
pg_isready
```

---

## 3. Environment Setup (`backend/.env`)

Copy [backend/.env.example](../backend/.env.example) to `backend/.env`:

```bash
cp backend/.env.example backend/.env
```

Variables read by [backend/app/db.py](../backend/app/db.py) and `cdsl_cas_parser.py`:

| Variable | Default | Purpose |
| --- | --- | --- |
| `PGHOST` | `localhost` | Local PostgreSQL host |
| `PGPORT` | `5432` | Local PostgreSQL port |
| `PGDATABASE` | `wealth_recon_db` | PostgreSQL database name |
| `PGUSER` | `postgres` (or `$USER`) | PostgreSQL role |
| `PGPASSWORD` | *(empty)* | PostgreSQL password |
| `DATABASE_URL` | *(optional)* | Full Postgres URI (overrides `PG*` vars if set) |
| `CAS_PDF_PASSWORD` | *(optional)* | Password for encrypted CDSL / CAMS CAS PDFs (usually uppercase PAN) |
| `API_AUTH_TOKEN` | *(auto-generated per launch)* | Optional fixed token for `X-Wealth-Recon-Token` header on mutating `/api/` calls |
| `REQUIRE_API_TOKEN` | `1` | Set to `0` only for local debugging without the token header |
| `VITE_API_AUTH_TOKEN` | *(optional)* | Forwarded by Vite `/api` proxy as `X-Wealth-Recon-Token` when set |
| `DEMO_DB_ENABLED` | `0` | Enable isolated Demo DB mode (`X-DB-Mode: demo`) |
| `DEMO_DATABASE_URL` | *(optional)* | Separate Postgres URI for Demo DB (never point at `wealth_recon_db`) |
| `TEST_DATABASE_URL` | *(optional)* | Isolated Postgres URI for running integration tests |
| `REQUIRE_PG_TESTS` | `0` | Set to `1` to fail instead of skipping real-PG integration tests |

---

## 4. Backend Startup

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate      # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

On startup (`app/main.py` lifespan), the backend runs `init_db()` (which applies `schema.sql` and pending migrations in `backend/migrations/`, including `0002_row_fingerprint.sql`), seeds historical SBI TT FX rates (`fx_rates.py`), and scans `data/` via `ingest_directory()`.

If upgrading an existing database created before raw EPF identifier preservation, run the dry-run-by-default repair CLI from `backend/`:

```bash
.venv/bin/python -m app.epf.repair_masked_ids          # read-only dry-run
.venv/bin/python -m app.epf.repair_masked_ids --apply  # commit verified repairs
```

---

## 5. Frontend Startup

In a second terminal:

```bash
cd frontend
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```

On macOS/Linux, you can alternatively run `./start.sh` from the repository root to load `backend/.env` and start both servers together.

---

## 6. First-Time Setup & Verification

1. Open `http://127.0.0.1:5173` in your browser.
2. Click **Upload / Users** in the header to create a local portfolio profile.
3. Upload statements (staged to `data/users/<slug>/_staging/<batch_id>/` for preview before committing to PostgreSQL).
4. Run the test suite to verify your local environment:

```bash
backend/.venv/bin/pip install -r backend/requirements-dev.txt
backend/.venv/bin/pytest backend/tests/ -v

# With real PostgreSQL integration tests (conftest.py blocks connections to wealth_recon_db)
cd backend && TEST_DATABASE_URL="postgresql://localhost/wealth_recon_test" REQUIRE_PG_TESTS=1 .venv/bin/pytest tests/ -q

cd frontend && npm test && npm run build
```

---

## 7. Common Installation Problems

- **Port `8000` or `5173` already in use:** Run `./start.sh` (which stops existing processes on those ports) or terminate the stale process before restarting.
- **PostgreSQL connection refused / auth failed:** Check `pg_isready`, verify `wealth_recon_db` exists, and confirm `PGUSER` / `PGPASSWORD` in `backend/.env`.
- **Encrypted CAS PDF fails to parse:** Set `CAS_PDF_PASSWORD` in `backend/.env` before uploading CDSL or CAMS CAS PDFs.
- **`ModuleNotFoundError` (`pdfplumber`, `xlrd`, etc.):** Ensure you activate `backend/.venv` or invoke `backend/.venv/bin/uvicorn` directly.
