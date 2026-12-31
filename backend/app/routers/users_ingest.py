from datetime import date
from decimal import Decimal, InvalidOperation
import hashlib
import json
import logging
import re
import shutil
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, ConfigDict, field_validator

logger = logging.getLogger(__name__)

from app.db import get_active_data_dir, get_connection
from app.ingest import (
    DATA_DIR,
    _US_LOT_SNAPSHOT_TYPES,
    _load_existing_dedup_sets,
    _parse_any_file,
    _sha256,
    ingest_directory,
    persist_parsed_statement,
    preview_staged_file,
    reconcile_paytm_demat_cost_basis,
    restore_raw_epf_identifiers,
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


_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _parse_iso_date(val: Any, required: bool = True) -> Optional[str]:
    if val is None or str(val).strip() == "":
        if required:
            raise ValueError("Date is required (expected YYYY-MM-DD)")
        return None
    s = str(val).strip()
    if not _ISO_DATE_RE.fullmatch(s):
        raise ValueError(f"Invalid date format {val!r}; expected YYYY-MM-DD")
    try:
        date.fromisoformat(s)
    except ValueError as exc:
        raise ValueError(f"Invalid calendar date {val!r}") from exc
    return s


def _parse_decimal_str(val: Any, required: bool = True) -> Optional[str]:
    if val is None or (isinstance(val, str) and val.strip() == ""):
        if required:
            raise ValueError("Numeric value is required")
        return None
    raw = val.strip().replace(",", "") if isinstance(val, str) else val
    if isinstance(raw, bool):
        raise ValueError(f"Invalid numeric value {val!r}")
    try:
        dec = Decimal(str(raw))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid numeric value {val!r}") from exc
    if not dec.is_finite():
        raise ValueError(f"Numeric value must be finite: {val!r}")
    return str(dec)


def _require_non_empty(val: Any, label: str) -> str:
    s = str(val or "").strip()
    if not s:
        raise ValueError(f"{label} must not be empty")
    return s


class _CommitRowBase(BaseModel):
    model_config = ConfigDict(extra="ignore")


class HoldingRow(_CommitRowBase):
    source_system: str = "Groww"
    asset_class: str
    instrument_name: str
    isin: Optional[str] = None
    symbol: Optional[str] = None
    amc_or_exchange: Optional[str] = None
    category: Optional[str] = None
    sub_category: Optional[str] = None
    folio_no: Optional[str] = None
    source_platform: str
    quantity: str
    avg_buy_price: Optional[str] = None
    invested_value: str
    current_price: Optional[str] = None
    current_value: str
    unrealized_pnl: str
    xirr_pct: Optional[str] = None
    as_of_date: Optional[str] = None
    market: str = "IN"
    currency: str = "INR"

    @field_validator("asset_class", "instrument_name", "source_platform")
    @classmethod
    def _check_non_empty(cls, v: str) -> str:
        return _require_non_empty(v, "Field")

    @field_validator("quantity", "invested_value", "current_value", "unrealized_pnl", mode="before")
    @classmethod
    def _check_req_dec(cls, v: Any) -> str:
        return _parse_decimal_str(v, required=True)  # type: ignore[return-value]

    @field_validator("avg_buy_price", "current_price", "xirr_pct", mode="before")
    @classmethod
    def _check_opt_dec(cls, v: Any) -> Optional[str]:
        return _parse_decimal_str(v, required=False)

    @field_validator("as_of_date", mode="before")
    @classmethod
    def _check_opt_date(cls, v: Any) -> Optional[str]:
        return _parse_iso_date(v, required=False)


class TransactionRow(_CommitRowBase):
    source_system: str = "Groww"
    asset_class: str
    instrument_name: str
    isin: Optional[str] = None
    symbol: Optional[str] = None
    folio_no: Optional[str] = None
    transaction_type: str
    quantity: str
    unit_price: str
    gross_amount: str
    exchange: Optional[str] = None
    external_order_id: Optional[str] = None
    execution_date: str
    order_status: Optional[str] = None
    market: str = "IN"
    currency: str = "INR"

    @field_validator("asset_class", "instrument_name", "transaction_type")
    @classmethod
    def _check_non_empty(cls, v: str) -> str:
        return _require_non_empty(v, "Field")

    @field_validator("quantity", "unit_price", "gross_amount", mode="before")
    @classmethod
    def _check_req_dec(cls, v: Any) -> str:
        return _parse_decimal_str(v, required=True)  # type: ignore[return-value]

    @field_validator("execution_date", mode="before")
    @classmethod
    def _check_req_date(cls, v: Any) -> str:
        return _parse_iso_date(v, required=True)  # type: ignore[return-value]


class FundLedgerRow(_CommitRowBase):
    source_platform: str
    transaction_date: str
    settlement_date: Optional[str] = None
    segment_type: Optional[str] = None
    transaction_type: Optional[str] = None
    narration: Optional[str] = None
    bill_no: Optional[str] = None
    voucher_no: Optional[str] = None
    debit: str
    credit: str
    balance: str

    @field_validator("source_platform")
    @classmethod
    def _check_non_empty(cls, v: str) -> str:
        return _require_non_empty(v, "source_platform")

    @field_validator("transaction_date", mode="before")
    @classmethod
    def _check_req_date(cls, v: Any) -> str:
        return _parse_iso_date(v, required=True)  # type: ignore[return-value]

    @field_validator("settlement_date", mode="before")
    @classmethod
    def _check_opt_date(cls, v: Any) -> Optional[str]:
        return _parse_iso_date(v, required=False)

    @field_validator("debit", "credit", "balance", mode="before")
    @classmethod
    def _check_req_dec(cls, v: Any) -> str:
        return _parse_decimal_str(v, required=True)  # type: ignore[return-value]


class UsStockLotRow(_CommitRowBase):
    source_system: str
    broker_platform: str
    asset_class: str
    symbol: str
    instrument_name: str
    plan_id: Optional[str] = None
    share_source: Optional[str] = None
    acquired_date: str
    grant_date: Optional[str] = None
    holding_period_met_date: Optional[str] = None
    quantity: str
    available_to_sell: Optional[str] = None
    cost_per_share: str
    cost_basis: str
    current_price: str
    market_value: str
    gain_loss: str
    gain_loss_pct: Optional[str] = None
    holding_period: str
    currency: str = "USD"

    @field_validator("source_system", "broker_platform", "asset_class", "symbol", "instrument_name", "holding_period")
    @classmethod
    def _check_non_empty(cls, v: str) -> str:
        return _require_non_empty(v, "Field")

    @field_validator("acquired_date", mode="before")
    @classmethod
    def _check_req_date(cls, v: Any) -> str:
        return _parse_iso_date(v, required=True)  # type: ignore[return-value]

    @field_validator("grant_date", "holding_period_met_date", mode="before")
    @classmethod
    def _check_opt_date(cls, v: Any) -> Optional[str]:
        return _parse_iso_date(v, required=False)

    @field_validator(
        "quantity", "cost_per_share", "cost_basis", "current_price", "market_value", "gain_loss", mode="before"
    )
    @classmethod
    def _check_req_dec(cls, v: Any) -> str:
        return _parse_decimal_str(v, required=True)  # type: ignore[return-value]

    @field_validator("available_to_sell", "gain_loss_pct", mode="before")
    @classmethod
    def _check_opt_dec(cls, v: Any) -> Optional[str]:
        return _parse_decimal_str(v, required=False)


class BankTransactionRow(_CommitRowBase):
    bank_name: str
    transaction_date: str
    narration: Optional[str] = None
    reference_no: Optional[str] = None
    debit: str
    credit: str
    balance: str
    category: str = "OTHER"
    matched_platform: Optional[str] = None

    @field_validator("bank_name", "category")
    @classmethod
    def _check_non_empty(cls, v: str) -> str:
        return _require_non_empty(v, "Field")

    @field_validator("transaction_date", mode="before")
    @classmethod
    def _check_req_date(cls, v: Any) -> str:
        return _parse_iso_date(v, required=True)  # type: ignore[return-value]

    @field_validator("debit", "credit", "balance", mode="before")
    @classmethod
    def _check_req_dec(cls, v: Any) -> str:
        return _parse_decimal_str(v, required=True)  # type: ignore[return-value]


class EpfEntryRow(_CommitRowBase):
    uan: Optional[str] = None
    member_id: str
    company_name: str
    financial_year: str
    wage_month: Optional[str] = None
    transaction_date: Optional[str] = None
    particulars: Optional[str] = None
    tx_type: str
    ee_deposit: str = "0"
    er_deposit: str = "0"
    eps_contribution: str = "0"
    ee_withdrawal: str = "0"
    er_withdrawal: str = "0"
    ee_balance: str = "0"
    er_balance: str = "0"
    pension_balance: str = "0"

    @field_validator("member_id", "company_name", "financial_year", "tx_type")
    @classmethod
    def _check_non_empty(cls, v: str) -> str:
        return _require_non_empty(v, "Field")

    @field_validator("transaction_date", mode="before")
    @classmethod
    def _check_opt_date(cls, v: Any) -> Optional[str]:
        return _parse_iso_date(v, required=False)

    @field_validator(
        "ee_deposit",
        "er_deposit",
        "eps_contribution",
        "ee_withdrawal",
        "er_withdrawal",
        "ee_balance",
        "er_balance",
        "pension_balance",
        mode="before",
    )
    @classmethod
    def _check_dec(cls, v: Any) -> str:
        return _parse_decimal_str(v, required=True)  # type: ignore[return-value]


class ApprovedFilePayload(BaseModel):
    filename: str
    statement_type: str
    period_start: Optional[str] = None
    period_end: Optional[str] = None
    holdings: List[HoldingRow] = []
    transactions: List[TransactionRow] = []
    fund_ledger: List[FundLedgerRow] = []
    us_lots: List[UsStockLotRow] = []
    bank_transactions: List[BankTransactionRow] = []
    epf_entries: List[EpfEntryRow] = []
    replace_account: bool = False

    @field_validator("filename", "statement_type")
    @classmethod
    def _check_non_empty(cls, v: str) -> str:
        return _require_non_empty(v, "Field")

    @field_validator("period_start", "period_end", mode="before")
    @classmethod
    def _check_opt_date(cls, v: Any) -> Optional[str]:
        return _parse_iso_date(v, required=False)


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
    created_dest_paths: List[Path] = []
    committed = False
    try:
        # Pre-validate all approved files before copying any file or writing to Postgres.
        precheck_issues: List[Dict[str, Any]] = []
        for af in req.approved_files:
            fname = Path(af.filename).name
            staged_path = staging_dir / fname
            if not staged_path.is_file():
                precheck_issues.append({
                    "filename": fname,
                    "status": "error",
                    "error": "Staged file missing",
                })
                continue
            holdings = [h.model_dump() for h in af.holdings]
            transactions = [t.model_dump() for t in af.transactions]
            fund_ledger = [fl.model_dump() for fl in af.fund_ledger]
            us_lots = [lot.model_dump() for lot in af.us_lots]
            bank_transactions = [bt.model_dump() for bt in af.bank_transactions]
            epf_entries = [epf.model_dump() for epf in af.epf_entries]

            has_unknown = any(
                item.get("symbol") == "UNKNOWN_SYMBOL"
                for coll in (transactions, holdings, us_lots)
                for item in coll
            )
            if has_unknown:
                precheck_issues.append({
                    "filename": fname,
                    "status": "needs_input",
                    "missing_field": "symbol",
                    "error": "Please fill in the stock ticker symbol before approving.",
                })

        if precheck_issues:
            # Leave staging_dir intact so the user can fix missing inputs and retry.
            return {
                "user_id": user_id,
                "imported_files": 0,
                "results": precheck_issues,
            }

        existing_ledger_sigs, existing_order_keys = _load_existing_dedup_sets(conn, user_id)

        for af in req.approved_files:
            fname = Path(af.filename).name
            staged_path = staging_dir / fname

            holdings = [h.model_dump() for h in af.holdings]
            transactions = [t.model_dump() for t in af.transactions]
            fund_ledger = [fl.model_dump() for fl in af.fund_ledger]
            us_lots = [lot.model_dump() for lot in af.us_lots]
            bank_transactions = [bt.model_dump() for bt in af.bank_transactions]
            epf_entries = [epf.model_dump() for epf in af.epf_entries]
            if epf_entries:
                raw_parsed = _parse_any_file(staged_path)
                epf_entries = restore_raw_epf_identifiers(epf_entries, raw_parsed.epf_entries)
            if af.statement_type in _US_LOT_SNAPSHOT_TYPES and us_lots:
                active_us_lots = [lot for lot in us_lots if Decimal(str(lot.get("quantity") or 0)) > 0]
                holdings = _aggregate_lots_to_holdings(active_us_lots)
                transactions = _lots_to_transactions(active_us_lots)

            parsed = ParsedStatement(
                statement_type=af.statement_type,
                holdings=holdings,
                transactions=transactions,
                fund_ledger=fund_ledger,
                us_lots=us_lots,
                bank_transactions=bank_transactions,
                epf_entries=epf_entries,
                period_start=af.period_start,
                period_end=af.period_end,
            )

            file_hash = _sha256(staged_path)
            dest_path = _hashed_dest_path(dest_dir, fname, file_hash)
            if not dest_path.exists():
                shutil.copy2(str(staged_path), str(dest_path))
                created_dest_paths.append(dest_path)

            res = persist_parsed_statement(
                conn,
                user_id,
                dest_path,
                file_hash,
                parsed,
                existing_ledger_sigs,
                existing_order_keys,
                commit=False,
                replace_account=af.replace_account,
            )
            results.append(res)

        reconcile_paytm_demat_cost_basis(conn, user_id=user_id, commit=False)
        conn.commit()
        committed = True
    except HTTPException:
        conn.rollback()
        for p in created_dest_paths:
            p.unlink(missing_ok=True)
        raise
    except Exception as exc:
        conn.rollback()
        for p in created_dest_paths:
            p.unlink(missing_ok=True)
        logger.exception("Atomic upload commit failed for user %s batch %s", user_id, req.batch_id)
        raise HTTPException(
            status_code=500,
            detail=f"Commit failed and was rolled back; staged files were preserved. ({exc})",
        )
    finally:
        conn.close()
        if committed:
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
