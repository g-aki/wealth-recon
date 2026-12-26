from contextlib import asynccontextmanager
import json
import re
import shutil
import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel

from app.analytics import (
    get_cashflow_reconciliation,
    get_epf_summary,
    get_indian_capital_gains,
    get_us_realized_capital_gains,
    get_xirr_analysis,
)
from app.balance_sheet import (
    create_balance_sheet_item,
    delete_balance_sheet_item,
    get_balance_sheet_summary,
    get_registry_metadata,
    list_balance_sheet_items,
    update_balance_sheet_item,
)
from app.forecasting import (
    compute_portfolio_health_score,
    get_portfolio_stress_test,
    simulate_wealth_forecast,
)
from app.income_analytics import get_dividend_analytics, get_stock_comp_analytics
from app.intelligence import (
    compute_tax_harvesting_simulation,
    get_portfolio_overlap,
    get_rebalance_analysis,
    save_allocation_targets,
    upsert_fund_disclosures,
)
from app.planning import (
    create_goal,
    delete_goal,
    dismiss_alert,
    export_custom_report_xlsx,
    generate_custom_report,
    get_nominee_audit,
    list_goals_with_projections,
    list_report_configs,
    refresh_and_list_alerts,
    save_report_config,
)
from app.wealth_history import (
    capture_portfolio_snapshot,
    get_performance_attribution,
    get_wealth_history,
)
from app.epf.epf_eligibility_engine import evaluate_epf_eligibility
from app.fx_rates import ensure_fx_rates_seeded, get_fx_resolver, list_fx_rates, upsert_fx_rates
from app.compare import (
    compare_mf_sources,
    get_cdsl_cas_reconciliation,
    get_groww_stocks_audit,
    get_holding_horizon_analysis,
    get_linked_mf_transactions,
    get_paytm_mf_audit,
    get_paytm_reconciliation,
    get_statement_timeline_coverage,
)
from app.corporate_actions import (
    bulk_create_corporate_actions,
    compute_corporate_action_reconciliation,
    create_corporate_action,
    list_corporate_actions,
    update_corporate_action_status,
)
from app.data_quality import (
    list_data_quality_issues,
    run_data_quality_scan,
    update_data_quality_issue,
)
from app.db import get_connection, init_db
from app.foundation import (
    get_consolidated_summary,
    list_historical_prices,
    list_instruments,
    resolve_user_ids,
    sync_instruments_from_holdings,
    upsert_historical_prices,
)
from app.ingest import (
    DATA_DIR,
    _US_LOT_SNAPSHOT_TYPES,
    _load_existing_dedup_sets,
    _sha256,
    ingest_directory,
    persist_parsed_statement,
    preview_staged_file,
    reconcile_paytm_demat_cost_basis,
)
from app.parsers.base import ParsedStatement, detect_actual_parser, resolve_parser
from app.parsers.us_stocks_parser import _aggregate_lots_to_holdings, _lots_to_transactions
from app.salary.analytics import get_salary_analytics
from app.salary.insights import get_salary_insights, update_salary_anomaly_status
from app.salary.reconciliation import get_salary_bank_reconciliation
from app.salary.reports import export_salary_csv, export_salary_excel
from app.salary.rsu_reconciliation import get_salary_rsu_reconciliation
from app.salary.service import (
    backfill_employer_pf_from_epf,
    commit_approved_salary_files,
    delete_salary_record,
    get_salary_record_detail,
    list_salary_records,
    preview_staged_salary_file,
    reprocess_salary_record,
    save_component_mapping,
)

@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    ensure_fx_rates_seeded()
    ingest_directory()
    yield


