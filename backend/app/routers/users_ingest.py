import hashlib
import json
import logging
import re
import shutil
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel

logger = logging.getLogger(__name__)

from app.db import get_active_data_dir, get_connection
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

router = APIRouter()


@router.get("/api/health")
def health():
    return {"status": "ok"}


class CreateUserRequest(BaseModel):
    name: str
    email: Optional[str] = None


def _hashed_dest_path(dest_dir: Path, filename: str, file_hash: str) -> Path:
    """Build a collision-free hash-based path while preserving stem prefix and suffix for parsers."""
    safe_name = Path(filename).name
    p = Path(safe_name)
    short_hash = file_hash[:12]
    if p.stem.endswith(f"__{short_hash}"):
        return dest_dir / safe_name
    return dest_dir / f"{p.stem}__{short_hash}{p.suffix}"


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return s or "user"


def get_user_slug(user_id: int) -> str:
    conn = get_connection()
    try:
        user = conn.execute("SELECT id, name, slug FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        return user["slug"]
    finally:
        conn.close()


@router.get("/api/users")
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


@router.post("/api/users")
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
        (get_active_data_dir(DATA_DIR) / "users" / slug).mkdir(parents=True, exist_ok=True)
        row = conn.execute(
            "SELECT id, name, slug, email, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        return {"user": {**dict(row), "files_count": 0, "holdings_count": 0, "transactions_count": 0}}
    finally:
        conn.close()


@router.delete("/api/users/{user_id}")
def delete_user(user_id: int):
    conn = get_connection()
    try:
        row = conn.execute("SELECT id, slug FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="User not found")
        slug = row["slug"]
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
        conn.commit()
        user_dir = get_active_data_dir(DATA_DIR) / "users" / slug
        if user_dir.exists():
            shutil.rmtree(user_dir, ignore_errors=True)
        return {"deleted": user_id}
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
        except Exception as exc:
            logger.warning(
                "Expected parser %s failed on %s while validating platform %s: %s",
                expected_parser.platform_name,
                p.name,
                platform,
                exc,
            )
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


@router.post("/api/users/{user_id}/upload")
async def upload_user_statements(
    user_id: int,
    files: List[UploadFile] = File(...),
    platform: str = Form(default="Auto"),
    symbol_overrides: Optional[str] = Form(default=None),
):
    slug = get_user_slug(user_id)
    safe_platform = re.sub(r"[^a-zA-Z0-9_-]+", "_", platform.strip()) or "Auto"
    dest_dir = get_active_data_dir(DATA_DIR) / "users" / slug / safe_platform
    dest_dir.mkdir(parents=True, exist_ok=True)

    overrides_dict: Dict[str, str] = {}
    override_warnings: List[str] = []
    if symbol_overrides:
        try:
            parsed_ov = json.loads(symbol_overrides)
            if isinstance(parsed_ov, dict):
                overrides_dict = {str(k): str(v) for k, v in parsed_ov.items()}
            else:
                msg = "Ignored symbol_overrides: expected a JSON object mapping filenames to symbols."
                logger.warning(msg)
                override_warnings.append(msg)
        except Exception as exc:
            msg = f"Ignored invalid symbol_overrides JSON: {exc}"
            logger.warning(msg)
            override_warnings.append(msg)

    saved_paths: List[Tuple[Path, bool]] = []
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
        content = await up.read()
        file_hash = hashlib.sha256(content).hexdigest()
        target = _hashed_dest_path(dest_dir, fname, file_hash)
        existed_before = target.exists()
        if not existed_before:
            target.write_bytes(content)
        if fname in overrides_dict:
            overrides_dict[target.name] = overrides_dict[fname]
        saved_paths.append((target, existed_before))

    ingest_results = []
    for p, existed_before in saved_paths:
        try:
            mismatch = _validate_explicit_platform(p, platform)
            if mismatch is not None:
                if not existed_before:
                    p.unlink(missing_ok=True)
                ingest_results.append(mismatch)
                continue
            res = ingest_directory(explicit_files=[p], user_id=user_id, symbol_overrides=overrides_dict)
            if not existed_before and any(r.get("status") == "needs_input" for r in res):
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
        "warnings": override_warnings,
        "results": all_results,
    }


@router.post("/api/users/{user_id}/upload/preview")
async def preview_user_statements(
    user_id: int,
    files: List[UploadFile] = File(...),
    platform: str = Form(default="Auto"),
    symbol_overrides: Optional[str] = Form(default=None),
):
    """Stage uploaded files and return parsed rows for user review/editing before DB commit."""
    slug = get_user_slug(user_id)
    batch_id = uuid.uuid4().hex
    staging_dir = get_active_data_dir(DATA_DIR) / "users" / slug / "_staging" / batch_id
    staging_dir.mkdir(parents=True, exist_ok=True)

    overrides_dict: Dict[str, str] = {}
    override_warnings: List[str] = []
    if symbol_overrides:
        try:
            parsed_ov = json.loads(symbol_overrides)
            if isinstance(parsed_ov, dict):
                overrides_dict = {str(k): str(v) for k, v in parsed_ov.items()}
            else:
                msg = "Ignored symbol_overrides: expected a JSON object mapping filenames to symbols."
                logger.warning(msg)
                override_warnings.append(msg)
        except Exception as exc:
            msg = f"Ignored invalid symbol_overrides JSON: {exc}"
            logger.warning(msg)
            override_warnings.append(msg)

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
        "warnings": override_warnings,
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


@router.post("/api/users/{user_id}/upload/commit")
def commit_user_statements(user_id: int, req: UploadCommitRequest):
    """Commit user-reviewed (and optionally edited) parsed statements from staging into Postgres."""
    if not re.fullmatch(r"[a-fA-F0-9]{16,64}", req.batch_id):
        raise HTTPException(status_code=400, detail="Invalid batch_id")

    slug = get_user_slug(user_id)
    staging_dir = get_active_data_dir(DATA_DIR) / "users" / slug / "_staging" / req.batch_id
    if not staging_dir.exists():
        raise HTTPException(status_code=404, detail="Staging batch not found or already finalized")

    safe_platform = re.sub(r"[^a-zA-Z0-9_-]+", "_", req.platform.strip()) or "Auto"
    dest_dir = get_active_data_dir(DATA_DIR) / "users" / slug / safe_platform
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

            file_hash = _sha256(staged_path)
            dest_path = _hashed_dest_path(dest_dir, fname, file_hash)
            if not dest_path.exists():
                shutil.move(str(staged_path), str(dest_path))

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


@router.delete("/api/users/{user_id}/upload/preview/{batch_id}")
def discard_staged_statements(user_id: int, batch_id: str):
    """Discard a staged upload batch without importing anything."""
    if not re.fullmatch(r"[a-fA-F0-9]{16,64}", batch_id):
        raise HTTPException(status_code=400, detail="Invalid batch_id")
    slug = get_user_slug(user_id)
    staging_dir = get_active_data_dir(DATA_DIR) / "users" / slug / "_staging" / batch_id
    shutil.rmtree(staging_dir, ignore_errors=True)
    return {"discarded": True, "batch_id": batch_id}


@router.post("/api/ingest/sync")
def sync_all_files(
    user_id: int = Query(default=1),
    platform: str = Query(default="All"),
    asset_type: str = Query(default="All"),
    force: bool = Query(default=False),
):
    results = ingest_directory(force_reparse=force, platform=platform, asset_type=asset_type, user_id=user_id)
    imported_count = sum(1 for r in results if r.get("status") == "imported")
    error_count = sum(1 for r in results if r.get("status") == "error")
    return {
        "user_id": user_id,
        "platform": platform,
        "asset_type": asset_type,
        "force": force,
        "imported_files": imported_count,
        "error_files": error_count,
        "aborted_replace": bool(force and error_count > 0),
        "results": results,
    }