app = FastAPI(title="Wealth Recon API", version="0.2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {"status": "ok"}


class CreateUserRequest(BaseModel):
    name: str
    email: Optional[str] = None


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return s or "user"


@app.get("/api/users")
def list_users():
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT
                u.id, u.name, u.slug, u.email, u.created_at,
                (SELECT COUNT(*) FROM source_files sf WHERE sf.user_id = u.id) AS files_count,
                (SELECT COUNT(*) FROM consolidated_holdings ch WHERE ch.user_id = u.id) AS holdings_count,
                (SELECT COUNT(*) FROM consolidated_transactions ct WHERE ct.user_id = u.id) AS transactions_count
            FROM users u
            ORDER BY u.id ASC
            """
        ).fetchall()
        return {"users": [dict(r) for r in rows]}
    finally:
        conn.close()


@app.post("/api/users")
def create_user(payload: CreateUserRequest):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="User name cannot be empty")
    base_slug = _slugify(name)
    conn = get_connection()
    try:
        existing_name = conn.execute(
            "SELECT id FROM users WHERE LOWER(name) = LOWER(?)", (name,)
        ).fetchone()
        if existing_name:
            raise HTTPException(status_code=409, detail=f"User '{name}' already exists")

        slug = base_slug
        idx = 2
        while conn.execute("SELECT 1 FROM users WHERE slug = ?", (slug,)).fetchone():
            slug = f"{base_slug}-{idx}"
            idx += 1

        cur = conn.execute(
            "INSERT INTO users (name, slug, email) VALUES (?, ?, ?)",
            (name, slug, payload.email.strip() if payload.email else None),
        )
        conn.commit()
        user_id = cur.lastrowid
        (DATA_DIR / "users" / slug).mkdir(parents=True, exist_ok=True)
        row = conn.execute(
            "SELECT id, name, slug, email, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        return {"user": {**dict(row), "files_count": 0, "holdings_count": 0, "transactions_count": 0}}
    finally:
        conn.close()


@app.delete("/api/users/{user_id}")
def delete_user(user_id: int):
    if user_id == 1:
        raise HTTPException(status_code=400, detail="Cannot delete primary default user")
    conn = get_connection()
    try:
        row = conn.execute("SELECT id, slug FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="User not found")
        slug = row["slug"]
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
        conn.commit()
        user_dir = DATA_DIR / "users" / slug
        if user_dir.exists():
            shutil.rmtree(user_dir, ignore_errors=True)
        return {"deleted": user_id}
    finally:
        conn.close()


def _get_user_slug(user_id: int) -> str:
    conn = get_connection()
    try:
        user = conn.execute("SELECT id, name, slug FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        return user["slug"]
    finally:
        conn.close()


def _validate_explicit_platform(p: Path, platform: str) -> Optional[Dict[str, Any]]:
    """Return an error dict if the user picked an explicit platform that does not match the file."""
    if platform.strip().lower() == "auto":
        return None
    expected_parser = resolve_parser(p)
    expected_count = 0
    if expected_parser is not None:
        try:
            ep = expected_parser.parse(p)
            expected_count = (
                len(ep.holdings)
                + len(ep.transactions)
                + len(ep.fund_ledger)
                + len(ep.us_lots)
                + len(ep.bank_transactions)
                + len(ep.epf_entries)
            )
        except Exception:
            expected_count = 0
    if expected_parser is None or expected_count == 0:
        detected = detect_actual_parser(
            p, exclude_platform=expected_parser.platform_name if expected_parser else None
        )
        if detected is not None:
            actual_parser, actual_parsed = detected
            return {
                "filename": p.name,
                "status": "error",
                "error": (
                    f"Incorrect file type selected: you chose '{platform}', but this file is "
                    f"'{actual_parser.platform_name}' ({actual_parsed.statement_type}). "
                    f"Please upload under '{actual_parser.platform_name}' or choose 'Auto-detect by Parser'."
                ),
                "selected_platform": platform,
                "detected_platform": actual_parser.platform_name,
                "detected_statement_type": actual_parsed.statement_type,
            }
    return None


@app.post("/api/users/{user_id}/upload")
async def upload_user_statements(
    user_id: int,
    files: List[UploadFile] = File(...),
    platform: str = Form(default="Auto"),
    symbol_overrides: Optional[str] = Form(default=None),
):
    slug = _get_user_slug(user_id)
    safe_platform = re.sub(r"[^a-zA-Z0-9_-]+", "_", platform.strip()) or "Auto"
    dest_dir = DATA_DIR / "users" / slug / safe_platform
    dest_dir.mkdir(parents=True, exist_ok=True)

    saved_paths: List[Path] = []
    skipped_results = []
    for up in files:
        fname = Path(up.filename or "upload").name
        if Path(fname).suffix.lower() not in {".xlsx", ".xls", ".pdf", ".csv", ".tsv", ".txt"}:
            skipped_results.append({
                "filename": fname,
                "status": "error",
                "error": "Unsupported file type (expected .xlsx, .xls, .pdf, .csv, .tsv, or .txt)",
            })
            continue
        target = dest_dir / fname
        content = await up.read()
        target.write_bytes(content)
        saved_paths.append(target)

    overrides_dict: Dict[str, str] = {}
    if symbol_overrides:
        try:
            parsed_ov = json.loads(symbol_overrides)
            if isinstance(parsed_ov, dict):
                overrides_dict = {str(k): str(v) for k, v in parsed_ov.items()}
        except Exception:
            pass

    ingest_results = []
    for p in saved_paths:
        try:
            mismatch = _validate_explicit_platform(p, platform)
            if mismatch is not None:
                p.unlink(missing_ok=True)
                ingest_results.append(mismatch)
                continue
            res = ingest_directory(explicit_files=[p], user_id=user_id, symbol_overrides=overrides_dict)
            if any(r.get("status") == "needs_input" for r in res):
                p.unlink(missing_ok=True)
            ingest_results.extend(res)
        except Exception as exc:
            ingest_results.append({
                "filename": p.name,
                "status": "error",
                "error": str(exc),
            })

    all_results = ingest_results + skipped_results
    imported_count = sum(1 for r in all_results if r.get("status") == "imported")
    return {
        "user_id": user_id,
        "uploaded": len(saved_paths),
        "imported_files": imported_count,
        "results": all_results,
    }


@app.post("/api/users/{user_id}/upload/preview")
async def preview_user_statements(
    user_id: int,
    files: List[UploadFile] = File(...),
    platform: str = Form(default="Auto"),
    symbol_overrides: Optional[str] = Form(default=None),
):
    """Stage uploaded files and return parsed rows for user review/editing before DB commit."""
    slug = _get_user_slug(user_id)
    batch_id = uuid.uuid4().hex
    staging_dir = DATA_DIR / "users" / slug / "_staging" / batch_id
    staging_dir.mkdir(parents=True, exist_ok=True)

    overrides_dict: Dict[str, str] = {}
    if symbol_overrides:
        try:
            parsed_ov = json.loads(symbol_overrides)
            if isinstance(parsed_ov, dict):
                overrides_dict = {str(k): str(v) for k, v in parsed_ov.items()}
        except Exception:
            pass

    preview_items: List[Dict[str, Any]] = []
    for up in files:
        fname = Path(up.filename or "upload").name
        if Path(fname).suffix.lower() not in {".xlsx", ".xls", ".pdf", ".csv", ".tsv", ".txt"}:
            preview_items.append({
                "filename": fname,
                "status": "error",
                "error": "Unsupported file type (expected .xlsx, .xls, .pdf, .csv, .tsv, or .txt)",
            })
            continue
        target = staging_dir / fname
        content = await up.read()
        target.write_bytes(content)

        try:
            mismatch = _validate_explicit_platform(target, platform)
            if mismatch is not None:
                target.unlink(missing_ok=True)
                preview_items.append(mismatch)
                continue
            item = preview_staged_file(
                target,
                user_id=user_id,
                symbol_override=overrides_dict.get(fname, ""),
            )
            preview_items.append(item)
        except Exception as exc:
            target.unlink(missing_ok=True)
            preview_items.append({
                "filename": fname,
                "status": "error",
                "error": str(exc),
            })

    return {
        "batch_id": batch_id,
        "user_id": user_id,
        "files": preview_items,
    }


class ApprovedFilePayload(BaseModel):
    filename: str
    statement_type: str
    period_start: Optional[str] = None
    period_end: Optional[str] = None
    holdings: List[Dict[str, Any]] = []
    transactions: List[Dict[str, Any]] = []
    fund_ledger: List[Dict[str, Any]] = []
    us_lots: List[Dict[str, Any]] = []
    bank_transactions: List[Dict[str, Any]] = []
    epf_entries: List[Dict[str, Any]] = []


class UploadCommitRequest(BaseModel):
    batch_id: str
    platform: str = "Auto"
    approved_files: List[ApprovedFilePayload]


@app.post("/api/users/{user_id}/upload/commit")
def commit_user_statements(user_id: int, req: UploadCommitRequest):
    """Commit user-reviewed (and optionally edited) parsed statements from staging into Postgres."""
    if not re.fullmatch(r"[a-fA-F0-9]{16,64}", req.batch_id):
        raise HTTPException(status_code=400, detail="Invalid batch_id")

    slug = _get_user_slug(user_id)
    staging_dir = DATA_DIR / "users" / slug / "_staging" / req.batch_id
    if not staging_dir.exists():
        raise HTTPException(status_code=404, detail="Staging batch not found or already finalized")

    safe_platform = re.sub(r"[^a-zA-Z0-9_-]+", "_", req.platform.strip()) or "Auto"
    dest_dir = DATA_DIR / "users" / slug / safe_platform
    dest_dir.mkdir(parents=True, exist_ok=True)

    conn = get_connection()
    results: List[Dict[str, Any]] = []
    try:
        existing_ledger_sigs, existing_order_keys = _load_existing_dedup_sets(conn, user_id)

        for af in req.approved_files:
            fname = Path(af.filename).name
            staged_path = staging_dir / fname
            if not staged_path.is_file():
                results.append({
                    "filename": fname,
                    "status": "error",
                    "error": "Staged file missing",
                })
                continue

            # Ensure no unresolved UNKNOWN_SYMBOL remains before commit
            has_unknown = any(
                item.get("symbol") == "UNKNOWN_SYMBOL"
                for coll in (af.transactions, af.holdings, af.us_lots)
                for item in coll
            )
            if has_unknown:
                results.append({
                    "filename": fname,
                    "status": "needs_input",
                    "missing_field": "symbol",
                    "error": "Please fill in the stock ticker symbol before approving.",
                })
                continue

            holdings = af.holdings
            transactions = af.transactions
            if af.statement_type in _US_LOT_SNAPSHOT_TYPES and af.us_lots:
                holdings = _aggregate_lots_to_holdings(af.us_lots)
                transactions = _lots_to_transactions(af.us_lots)

            parsed = ParsedStatement(
                statement_type=af.statement_type,
                holdings=holdings,
                transactions=transactions,
                fund_ledger=af.fund_ledger,
                us_lots=af.us_lots,
                bank_transactions=af.bank_transactions,
                epf_entries=af.epf_entries,
                period_start=af.period_start,
                period_end=af.period_end,
            )

            dest_path = dest_dir / fname
            shutil.move(str(staged_path), str(dest_path))
            file_hash = _sha256(dest_path)

            res = persist_parsed_statement(
                conn,
                user_id,
                dest_path,
                file_hash,
                parsed,
                existing_ledger_sigs,
                existing_order_keys,
            )
            results.append(res)

        reconcile_paytm_demat_cost_basis(conn, user_id=user_id)
    finally:
        conn.close()
        shutil.rmtree(staging_dir, ignore_errors=True)

    return {
        "user_id": user_id,
        "imported_files": sum(1 for r in results if r.get("status") == "imported"),
        "results": results,
    }


@app.delete("/api/users/{user_id}/upload/preview/{batch_id}")
def discard_staged_statements(user_id: int, batch_id: str):
    """Discard a staged upload batch without importing anything."""
    if not re.fullmatch(r"[a-fA-F0-9]{16,64}", batch_id):
        raise HTTPException(status_code=400, detail="Invalid batch_id")
    slug = _get_user_slug(user_id)
    staging_dir = DATA_DIR / "users" / slug / "_staging" / batch_id
    shutil.rmtree(staging_dir, ignore_errors=True)
    return {"discarded": True, "batch_id": batch_id}


@app.post("/api/ingest/sync")
def sync_all_files(
    user_id: int = Query(default=1),
    platform: str = Query(default="All"),
    asset_type: str = Query(default="All"),
    force: bool = Query(default=True),
):
    results = ingest_directory(force_reparse=force, platform=platform, asset_type=asset_type, user_id=user_id)
    imported_count = sum(1 for r in results if r["status"] == "imported")
    return {
        "user_id": user_id,
        "platform": platform,
        "asset_type": asset_type,
        "force": force,
        "imported_files": imported_count,
        "results": results,
    }


@app.get("/api/dashboard/summary")
def dashboard_summary(user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        # Primary consolidated holdings: all Groww holdings + Paytm Demat Equity/ETF + Zerodha
        holdings = conn.execute(
            """
            SELECT * FROM consolidated_holdings
            WHERE user_id = ?
              AND (
                source_system IN ('Groww', 'Zerodha')
                OR (source_system = 'Paytm_PDF' AND asset_class IN ('Equity', 'ETF'))
              )
            """,
            (user_id,),
        ).fetchall()
        tx_counts_by_source = {
            r["source_system"]: r["cnt"]
            for r in conn.execute(
                "SELECT source_system, COUNT(*) AS cnt FROM consolidated_transactions WHERE user_id = ? AND market = 'IN' GROUP BY source_system",
                (user_id,),
            ).fetchall()
        }
        groww_tx_count = tx_counts_by_source.get("Groww", 0)
        paytm_tx_count = (
            tx_counts_by_source.get("Paytm_PDF", 0)
            + tx_counts_by_source.get("Paytm_EQ", 0)
            + tx_counts_by_source.get("Paytm_ATS", 0)
        )
        cams_tx_count = tx_counts_by_source.get("CAMS_PDF", 0) + tx_counts_by_source.get("CAMS_XLS", 0)
        zerodha_tx_count = tx_counts_by_source.get("Zerodha", 0)
        total_tx_all_sources = sum(tx_counts_by_source.values())

        groww_direct_invested = Decimal("0")
        paytm_external_invested = Decimal("0")
        paytm_stocks_invested = Decimal("0")
        zerodha_invested = Decimal("0")
        groww_direct_count = 0
        paytm_external_count = 0
        paytm_stocks_value = Decimal("0")
        paytm_stocks_count = 0
        zerodha_value = Decimal("0")
        zerodha_count = 0

        groww_cash_row = conn.execute(
            "SELECT balance FROM broker_fund_ledger WHERE user_id = ? AND source_platform = 'Groww' ORDER BY transaction_date DESC, id ASC LIMIT 1",
            (user_id,),
        ).fetchone()
        paytm_cash_row = conn.execute(
            "SELECT balance FROM broker_fund_ledger WHERE user_id = ? AND source_platform = 'Paytm Money' ORDER BY transaction_date DESC, id DESC LIMIT 1",
            (user_id,),
        ).fetchone()
        groww_cash_balance = float(Decimal(groww_cash_row["balance"])) if groww_cash_row else 0.0
        paytm_cash_balance = float(Decimal(paytm_cash_row["balance"])) if paytm_cash_row else 0.0

        files = conn.execute(
            "SELECT id, filename, statement_type, file_hash, rows_parsed, imported_at FROM source_files WHERE user_id = ? ORDER BY id",
            (user_id,),
        ).fetchall()

        total_invested = Decimal("0")
        total_current = Decimal("0")
        total_pnl = Decimal("0")
        by_asset_class = {}

        for h in holdings:
            inv = Decimal(h["invested_value"])
            cur = Decimal(h["current_value"])
            pnl = Decimal(h["unrealized_pnl"])
            total_invested += inv
            total_current += cur
            total_pnl += pnl

            if h["source_system"] == "Zerodha":
                zerodha_invested += inv
                zerodha_value += cur
                zerodha_count += 1
            elif h["source_system"] == "Paytm_PDF":
                paytm_stocks_invested += inv
                paytm_stocks_value += cur
                paytm_stocks_count += 1
            elif h["source_platform"] == "External":
                paytm_external_invested += inv
                paytm_external_count += 1
            else:
                groww_direct_invested += inv
                groww_direct_count += 1

            ac = h["asset_class"]
            if ac not in by_asset_class:
                by_asset_class[ac] = {
                    "asset_class": ac,
                    "count": 0,
                    "invested_value": Decimal("0"),
                    "current_value": Decimal("0"),
                    "unrealized_pnl": Decimal("0"),
                }
            by_asset_class[ac]["count"] += 1
            by_asset_class[ac]["invested_value"] += inv
            by_asset_class[ac]["current_value"] += cur
            by_asset_class[ac]["unrealized_pnl"] += pnl

        pnl_pct = (
            (total_pnl / total_invested * Decimal("100")).quantize(Decimal("0.01"))
            if total_invested > 0
            else Decimal("0.00")
        )

        breakdown = []
        for ac, data in sorted(by_asset_class.items(), key=lambda x: x[1]["current_value"], reverse=True):
            inv = data["invested_value"]
            cur = data["current_value"]
            pnl = data["unrealized_pnl"]
            ac_pnl_pct = (pnl / inv * Decimal("100")).quantize(Decimal("0.01")) if inv > 0 else Decimal("0.00")
            alloc_pct = (
                (cur / total_current * Decimal("100")).quantize(Decimal("0.01"))
                if total_current > 0
                else Decimal("0.00")
            )
            breakdown.append(
                {
                    "asset_class": ac,
                    "holdings_count": data["count"],
                    "invested_value": float(inv.quantize(Decimal("0.01"))),
                    "current_value": float(cur.quantize(Decimal("0.01"))),
                    "unrealized_pnl": float(pnl.quantize(Decimal("0.01"))),
                    "pnl_pct": float(ac_pnl_pct),
                    "allocation_pct": float(alloc_pct),
                }
            )

        return {
            "kpis": {
                "total_invested": float(total_invested.quantize(Decimal("0.01"))),
                "groww_direct_invested": float(groww_direct_invested.quantize(Decimal("0.01"))),
                "paytm_external_invested": float(paytm_external_invested.quantize(Decimal("0.01"))),
                "paytm_stocks_invested": float(paytm_stocks_invested.quantize(Decimal("0.01"))),
                "zerodha_invested": float(zerodha_invested.quantize(Decimal("0.01"))),
                "zerodha_value": float(zerodha_value.quantize(Decimal("0.01"))),
                "zerodha_count": zerodha_count,
                "zerodha_tx_count": zerodha_tx_count,
                "groww_direct_count": groww_direct_count,
                "paytm_external_count": paytm_external_count,
                "current_value": float(total_current.quantize(Decimal("0.01"))),
                "paytm_stocks_value": float(paytm_stocks_value.quantize(Decimal("0.01"))),
                "paytm_stocks_count": paytm_stocks_count,
                "groww_cash_balance": groww_cash_balance,
                "paytm_cash_balance": paytm_cash_balance,
                "unrealized_pnl": float(total_pnl.quantize(Decimal("0.01"))),
                "pnl_pct": float(pnl_pct),
                "holdings_count": len(holdings),
                "transactions_count": groww_tx_count,
                "paytm_tx_count": paytm_tx_count,
                "cams_tx_count": cams_tx_count,
                "total_tx_all_sources": total_tx_all_sources,
            },
            "asset_allocation": breakdown,
            "source_files": [dict(f) for f in files],
        }
    finally:
        conn.close()


@app.get("/api/holdings")
def list_holdings(
    user_id: int = Query(default=1),
    user_ids: Optional[str] = Query(default=None),
    asset_class: Optional[str] = Query(default=None),
    source_system: Optional[str] = Query(default="Groww"),
    search: Optional[str] = Query(default=None),
):
    conn = get_connection()
    try:
        try:
            target_ids = resolve_user_ids(conn, user_id=user_id, user_ids=user_ids)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        placeholders = ",".join("?" for _ in target_ids)
        query = f"SELECT * FROM consolidated_holdings WHERE user_id IN ({placeholders}) AND market = 'IN'"
        params: list = list(target_ids)
        if source_system and source_system != "All":
            query += " AND source_system = ?"
            params.append(source_system)
        if asset_class and asset_class != "All":
            query += " AND asset_class = ?"
            params.append(asset_class)
        if search:
            query += " AND (LOWER(instrument_name) LIKE ? OR LOWER(COALESCE(isin, '')) LIKE ? OR LOWER(COALESCE(folio_no, '')) LIKE ?)"
            term = f"%{search.lower()}%"
            params.extend([term, term, term])
        query += " ORDER BY current_value DESC"
        rows = conn.execute(query, params).fetchall()
        return {"items": [dict(r) for r in rows]}
    finally:
        conn.close()


@app.get("/api/transactions")
def list_transactions(
    user_id: int = Query(default=1),
    user_ids: Optional[str] = Query(default=None),
    asset_class: Optional[str] = Query(default=None),
    source_system: Optional[str] = Query(default="Groww"),
    transaction_type: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
):
    conn = get_connection()
    try:
        try:
            target_ids = resolve_user_ids(conn, user_id=user_id, user_ids=user_ids)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        placeholders = ",".join("?" for _ in target_ids)
        query = f"SELECT * FROM consolidated_transactions WHERE user_id IN ({placeholders}) AND market = 'IN'"
        params: list = list(target_ids)
        if source_system and source_system != "All":
            query += " AND source_system = ?"
            params.append(source_system)
        if asset_class and asset_class != "All":
            query += " AND asset_class = ?"
            params.append(asset_class)
        if transaction_type and transaction_type != "All":
            query += " AND transaction_type = ?"
            params.append(transaction_type)
        if search:
            query += " AND (LOWER(instrument_name) LIKE ? OR LOWER(COALESCE(isin, '')) LIKE ? OR LOWER(COALESCE(symbol, '')) LIKE ?)"
            term = f"%{search.lower()}%"
            params.extend([term, term, term])
        query += " ORDER BY execution_date DESC, id DESC"
        rows = conn.execute(query, params).fetchall()
        return {"items": [dict(r) for r in rows]}
    finally:
        conn.close()


@app.get("/api/compare/mf")
def get_mf_comparison(user_id: int = Query(default=1)):
    return compare_mf_sources(user_id=user_id)


@app.get("/api/transactions/linked-mf")
def linked_mf_transactions(user_id: int = Query(default=1)):
    return get_linked_mf_transactions(user_id=user_id)


@app.get("/api/audit/timeline-coverage")
def timeline_coverage(user_id: int = Query(default=1)):
    return get_statement_timeline_coverage(user_id=user_id)


@app.get("/api/audit/paytm-reconciliation")
def paytm_reconciliation(user_id: int = Query(default=1)):
    return get_paytm_reconciliation(user_id=user_id)


@app.get("/api/audit/groww-stocks")
def groww_stocks_audit(user_id: int = Query(default=1)):
    return get_groww_stocks_audit(user_id=user_id)


@app.get("/api/audit/paytm-mf")
def paytm_mf_audit(user_id: int = Query(default=1)):
    return get_paytm_mf_audit(user_id=user_id)


@app.get("/api/analytics/holding-horizon")
def holding_horizon_analysis(user_id: int = Query(default=1)):
    return get_holding_horizon_analysis(user_id=user_id)


@app.get("/api/analytics/xirr")
def xirr_analysis(user_id: int = Query(default=1)):
    return get_xirr_analysis(user_id=user_id)


@app.get("/api/analytics/indian-capital-gains")
def indian_capital_gains(user_id: int = Query(default=1)):
    return get_indian_capital_gains(user_id=user_id)


@app.get("/api/audit/cashflow-reconciliation")
def cashflow_reconciliation(user_id: int = Query(default=1)):
    return get_cashflow_reconciliation(user_id=user_id)


@app.get("/api/audit/cdsl-cas")
def cdsl_cas_audit(user_id: int = Query(default=1), as_of_date: Optional[str] = Query(default=None)):
    return get_cdsl_cas_reconciliation(user_id=user_id, as_of_date=as_of_date)


class FxRatesUpsertRequest(BaseModel):
    currency: str = "USD"
    source: str = "SBI_TT"
    rates: List[Dict[str, Any]]


@app.get("/api/fx/rates")
def fx_rates_list(currency: str = Query(default="USD")):
    return {"currency": currency, "rates": list_fx_rates(currency=currency)}


@app.post("/api/fx/rates")
def fx_rates_upsert(req: FxRatesUpsertRequest):
    cnt = upsert_fx_rates(req.rates, currency=req.currency, source=req.source)
    return {"upserted": cnt, "currency": req.currency, "source": req.source}


@app.get("/api/us/portfolio")
def us_portfolio(
    user_id: int = Query(default=1),
    rate_type: str = Query(default="tt_buy"),
    default_fx_rate: float = Query(default=85.0),
):
    rt = "tt_sell" if rate_type == "tt_sell" else "tt_buy"
    fallback_dec = Decimal(str(default_fx_rate))
    fx = get_fx_resolver("USD")

    conn = get_connection()
    try:
        lots = conn.execute(
            """
            SELECT * FROM us_stock_lots
            WHERE user_id = ?
            ORDER BY acquired_date DESC, id DESC
            """,
            (user_id,),
        ).fetchall()

        total_inv = Decimal("0")
        total_cur = Decimal("0")
        total_pnl = Decimal("0")
        total_inv_inr = Decimal("0")
        total_cur_inr = Decimal("0")
        total_pnl_inr = Decimal("0")
        total_shares = Decimal("0")
        st_inv = Decimal("0")
        st_cur = Decimal("0")
        st_pnl = Decimal("0")
        st_inv_inr = Decimal("0")
        st_cur_inr = Decimal("0")
        lt_inv = Decimal("0")
        lt_cur = Decimal("0")
        lt_pnl = Decimal("0")
        lt_inv_inr = Decimal("0")
        lt_cur_inr = Decimal("0")

        today = date.today()
        cur_fx_rate, cur_fx_date, cur_fx_status = fx.resolve(today, rate_type=rt, default_rate=fallback_dec)
        try:
            cutoff_2yr = today.replace(year=today.year - 2)
        except ValueError:
            cutoff_2yr = date(today.year - 2, 2, 28)

        by_asset: dict = {}
        by_source: dict = {}
        positions_map: dict = {}
        out_lots: list = []

        for r in lots:
            qty = Decimal(str(r["quantity"]))
            inv = Decimal(str(r["cost_basis"]))
            cur = Decimal(str(r["market_value"]))
            pnl = Decimal(str(r["gain_loss"]))
            cur_price = Decimal(str(r["current_price"]))

            acq_raw = r["acquired_date"]
            acq_dt = acq_raw if isinstance(acq_raw, date) else date.fromisoformat(str(acq_raw)[:10])
            is_long_term = acq_dt <= cutoff_2yr
            india_hp = "Long Term" if is_long_term else "Short Term"

            # All acquisitions / cost basis always use SBI TT Buy rate (Rule 115 / Schedule FA)
            acq_fx_rate, acq_fx_date, acq_fx_status = fx.resolve(acq_dt, rate_type="tt_buy", default_rate=fallback_dec)
            inv_inr = (inv * acq_fx_rate).quantize(Decimal("0.01"))
            cur_inr = (cur * cur_fx_rate).quantize(Decimal("0.01"))
            pnl_inr = (cur_inr - inv_inr).quantize(Decimal("0.01"))

            lot_dict = dict(r)
            lot_dict["holding_period"] = india_hp
            lot_dict["acq_fx_rate"] = float(acq_fx_rate)
            lot_dict["acq_fx_date"] = acq_fx_date
            lot_dict["acq_fx_status"] = acq_fx_status
            lot_dict["cost_basis_inr"] = float(inv_inr)
            lot_dict["market_value_inr"] = float(cur_inr)
            lot_dict["gain_loss_inr"] = float(pnl_inr)
            out_lots.append(lot_dict)

            total_inv += inv
            total_cur += cur
            total_pnl += pnl
            total_inv_inr += inv_inr
            total_cur_inr += cur_inr
            total_pnl_inr += pnl_inr
            total_shares += qty

            if is_long_term:
                lt_inv += inv
                lt_cur += cur
                lt_pnl += pnl
                lt_inv_inr += inv_inr
                lt_cur_inr += cur_inr
            else:
                st_inv += inv
                st_cur += cur
                st_pnl += pnl
                st_inv_inr += inv_inr
                st_cur_inr += cur_inr

            ac = r["asset_class"]
            a_b = by_asset.setdefault(ac, {"asset_class": ac, "invested_usd": Decimal("0"), "current_usd": Decimal("0"), "pnl_usd": Decimal("0"), "invested_inr": Decimal("0"), "current_inr": Decimal("0"), "pnl_inr": Decimal("0"), "lots_count": 0})
            a_b["invested_usd"] += inv
            a_b["current_usd"] += cur
            a_b["pnl_usd"] += pnl
            a_b["invested_inr"] += inv_inr
            a_b["current_inr"] += cur_inr
            a_b["pnl_inr"] += pnl_inr
            a_b["lots_count"] += 1

            src = r["broker_platform"]
            s_b = by_source.setdefault(src, {"source": src, "invested_usd": Decimal("0"), "current_usd": Decimal("0"), "pnl_usd": Decimal("0"), "invested_inr": Decimal("0"), "current_inr": Decimal("0"), "pnl_inr": Decimal("0"), "lots_count": 0})
            s_b["invested_usd"] += inv
            s_b["current_usd"] += cur
            s_b["pnl_usd"] += pnl
            s_b["invested_inr"] += inv_inr
            s_b["current_inr"] += cur_inr
            s_b["pnl_inr"] += pnl_inr
            s_b["lots_count"] += 1

            pkey = (r["symbol"], r["asset_class"], r["broker_platform"])
            pos = positions_map.setdefault(
                pkey,
                {
                    "symbol": r["symbol"],
                    "instrument_name": r["instrument_name"],
                    "asset_class": r["asset_class"],
                    "broker_platform": r["broker_platform"],
                    "source_system": r["source_system"],
                    "quantity": Decimal("0"),
                    "cost_basis_usd": Decimal("0"),
                    "market_value_usd": Decimal("0"),
                    "gain_loss_usd": Decimal("0"),
                    "cost_basis_inr": Decimal("0"),
                    "market_value_inr": Decimal("0"),
                    "gain_loss_inr": Decimal("0"),
                    "current_price_usd": cur_price,
                    "latest_date": r["acquired_date"],
                    "lots_count": 0,
                    "st_value_usd": Decimal("0"),
                    "lt_value_usd": Decimal("0"),
                },
            )
            pos["quantity"] += qty
            pos["cost_basis_usd"] += inv
            pos["market_value_usd"] += cur
            pos["gain_loss_usd"] += pnl
            pos["cost_basis_inr"] += inv_inr
            pos["market_value_inr"] += cur_inr
            pos["gain_loss_inr"] += pnl_inr
            pos["lots_count"] += 1
            if is_long_term:
                pos["lt_value_usd"] += cur
            else:
                pos["st_value_usd"] += cur
            if str(r["acquired_date"]) >= str(pos["latest_date"]):
                pos["latest_date"] = r["acquired_date"]
                pos["current_price_usd"] = cur_price

        positions = []
        for p in positions_map.values():
            q = p["quantity"]
            cb = p["cost_basis_usd"]
            mv = p["market_value_usd"]
            gl = p["gain_loss_usd"]
            cb_inr = p["cost_basis_inr"]
            mv_inr = p["market_value_inr"]
            gl_inr = p["gain_loss_inr"]
            positions.append(
                {
                    "symbol": p["symbol"],
                    "instrument_name": p["instrument_name"],
                    "asset_class": p["asset_class"],
                    "broker_platform": p["broker_platform"],
                    "source_system": p["source_system"],
                    "quantity": float(q),
                    "avg_cost_usd": float((cb / q).quantize(Decimal("0.0001"))) if q > 0 else 0.0,
                    "current_price_usd": float(p["current_price_usd"]),
                    "cost_basis_usd": float(cb),
                    "market_value_usd": float(mv),
                    "gain_loss_usd": float(gl),
                    "gain_loss_pct": float(((gl / cb) * Decimal("100")).quantize(Decimal("0.01"))) if cb > 0 else 0.0,
                    "avg_cost_inr": float((cb_inr / q).quantize(Decimal("0.01"))) if q > 0 else 0.0,
                    "current_price_inr": float((p["current_price_usd"] * cur_fx_rate).quantize(Decimal("0.01"))),
                    "cost_basis_inr": float(cb_inr),
                    "market_value_inr": float(mv_inr),
                    "gain_loss_inr": float(gl_inr),
                    "lots_count": p["lots_count"],
                    "st_value_usd": float(p["st_value_usd"]),
                    "lt_value_usd": float(p["lt_value_usd"]),
                }
            )
        positions.sort(key=lambda x: x["market_value_usd"], reverse=True)

        asset_list = [
            {
                "asset_class": v["asset_class"],
                "invested_usd": float(v["invested_usd"]),
                "current_usd": float(v["current_usd"]),
                "pnl_usd": float(v["pnl_usd"]),
                "invested_inr": float(v["invested_inr"]),
                "current_inr": float(v["current_inr"]),
                "pnl_inr": float(v["pnl_inr"]),
                "pct_of_portfolio": float(((v["current_usd"] / total_cur) * Decimal("100")).quantize(Decimal("0.01"))) if total_cur > 0 else 0.0,
                "lots_count": v["lots_count"],
            }
            for v in by_asset.values()
        ]
        source_list = [
            {
                "source": v["source"],
                "invested_usd": float(v["invested_usd"]),
                "current_usd": float(v["current_usd"]),
                "pnl_usd": float(v["pnl_usd"]),
                "invested_inr": float(v["invested_inr"]),
                "current_inr": float(v["current_inr"]),
                "pnl_inr": float(v["pnl_inr"]),
                "pct_of_portfolio": float(((v["current_usd"] / total_cur) * Decimal("100")).quantize(Decimal("0.01"))) if total_cur > 0 else 0.0,
                "lots_count": v["lots_count"],
            }
            for v in by_source.values()
        ]

        div_rows = conn.execute(
            """
            SELECT id, source_system, symbol, instrument_name, transaction_type, gross_amount, execution_date
            FROM consolidated_transactions
            WHERE user_id = ? AND market = 'US' AND transaction_type IN ('DIVIDEND', 'TAX_WITHHOLDING')
            ORDER BY execution_date DESC, id DESC
            """,
            (user_id,),
        ).fetchall()

        div_gross_usd = Decimal("0")
        div_tax_usd = Decimal("0")
        div_gross_inr = Decimal("0")
        div_tax_inr = Decimal("0")
        div_count = 0
        div_tax_count = 0
        div_list = []

        for drow in div_rows:
            amt_usd = Decimal(str(drow["gross_amount"] or 0)).quantize(Decimal("0.01"))
            exec_raw = drow["execution_date"]
            exec_dt = exec_raw if isinstance(exec_raw, date) else date.fromisoformat(str(exec_raw)[:10])
            d_fx_rate, d_fx_date, d_fx_status = fx.resolve(exec_dt, rate_type="tt_buy", default_rate=fallback_dec)
            amt_inr = (amt_usd * d_fx_rate).quantize(Decimal("0.01"))

            if drow["transaction_type"] == "DIVIDEND":
                div_gross_usd += amt_usd
                div_gross_inr += amt_inr
                div_count += 1
            else:
                div_tax_usd += amt_usd
                div_tax_inr += amt_inr
                div_tax_count += 1

            div_list.append(
                {
                    "id": drow["id"],
                    "source_system": drow["source_system"],
                    "symbol": drow["symbol"] or "US_DIV",
                    "instrument_name": drow["instrument_name"],
                    "transaction_type": drow["transaction_type"],
                    "execution_date": exec_dt.isoformat(),
                    "amount_usd": float(amt_usd),
                    "fx_rate": float(d_fx_rate),
                    "fx_date": d_fx_date,
                    "fx_status": d_fx_status,
                    "amount_inr": float(amt_inr),
                }
            )

        return {
            "currency": "USD",
            "summary": {
                "total_invested_usd": float(total_inv),
                "current_value_usd": float(total_cur),
                "unrealized_pnl_usd": float(total_pnl),
                "pnl_pct": float(((total_pnl / total_inv) * Decimal("100")).quantize(Decimal("0.01"))) if total_inv > 0 else 0.0,
                "total_invested_inr": float(total_inv_inr),
                "current_value_inr": float(total_cur_inr),
                "unrealized_pnl_inr": float(total_pnl_inr),
                "pnl_pct_inr": float(((total_pnl_inr / total_inv_inr) * Decimal("100")).quantize(Decimal("0.01"))) if total_inv_inr > 0 else 0.0,
                "total_shares": float(total_shares),
                "positions_count": len(positions),
                "lots_count": len(lots),
                "st_invested_usd": float(st_inv),
                "st_current_usd": float(st_cur),
                "st_pnl_usd": float(st_pnl),
                "st_invested_inr": float(st_inv_inr),
                "st_current_inr": float(st_cur_inr),
                "st_pct": float(((st_cur / total_cur) * Decimal("100")).quantize(Decimal("0.01"))) if total_cur > 0 else 0.0,
                "lt_invested_usd": float(lt_inv),
                "lt_current_usd": float(lt_cur),
                "lt_pnl_usd": float(lt_pnl),
                "lt_invested_inr": float(lt_inv_inr),
                "lt_current_inr": float(lt_cur_inr),
                "lt_pct": float(((lt_cur / total_cur) * Decimal("100")).quantize(Decimal("0.01"))) if total_cur > 0 else 0.0,
                "cutoff_date": cutoff_2yr.isoformat(),
                "current_fx_rate": float(cur_fx_rate),
                "current_fx_date": cur_fx_date,
                "current_fx_status": cur_fx_status,
                "rate_type": rt,
            },
            "by_asset_class": asset_list,
            "by_source": source_list,
            "positions": positions,
            "lots": out_lots,
            "dividends_summary": {
                "gross_usd": float(div_gross_usd),
                "tax_withheld_usd": float(div_tax_usd),
                "net_usd": float(div_gross_usd - div_tax_usd),
                "gross_inr": float(div_gross_inr),
                "tax_withheld_inr": float(div_tax_inr),
                "net_inr": float(div_gross_inr - div_tax_inr),
                "count": div_count,
                "tax_count": div_tax_count,
            },
            "dividends": div_list,
            "realized_capital_gains": get_us_realized_capital_gains(
                conn, user_id, fx, fallback_dec, rate_type=rt
            ),
        }
    finally:
        conn.close()


@app.get("/api/epf/summary")
def epf_summary(user_id: int = Query(default=1)):
    return get_epf_summary(user_id=user_id)


class EpfEligibilityRequest(BaseModel):
    user_id: int = 1
    calculation_date: Optional[str] = None
    declarations: Dict[str, Any] = {}


@app.post("/api/epf/eligibility")
def epf_eligibility(req: EpfEligibilityRequest):
    summary = get_epf_summary(user_id=req.user_id)
    calc_dt = date.fromisoformat(req.calculation_date) if req.calculation_date else date.today()
    return evaluate_epf_eligibility(
        entries=summary.get("entries", []),
        as_of_date=calc_dt,
        member_declarations=req.declarations,
    )


@app.get("/api/epf/eligibility")
def epf_eligibility_get(user_id: int = Query(default=1), calculation_date: Optional[str] = Query(default=None)):
    summary = get_epf_summary(user_id=user_id)
    calc_dt = date.fromisoformat(calculation_date) if calculation_date else date.today()
    return evaluate_epf_eligibility(
        entries=summary.get("entries", []),
        as_of_date=calc_dt,
        member_declarations={},
    )


@app.get("/api/fund-ledger")
def get_fund_ledger(
    user_id: int = Query(default=1),
    source_platform: Optional[str] = Query(default=None),
    segment_type: Optional[str] = Query(default=None),
):
    conn = get_connection()
    try:
        base_query = "SELECT * FROM broker_fund_ledger WHERE user_id = ?"
        base_params: list = [user_id]
        if source_platform and source_platform != "All":
            base_query += " AND source_platform = ?"
            base_params.append(source_platform)
        all_rows = conn.execute(base_query + " ORDER BY transaction_date DESC, id ASC", base_params).fetchall()

        total_deposits = Decimal("0")
        total_withdrawals = Decimal("0")
        total_settlement_debits = Decimal("0")
        total_settlement_credits = Decimal("0")

        for r in all_rows:
            seg = (r["segment_type"] or "").upper()
            deb = Decimal(r["debit"])
            crd = Decimal(r["credit"])
            if "UPI" in seg or "DEPOSIT" in seg:
                total_deposits += crd
            elif "PAYOUT" in seg or "WITHDRAW" in seg:
                total_withdrawals += deb
            elif "SETTLEMENT" in seg:
                total_settlement_debits += deb
                total_settlement_credits += crd

        latest_balance = Decimal(all_rows[0]["balance"]) if all_rows else Decimal("0")

        query = base_query
        params = list(base_params)
        if segment_type and segment_type != "All":
            query += " AND segment_type = ?"
            params.append(segment_type)
        query += " ORDER BY transaction_date DESC, id ASC"
        filtered = [dict(r) for r in conn.execute(query, params).fetchall()]

        return {
            "summary": {
                "total_deposits": float(total_deposits.quantize(Decimal("0.01"))),
                "total_withdrawals": float(total_withdrawals.quantize(Decimal("0.01"))),
                "total_settlement_debits": float(total_settlement_debits.quantize(Decimal("0.01"))),
                "total_settlement_credits": float(total_settlement_credits.quantize(Decimal("0.01"))),
                "latest_balance": float(latest_balance.quantize(Decimal("0.01"))),
                "entries_count": len(all_rows),
            },
            "items": filtered,
        }
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Phase 1 Foundation: Instruments, Historical Prices & Consolidated Multi-User
# ---------------------------------------------------------------------------


class HistoricalPriceItem(BaseModel):
    instrument_id: int
    price_date: str
    close_price: float
    currency: str = "INR"
    source: str = "MANUAL"


class HistoricalPriceUpsertRequest(BaseModel):
    prices: List[HistoricalPriceItem]


@app.get("/api/instruments")
def get_instruments(
    search: Optional[str] = Query(default=None),
    asset_class: Optional[str] = Query(default=None),
    market: Optional[str] = Query(default=None),
):
    conn = get_connection()
    try:
        items = list_instruments(conn, search=search, asset_class=asset_class, market=market)
        return {"items": items}
    finally:
        conn.close()


@app.post("/api/instruments/sync")
def sync_instruments(
    user_id: int = Query(default=1),
    user_ids: Optional[str] = Query(default="all"),
):
    conn = get_connection()
    try:
        try:
            target_ids = resolve_user_ids(conn, user_id=user_id, user_ids=user_ids)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        upserted = sync_instruments_from_holdings(conn, target_ids)
        conn.commit()
        return {"synced": upserted, "user_ids": target_ids}
    finally:
        conn.close()


@app.get("/api/instruments/{instrument_id}/prices")
def get_instrument_prices(instrument_id: int):
    conn = get_connection()
    try:
        items = list_historical_prices(conn, instrument_id=instrument_id)
        return {"items": items}
    finally:
        conn.close()


@app.post("/api/prices")
def upsert_prices(req: HistoricalPriceUpsertRequest):
    conn = get_connection()
    try:
        count = upsert_historical_prices(conn, [p.model_dump() for p in req.prices])
        conn.commit()
        return {"upserted": count}
    finally:
        conn.close()


@app.get("/api/portfolio/consolidated")
def consolidated_portfolio(
    user_id: int = Query(default=1),
    user_ids: Optional[str] = Query(default="all"),
):
    conn = get_connection()
    try:
        try:
            target_ids = resolve_user_ids(conn, user_id=user_id, user_ids=user_ids)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return get_consolidated_summary(conn, target_ids)
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Phase 2 Data Integrity: Corporate Actions & Unified Data-Quality Engine
# ---------------------------------------------------------------------------


class CorporateActionCreateRequest(BaseModel):
    instrument_id: Optional[int] = None
    symbol: Optional[str] = None
    isin: Optional[str] = None
    instrument_name: str
    action_type: str
    ex_date: str
    record_date: Optional[str] = None
    ratio_numerator: float = 1.0
    ratio_denominator: float = 1.0
    new_symbol: Optional[str] = None
    new_isin: Optional[str] = None
    cash_component: float = 0.0
    status: str = "APPROVED"
    source: str = "MANUAL"
    notes: Optional[str] = None


class CorporateActionStatusRequest(BaseModel):
    status: str
    notes: Optional[str] = None


class DataQualityUpdateRequest(BaseModel):
    status: str
    resolution_notes: Optional[str] = None


@app.get("/api/corporate-actions")
def get_corporate_actions(
    user_id: int = Query(default=1),
    status: Optional[str] = Query(default=None),
):
    conn = get_connection()
    try:
        return {"items": list_corporate_actions(conn, user_id=user_id, status=status)}
    finally:
        conn.close()


@app.post("/api/corporate-actions")
def add_corporate_action(req: CorporateActionCreateRequest, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        try:
            row = create_corporate_action(conn, user_id=user_id, payload=req.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        conn.commit()
        return {"item": row}
    finally:
        conn.close()


class CorporateActionBulkRequest(BaseModel):
    actions: List[CorporateActionCreateRequest]


@app.post("/api/corporate-actions/bulk")
def add_corporate_actions_bulk(req: CorporateActionBulkRequest, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        try:
            rows = bulk_create_corporate_actions(conn, user_id=user_id, items=[a.model_dump() for a in req.actions])
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        conn.commit()
        return {"created": len(rows), "items": rows}
    finally:
        conn.close()


@app.patch("/api/corporate-actions/{action_id}")
def patch_corporate_action(
    action_id: int,
    req: CorporateActionStatusRequest,
    user_id: int = Query(default=1),
):
    conn = get_connection()
    try:
        try:
            row = update_corporate_action_status(conn, user_id=user_id, action_id=action_id, status=req.status, notes=req.notes)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if not row:
            raise HTTPException(status_code=404, detail="Corporate action not found")
        conn.commit()
        return {"item": row}
    finally:
        conn.close()


@app.get("/api/corporate-actions/reconciliation")
def corporate_actions_reconciliation(user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        return compute_corporate_action_reconciliation(conn, user_id=user_id)
    finally:
        conn.close()


@app.get("/api/data-quality/issues")
def get_data_quality_issues(
    user_id: int = Query(default=1),
    status: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
):
    conn = get_connection()
    try:
        return {"items": list_data_quality_issues(conn, user_id=user_id, status=status, severity=severity)}
    finally:
        conn.close()


@app.post("/api/data-quality/scan")
def trigger_data_quality_scan(user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        result = run_data_quality_scan(conn, user_id=user_id)
        conn.commit()
        return result
    finally:
        conn.close()


@app.patch("/api/data-quality/issues/{issue_id}")
def patch_data_quality_issue(
    issue_id: int,
    req: DataQualityUpdateRequest,
    user_id: int = Query(default=1),
):
    conn = get_connection()
    try:
        try:
            row = update_data_quality_issue(
                conn, user_id=user_id, issue_id=issue_id, status=req.status, resolution_notes=req.resolution_notes
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if not row:
            raise HTTPException(status_code=404, detail="Data-quality issue not found")
        conn.commit()
        return {"item": row}
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Phase 3: Balance Sheet, Dividends & Stock Compensation Analytics
# ---------------------------------------------------------------------------


class BalanceSheetItemCreateRequest(BaseModel):
    sub_type: str
    name: str
    institution: Optional[str] = None
    account_or_policy_no: Optional[str] = None
    currency: str = "INR"
    principal_or_cost: float = 0.0
    current_value: float = 0.0
    outstanding_balance: float = 0.0
    interest_rate: Optional[float] = None
    start_date: Optional[str] = None
    maturity_date: Optional[str] = None
    emi_amount: Optional[float] = None
    coverage_amount: Optional[float] = None
    nominee_name: Optional[str] = None
    ownership_pct: float = 100.0
    metadata_json: Optional[Dict[str, Any]] = None
    notes: Optional[str] = None


@app.get("/api/balance-sheet/registry")
def balance_sheet_registry():
    return {"items": get_registry_metadata()}


@app.get("/api/balance-sheet/items")
def balance_sheet_items_list(
    user_id: int = Query(default=1),
    category: Optional[str] = Query(default=None),
):
    conn = get_connection()
    try:
        return {"items": list_balance_sheet_items(conn, user_id=user_id, category=category)}
    finally:
        conn.close()


@app.post("/api/balance-sheet/items")
def balance_sheet_item_create(req: BalanceSheetItemCreateRequest, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        try:
            row = create_balance_sheet_item(conn, user_id=user_id, payload=req.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        conn.commit()
        return {"item": row}
    finally:
        conn.close()


@app.delete("/api/balance-sheet/items/{item_id}")
def balance_sheet_item_delete(item_id: int, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        deleted = delete_balance_sheet_item(conn, user_id=user_id, item_id=item_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Balance sheet item not found")
        conn.commit()
        return {"deleted": item_id}
    finally:
        conn.close()


@app.patch("/api/balance-sheet/items/{item_id}")
def balance_sheet_item_update(item_id: int, payload: Dict[str, Any], user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        row = update_balance_sheet_item(conn, user_id=user_id, item_id=item_id, payload=payload)
        if not row:
            raise HTTPException(status_code=404, detail="Balance sheet item not found")
        conn.commit()
        return {"item": row}
    finally:
        conn.close()


@app.get("/api/balance-sheet/summary")
def balance_sheet_summary(user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        return get_balance_sheet_summary(conn, user_id=user_id)
    finally:
        conn.close()


@app.get("/api/analytics/dividends")
def dividends_analytics(user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        return get_dividend_analytics(conn, user_id=user_id)
    finally:
        conn.close()


@app.get("/api/analytics/stock-comp")
def stock_comp_analytics(user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        return get_stock_comp_analytics(conn, user_id=user_id)
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Phase 4: Historical Net Worth & Performance Attribution
# ---------------------------------------------------------------------------


@app.get("/api/wealth/history")
def wealth_history(
    user_id: int = Query(default=1),
    months: int = Query(default=12, ge=3, le=240),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
):
    conn = get_connection()
    try:
        return get_wealth_history(conn, user_id=user_id, months=months, start_date=start_date, end_date=end_date)
    finally:
        conn.close()


@app.post("/api/wealth/snapshots/capture")
def wealth_snapshot_capture(
    user_id: int = Query(default=1),
    granularity: str = Query(default="MONTHLY"),
):
    conn = get_connection()
    try:
        try:
            row = capture_portfolio_snapshot(conn, user_id=user_id, granularity=granularity)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        conn.commit()
        return {"snapshot": row}
    finally:
        conn.close()


@app.get("/api/analytics/attribution")
def wealth_attribution(user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        return get_performance_attribution(conn, user_id=user_id)
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Phase 5: Portfolio Intelligence (Overlap, Tax Harvesting & Rebalancing)
# ---------------------------------------------------------------------------


class FundDisclosureItem(BaseModel):
    fund_name: str
    fund_isin: Optional[str] = None
    disclosure_date: str
    stock_name: str
    stock_isin: Optional[str] = None
    stock_symbol: Optional[str] = None
    sector: Optional[str] = None
    weight_pct: float


class FundDisclosureUploadRequest(BaseModel):
    disclosures: List[FundDisclosureItem]


class RebalanceTargetsRequest(BaseModel):
    targets: Dict[str, float]


@app.post("/api/intelligence/disclosures")
def upload_fund_disclosures(req: FundDisclosureUploadRequest, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        count = upsert_fund_disclosures(conn, user_id=user_id, items=[d.model_dump() for d in req.disclosures])
        conn.commit()
        return {"upserted": count}
    finally:
        conn.close()


@app.get("/api/intelligence/overlap")
def portfolio_overlap(user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        return get_portfolio_overlap(conn, user_id=user_id)
    finally:
        conn.close()


@app.get("/api/intelligence/tax-simulation")
def tax_simulation(user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        return compute_tax_harvesting_simulation(conn, user_id=user_id)
    finally:
        conn.close()


@app.get("/api/intelligence/rebalance")
def rebalance_plan(
    user_id: int = Query(default=1),
    mode: str = Query(default="FRESH_INVESTMENT"),
):
    conn = get_connection()
    try:
        try:
            return get_rebalance_analysis(conn, user_id=user_id, mode=mode)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    finally:
        conn.close()


@app.post("/api/intelligence/rebalance/targets")
def update_rebalance_targets(req: RebalanceTargetsRequest, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        try:
            saved = save_allocation_targets(conn, user_id=user_id, targets=req.targets)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        conn.commit()
        return {"targets": saved}
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Phase 6: Goals, Alerts, Nominee Audit & Custom Reports
# ---------------------------------------------------------------------------


class GoalCreateRequest(BaseModel):
    name: str
    category: str = "WEALTH"
    target_amount: float
    target_date: str
    allocated_corpus: float = 0.0
    monthly_contribution: float = 0.0
    annual_step_up_pct: float = 0.0
    expected_return_pct: float = 12.0
    inflation_pct: float = 6.0
    earmarked_bucket: Optional[str] = None
    notes: Optional[str] = None


class ReportConfigRequest(BaseModel):
    name: str
    sections: List[str]
    filters: Dict[str, Any] = {}


class ReportGenerateRequest(BaseModel):
    sections: List[str]


@app.get("/api/planning/goals")
def planning_goals_list(user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        return list_goals_with_projections(conn, user_id=user_id)
    finally:
        conn.close()


@app.post("/api/planning/goals")
def planning_goals_create(req: GoalCreateRequest, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        row = create_goal(conn, user_id=user_id, payload=req.model_dump())
        conn.commit()
        return {"item": row}
    finally:
        conn.close()


@app.delete("/api/planning/goals/{goal_id}")
def planning_goals_delete(goal_id: int, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        if not delete_goal(conn, user_id=user_id, goal_id=goal_id):
            raise HTTPException(status_code=404, detail="Goal not found")
        conn.commit()
        return {"deleted": goal_id}
    finally:
        conn.close()


@app.get("/api/planning/alerts")
def planning_alerts_list(user_id: int = Query(default=1), horizon_days: int = Query(default=90)):
    conn = get_connection()
    try:
        items = refresh_and_list_alerts(conn, user_id=user_id, horizon_days=horizon_days)
        conn.commit()
        return {"items": items}
    finally:
        conn.close()


@app.patch("/api/planning/alerts/{alert_id}")
def planning_alerts_dismiss(alert_id: int, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        row = dismiss_alert(conn, user_id=user_id, alert_id=alert_id)
        if not row:
            raise HTTPException(status_code=404, detail="Alert not found")
        conn.commit()
        return {"item": row}
    finally:
        conn.close()


@app.get("/api/planning/nominee-audit")
def planning_nominee_audit(user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        return get_nominee_audit(conn, user_id=user_id)
    finally:
        conn.close()


@app.get("/api/reports/configs")
def report_configs_list(user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        return {"items": list_report_configs(conn, user_id=user_id)}
    finally:
        conn.close()


@app.post("/api/reports/configs")
def report_configs_save(req: ReportConfigRequest, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        row = save_report_config(conn, user_id=user_id, name=req.name, sections=req.sections, filters=req.filters)
        conn.commit()
        return {"item": row}
    finally:
        conn.close()


@app.post("/api/reports/generate")
def report_generate(req: ReportGenerateRequest, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        return generate_custom_report(conn, user_id=user_id, sections=req.sections)
    finally:
        conn.close()


@app.post("/api/reports/export")
def report_export_xlsx(req: ReportGenerateRequest, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        xlsx_bytes = export_custom_report_xlsx(conn, user_id=user_id, sections=req.sections)
        return Response(
            content=xlsx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=wealth_recon_report.xlsx"},
        )
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Composable Forecasting, Stress Testing & Portfolio Health Score
# ---------------------------------------------------------------------------


class ForecastSimulateRequest(BaseModel):
    starting_corpus_inr: Optional[float] = None
    monthly_contribution_inr: float = 50000.0
    annual_step_up_pct: float = 5.0
    expected_return_pct: float = 11.0
    inflation_pct: float = 6.0
    current_age: int = 35
    retirement_age: int = 55
    life_expectancy: int = 85
    current_annual_expenses_inr: float = 1200000.0
    safe_withdrawal_rate_pct: float = 4.0


class StressTestRequest(BaseModel):
    equity_shock_pct: float = -30.0
    us_fx_shock_pct: float = -10.0
    debt_shock_pct: float = -5.0
    gold_shock_pct: float = 5.0
    concentrated_symbol: Optional[str] = None
    concentrated_shock_pct: float = 0.0


@app.post("/api/forecasting/simulate")
def forecasting_simulate(req: ForecastSimulateRequest, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        start_corpus = req.starting_corpus_inr
        if start_corpus is None:
            bs = get_balance_sheet_summary(conn, user_id=user_id)
            start_corpus = float((bs.get("totals") or {}).get("net_worth_inr") or 0.0)
        return simulate_wealth_forecast(
            starting_corpus_inr=start_corpus,
            monthly_contribution_inr=req.monthly_contribution_inr,
            annual_step_up_pct=req.annual_step_up_pct,
            expected_return_pct=req.expected_return_pct,
            inflation_pct=req.inflation_pct,
            current_age=req.current_age,
            retirement_age=req.retirement_age,
            life_expectancy=req.life_expectancy,
            current_annual_expenses_inr=req.current_annual_expenses_inr,
            safe_withdrawal_rate_pct=req.safe_withdrawal_rate_pct,
        )
    finally:
        conn.close()


@app.post("/api/forecasting/stress-test")
def forecasting_stress_test(req: StressTestRequest, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        return get_portfolio_stress_test(
            conn,
            user_id=user_id,
            equity_shock_pct=req.equity_shock_pct,
            us_fx_shock_pct=req.us_fx_shock_pct,
            debt_shock_pct=req.debt_shock_pct,
            gold_shock_pct=req.gold_shock_pct,
            concentrated_symbol=req.concentrated_symbol,
            concentrated_shock_pct=req.concentrated_shock_pct,
        )
    finally:
        conn.close()


@app.get("/api/analytics/health-score")
def analytics_health_score(user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        return compute_portfolio_health_score(conn, user_id=user_id)
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Salary Analysis Endpoints (Phases 4 & 5)
# ---------------------------------------------------------------------------


class SalaryCommitRequest(BaseModel):
    batch_id: str
    approved_files: List[Dict[str, Any]]


@app.post("/api/users/{user_id}/salary/upload/preview")
async def preview_salary_upload(user_id: int, files: List[UploadFile] = File(...)):
    slug = _get_user_slug(user_id)
    batch_id = uuid.uuid4().hex
    staging_dir = DATA_DIR / "users" / slug / "_staging" / batch_id
    staging_dir.mkdir(parents=True, exist_ok=True)

    conn = get_connection()
    try:
        items: List[Dict[str, Any]] = []
        for up in files:
            fname = Path(up.filename or "payslip.pdf").name
            if Path(fname).suffix.lower() != ".pdf":
                items.append({
                    "filename": fname,
                    "status": "UNSUPPORTED_FORMAT",
                    "issues": [{"rule_id": "SAL_FILE_TYPE", "severity": "HIGH", "title": "Unsupported file type", "description": "Expected a .pdf payslip file."}],
                })
                continue
            target = staging_dir / fname
            target.write_bytes(await up.read())
            try:
                items.extend(preview_staged_salary_file(conn, target, user_id=user_id))
            except Exception as exc:
                target.unlink(missing_ok=True)
                items.append({
                    "filename": fname,
                    "status": "REQUIRES_REVIEW",
                    "issues": [{"rule_id": "SAL_PARSE_ERROR", "severity": "HIGH", "title": "Parse error", "description": str(exc)}],
                })
        return {"batch_id": batch_id, "user_id": user_id, "files": items}
    finally:
        conn.close()


@app.post("/api/users/{user_id}/salary/upload/commit")
def commit_salary_upload(user_id: int, req: SalaryCommitRequest):
    if not re.fullmatch(r"[a-fA-F0-9]{16,64}", req.batch_id):
        raise HTTPException(status_code=400, detail="Invalid batch_id")
    slug = _get_user_slug(user_id)
    staging_dir = DATA_DIR / "users" / slug / "_staging" / req.batch_id
    if not staging_dir.exists():
        raise HTTPException(status_code=404, detail="Staging batch not found or expired")
    dest_dir = DATA_DIR / "users" / slug / "Salary"

    conn = get_connection()
    try:
        results = commit_approved_salary_files(
            conn,
            user_id=user_id,
            staging_dir=staging_dir,
            dest_dir=dest_dir,
            approved_items=req.approved_files,
        )
        conn.commit()
        shutil.rmtree(staging_dir, ignore_errors=True)
        return {"user_id": user_id, "results": results}
    finally:
        conn.close()


@app.delete("/api/users/{user_id}/salary/upload/preview/{batch_id}")
def discard_salary_preview(user_id: int, batch_id: str):
    if not re.fullmatch(r"[a-fA-F0-9]{16,64}", batch_id):
        raise HTTPException(status_code=400, detail="Invalid batch_id")
    slug = _get_user_slug(user_id)
    staging_dir = DATA_DIR / "users" / slug / "_staging" / batch_id
    shutil.rmtree(staging_dir, ignore_errors=True)
    return {"discarded": True}


@app.get("/api/users/{user_id}/salary/records")
def get_salary_records(user_id: int):
    conn = get_connection()
    try:
        return list_salary_records(conn, user_id=user_id)
    finally:
        conn.close()


@app.get("/api/users/{user_id}/salary/analytics")
def salary_analytics(
    user_id: int,
    employer_id: Optional[int] = Query(default=None),
    fy: Optional[str] = Query(default=None),
    year: Optional[int] = Query(default=None),
    start_period: Optional[str] = Query(default=None),
    end_period: Optional[str] = Query(default=None),
):
    conn = get_connection()
    try:
        return get_salary_analytics(
            conn,
            user_id=user_id,
            employer_id=employer_id,
            fy=fy,
            year=year,
            start_period=start_period,
            end_period=end_period,
        )
    finally:
        conn.close()


@app.get("/api/users/{user_id}/salary/reconciliation")
def salary_reconciliation(
    user_id: int,
    employer_id: Optional[int] = Query(default=None),
    fy: Optional[str] = Query(default=None),
    year: Optional[int] = Query(default=None),
    start_period: Optional[str] = Query(default=None),
    end_period: Optional[str] = Query(default=None),
):
    conn = get_connection()
    try:
        return get_salary_bank_reconciliation(
            conn,
            user_id=user_id,
            employer_id=employer_id,
            fy=fy,
            year=year,
            start_period=start_period,
            end_period=end_period,
        )
    finally:
        conn.close()


@app.get("/api/users/{user_id}/salary/rsu-reconciliation")
def salary_rsu_reconciliation(
    user_id: int,
    employer_id: Optional[int] = Query(default=None),
    fy: Optional[str] = Query(default=None),
    year: Optional[int] = Query(default=None),
    start_period: Optional[str] = Query(default=None),
    end_period: Optional[str] = Query(default=None),
):
    conn = get_connection()
    try:
        return get_salary_rsu_reconciliation(
            conn,
            user_id=user_id,
            employer_id=employer_id,
            fy=fy,
            year=year,
            start_period=start_period,
            end_period=end_period,
        )
    finally:
        conn.close()


@app.get("/api/users/{user_id}/salary/insights")
def salary_insights(
    user_id: int,
    employer_id: Optional[int] = Query(default=None),
    fy: Optional[str] = Query(default=None),
    year: Optional[int] = Query(default=None),
    start_period: Optional[str] = Query(default=None),
    end_period: Optional[str] = Query(default=None),
):
    conn = get_connection()
    try:
        return get_salary_insights(
            conn,
            user_id=user_id,
            employer_id=employer_id,
            fy=fy,
            year=year,
            start_period=start_period,
            end_period=end_period,
        )
    finally:
        conn.close()


class SalaryMappingRequest(BaseModel):
    original_label: str
    component_type: str
    normalized_name: str
    category: str
    is_non_cash_perq: bool = False


@app.post("/api/users/{user_id}/salary/mappings")
def create_salary_mapping(user_id: int, req: SalaryMappingRequest):
    conn = get_connection()
    try:
        res = save_component_mapping(
            conn,
            user_id=user_id,
            original_label=req.original_label,
            component_type=req.component_type,
            normalized_name=req.normalized_name,
            category=req.category,
            is_non_cash_perq=req.is_non_cash_perq,
        )
        conn.commit()
        return res
    finally:
        conn.close()


class SalaryAnomalyStatusRequest(BaseModel):
    issue_key: str
    rule_id: str
    severity: str = "MEDIUM"
    title: str
    description: str = ""
    status: str
    resolution_notes: Optional[str] = None


@app.post("/api/users/{user_id}/salary/anomalies/status")
def set_salary_anomaly_status(user_id: int, req: SalaryAnomalyStatusRequest):
    conn = get_connection()
    try:
        res = update_salary_anomaly_status(
            conn,
            user_id=user_id,
            issue_key=req.issue_key,
            rule_id=req.rule_id,
            severity=req.severity,
            title=req.title,
            description=req.description,
            status=req.status,
            resolution_notes=req.resolution_notes,
        )
        conn.commit()
        return res
    finally:
        conn.close()


@app.get("/api/users/{user_id}/salary/export")
def salary_export(
    user_id: int,
    format: str = Query(default="csv"),
    employer_id: Optional[int] = Query(default=None),
    fy: Optional[str] = Query(default=None),
):
    conn = get_connection()
    try:
        records = conn.execute(
            """
            SELECT r.*, e.employer_name
            FROM salary_records r
            JOIN salary_employers e ON e.id = r.employer_id
            WHERE r.user_id = ?
            ORDER BY r.payslip_year ASC, r.payslip_month ASC, r.id ASC
            """,
            (user_id,),
        ).fetchall()
        if format.lower() == "xlsx":
            components = conn.execute(
                "SELECT * FROM salary_components WHERE user_id = ? ORDER BY id ASC",
                (user_id,),
            ).fetchall()
            xlsx_bytes = export_salary_excel(records, components, employer_id=employer_id, fy=fy)
            return Response(
                content=xlsx_bytes,
                media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                headers={"Content-Disposition": 'attachment; filename="salary_report.xlsx"'},
            )
        csv_text = export_salary_csv(records, employer_id=employer_id, fy=fy)
        return Response(
            content=csv_text,
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="salary_report.csv"'},
        )
    finally:
        conn.close()


@app.get("/api/users/{user_id}/salary/records/{record_id}")
def get_salary_record(user_id: int, record_id: int):
    conn = get_connection()
    try:
        detail = get_salary_record_detail(conn, user_id=user_id, record_id=record_id)
        if not detail:
            raise HTTPException(status_code=404, detail="Salary record not found")
        return detail
    finally:
        conn.close()


@app.delete("/api/users/{user_id}/salary/records/{record_id}")
def remove_salary_record(user_id: int, record_id: int):
    conn = get_connection()
    try:
        deleted = delete_salary_record(conn, user_id=user_id, record_id=record_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Salary record not found")
        conn.commit()
        return {"deleted": True}
    finally:
        conn.close()


@app.post("/api/users/{user_id}/salary/records/{record_id}/reprocess")
def reprocess_salary(user_id: int, record_id: int):
    conn = get_connection()
    try:
        res = reprocess_salary_record(conn, user_id=user_id, record_id=record_id)
        if not res:
            raise HTTPException(status_code=404, detail="Salary record not found")
        conn.commit()
        return res
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    finally:
        conn.close()


@app.post("/api/users/{user_id}/salary/backfill-epf")
def backfill_salary_epf(user_id: int, min_fy_start_year: int = Query(default=2023)):
    conn = get_connection()
    try:
        res = backfill_employer_pf_from_epf(conn, user_id=user_id, min_fy_start_year=min_fy_start_year)
        conn.commit()
        return res
    finally:
        conn.close()
