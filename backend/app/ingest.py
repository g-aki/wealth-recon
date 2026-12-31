import hashlib
import logging
from collections import deque
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.db import DB_PATH, get_active_data_dir, get_connection, init_db
from app.foundation import EXECUTED_ORDER_SQL
from app.privacy import mask_epf_entries_for_output, mask_identifier
import app.parsers  # noqa: F401 - registers all platform parsers
from app.parsers.base import ParsedStatement, resolve_parser

logger = logging.getLogger(__name__)
DATA_DIR = Path(__file__).resolve().parents[2] / "data"


def get_user_dirs(conn, user_id: int) -> List[Path]:
    row = conn.execute("SELECT slug FROM users WHERE id = ?", (user_id,)).fetchone()
    dirs: List[Path] = []
    if row:
        user_root = get_active_data_dir(DATA_DIR) / "users" / row["slug"]
        user_root.mkdir(parents=True, exist_ok=True)
        dirs.append(user_root)
        dirs.extend(d for d in sorted(user_root.iterdir()) if d.is_dir() and not d.name.startswith("_"))
    return dirs

STATEMENT_META: Dict[str, Tuple[str, str]] = {
    "groww_mf_holdings": ("Groww", "Mutual Fund"),
    "groww_mf_orders": ("Groww", "Mutual Fund"),
    "groww_stocks_holdings": ("Groww", "Stocks"),
    "groww_stocks_orders": ("Groww", "Stocks"),
    "groww_fund_ledger": ("Groww", "Fund Ledger"),
    "cams_pdf_cas": ("CAMS", "Mutual Fund"),
    "cams_xls_holdings": ("CAMS", "Mutual Fund"),
    "cams_xls_orders": ("CAMS", "Mutual Fund"),
    "cdsl_cas": ("CDSL_CAS", "Consolidated"),
    "paytm_mf_holdings": ("Paytm Money", "Mutual Fund"),
    "paytm_mf_orders": ("Paytm Money", "Mutual Fund"),
    "paytm_stocks_holdings": ("Paytm Money", "Stocks"),
    "paytm_eq_orders": ("Paytm Money", "Stocks"),
    "paytm_ats_orders": ("Paytm Money", "Stocks"),
    "paytm_fund_ledger": ("Paytm Money", "Fund Ledger"),
    "zerodha_stocks_holdings": ("Zerodha", "Stocks"),
    "zerodha_eq_orders": ("Zerodha", "Stocks"),
    "us_schwab_lots": ("US Stocks", "Stocks"),
    "us_espp_purchases": ("US Stocks", "Stocks"),
    "us_rsu_lots": ("US Stocks", "Stocks"),
    "us_dividend_pdf": ("US Stocks", "Dividends"),
    "bank_statement": ("Bank", "Bank Ledger"),
    "epf_passbook": ("EPF", "EPF"),
}


def _sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with file_path.open("rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def _parse_any_file(file_path: Path) -> ParsedStatement:
    parser = resolve_parser(file_path)
    if parser is None:
        if file_path.suffix.lower() == ".pdf":
            try:
                from app.parsers.salary.base import SalaryDocumentContext, SalaryDocumentDetector

                ctx = SalaryDocumentContext(file_path)
                if SalaryDocumentDetector().detect(ctx).is_salary_document:
                    raise ValueError(
                        "Detected a salary payslip PDF. Please upload salary payslips from the Salary → Upload Payslips tab."
                    )
            except ValueError:
                raise
            except Exception as exc:
                logger.warning("Salary document detection failed for %s: %s", file_path.name, exc)
        raise ValueError(f"No registered parser found for {file_path.name}")
    return parser.parse(file_path)


def _matches_scope(stmt_type: str, platform: str, asset_type: str) -> bool:
    p_meta, a_meta = STATEMENT_META.get(stmt_type, ("Unknown", "Unknown"))
    if platform != "All" and p_meta != platform:
        return False
    if asset_type != "All" and a_meta != asset_type:
        return False
    return True


_US_LOT_SNAPSHOT_TYPES = {"us_schwab_lots", "us_espp_purchases", "us_rsu_lots"}
_INDIAN_HOLDINGS_SNAPSHOT_TYPES = {
    "groww_mf_holdings",
    "groww_stocks_holdings",
    "paytm_mf_holdings",
    "paytm_stocks_holdings",
    "zerodha_stocks_holdings",
    "cams_pdf_cas",
    "cams_xls_holdings",
}


def _extract_snapshot_date(items: List[Dict[str, Any]], period_end: Optional[str] = None) -> Optional[str]:
    dates = [
        str(h.get("as_of_date"))[:10]
        for h in items
        if h.get("as_of_date") and len(str(h.get("as_of_date")).strip()) >= 10
    ]
    if dates:
        return max(dates)
    if period_end and len(str(period_end).strip()) >= 10:
        return str(period_end)[:10]
    return None


def _get_existing_indian_max_as_of(
    conn,
    user_id: int,
    statement_type: str,
) -> Tuple[List[int], Optional[str]]:
    prior_sf_rows = conn.execute(
        "SELECT id FROM source_files WHERE user_id = ? AND statement_type = ?",
        (user_id, statement_type),
    ).fetchall()
    prior_sf_ids = [r["id"] for r in prior_sf_rows]
    if not prior_sf_ids:
        return [], None
    sf_placeholders = ",".join("?" for _ in prior_sf_ids)
    row = conn.execute(
        f"""
        SELECT MAX(as_of_date) AS max_dt
        FROM consolidated_holdings
        WHERE user_id = ?
          AND source_file_id IN ({sf_placeholders})
          AND as_of_date IS NOT NULL
        """,
        [user_id, *prior_sf_ids],
    ).fetchone()
    max_dt = str(row["max_dt"])[:10] if row and row.get("max_dt") else None
    return prior_sf_ids, max_dt


def _cleanup_orphaned_source_files(conn, sf_ids: List[int]) -> None:
    for sf_id in sf_ids:
        rem_h = conn.execute(
            "SELECT COUNT(*) AS cnt FROM consolidated_holdings WHERE source_file_id = ?",
            (sf_id,),
        ).fetchone()
        rem_tx = conn.execute(
            "SELECT COUNT(*) AS cnt FROM consolidated_transactions WHERE source_file_id = ?",
            (sf_id,),
        ).fetchone()
        if (rem_h and rem_h["cnt"] == 0) and (rem_tx and rem_tx["cnt"] == 0):
            conn.execute("DELETE FROM source_files WHERE id = ?", (sf_id,))


def _supersede_indian_holdings_snapshots(
    conn,
    user_id: int,
    statement_type: str,
    holdings: List[Dict[str, Any]],
    period_end: Optional[str] = None,
) -> Tuple[bool, Optional[str]]:
    """Replace prior Indian holdings snapshots safely; never overwrite newer snapshots with older ones.

    Returns (should_insert_holdings, skip_reason).
    - For cdsl_cas: keeps multi-month depository history, replacing only rows with the same as_of_date.
    - For broker & CAMS holdings: replaces prior holdings unless incoming as_of_date < existing max as_of_date.
    """
    if not holdings:
        return True, None

    if statement_type == "cdsl_cas":
        as_of_dates = sorted({str(h.get("as_of_date"))[:10] for h in holdings if h.get("as_of_date")})
        if not as_of_dates:
            return True, None
        prior_sf_rows = conn.execute(
            "SELECT id FROM source_files WHERE user_id = ? AND statement_type = ?",
            (user_id, statement_type),
        ).fetchall()
        prior_sf_ids = [r["id"] for r in prior_sf_rows]
        if not prior_sf_ids:
            return True, None
        sf_placeholders = ",".join("?" for _ in prior_sf_ids)
        dt_placeholders = ",".join("?" for _ in as_of_dates)
        conn.execute(
            f"""
            DELETE FROM consolidated_holdings
            WHERE user_id = ?
              AND source_file_id IN ({sf_placeholders})
              AND as_of_date IN ({dt_placeholders})
            """,
            [user_id, *prior_sf_ids, *as_of_dates],
        )
        _cleanup_orphaned_source_files(conn, prior_sf_ids)
        return True, None

    if statement_type not in _INDIAN_HOLDINGS_SNAPSHOT_TYPES:
        return True, None

    prior_sf_ids, existing_max_dt = _get_existing_indian_max_as_of(conn, user_id, statement_type)
    if not prior_sf_ids:
        return True, None

    incoming_dt = _extract_snapshot_date(holdings, period_end)
    if incoming_dt and existing_max_dt and incoming_dt < existing_max_dt:
        return (
            False,
            f"Incoming holdings snapshot ({incoming_dt}) is older than existing snapshot ({existing_max_dt}); kept newer holdings.",
        )

    sf_placeholders = ",".join("?" for _ in prior_sf_ids)
    conn.execute(
        f"""
        DELETE FROM consolidated_holdings
        WHERE user_id = ?
          AND source_file_id IN ({sf_placeholders})
        """,
        [user_id, *prior_sf_ids],
    )
    _cleanup_orphaned_source_files(conn, prior_sf_ids)
    return True, None


def _supersede_us_lot_snapshots(
    conn,
    user_id: int,
    statement_type: str,
    us_lots: List[Dict[str, Any]],
    period_end: Optional[str] = None,
    replace_account: bool = False,
) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    """Replace prior US lot snapshot rows; never overwrite newer snapshots with older ones.

    - Zero-quantity rows supersede matching prior lots and are dropped so fully sold positions disappear.
    - When replace_account=True, replaces all prior lots for (user_id, statement_type, broker_platform)
      so symbols omitted from a full broker export are removed.
    """
    if statement_type not in _US_LOT_SNAPSHOT_TYPES or not us_lots:
        return us_lots, None

    active_lots = [lot for lot in us_lots if Decimal(str(lot.get("quantity") or 0)) > 0]

    prior_sf_rows = conn.execute(
        "SELECT id FROM source_files WHERE user_id = ? AND statement_type = ?",
        (user_id, statement_type),
    ).fetchall()
    prior_sf_ids = [r["id"] for r in prior_sf_rows]
    if not prior_sf_ids:
        return active_lots, None

    sf_placeholders = ",".join("?" for _ in prior_sf_ids)

    # Refuse to overwrite a newer US snapshot with an older period_end.
    incoming_dt = str(period_end)[:10] if period_end and len(str(period_end).strip()) >= 10 else None
    if incoming_dt:
        dt_row = conn.execute(
            f"""
            SELECT MAX(period_end) AS max_dt
            FROM source_files
            WHERE user_id = ?
              AND id IN ({sf_placeholders})
              AND period_end IS NOT NULL
            """,
            [user_id, *prior_sf_ids],
        ).fetchone()
        existing_max_dt = str(dt_row["max_dt"])[:10] if dt_row and dt_row.get("max_dt") else None
        if existing_max_dt and incoming_dt < existing_max_dt:
            return (
                [],
                f"Incoming US lot snapshot ({incoming_dt}) is older than existing snapshot ({existing_max_dt}); kept newer lots.",
            )

    if replace_account:
        brokers = sorted({str(lot["broker_platform"]) for lot in us_lots if lot.get("broker_platform")})
        for broker in brokers:
            sym_rows = conn.execute(
                f"""
                SELECT DISTINCT source_system, symbol
                FROM us_stock_lots
                WHERE user_id = ?
                  AND source_file_id IN ({sf_placeholders})
                  AND broker_platform = ?
                """,
                [user_id, *prior_sf_ids, broker],
            ).fetchall()
            conn.execute(
                f"""
                DELETE FROM us_stock_lots
                WHERE user_id = ?
                  AND source_file_id IN ({sf_placeholders})
                  AND broker_platform = ?
                """,
                [user_id, *prior_sf_ids, broker],
            )
            for sr in sym_rows:
                conn.execute(
                    f"""
                    DELETE FROM consolidated_holdings
                    WHERE user_id = ?
                      AND source_file_id IN ({sf_placeholders})
                      AND source_system = ?
                      AND symbol = ?
                    """,
                    [user_id, *prior_sf_ids, sr["source_system"], sr["symbol"]],
                )
                conn.execute(
                    f"""
                    DELETE FROM consolidated_transactions
                    WHERE user_id = ?
                      AND source_file_id IN ({sf_placeholders})
                      AND source_system = ?
                      AND symbol = ?
                    """,
                    [user_id, *prior_sf_ids, sr["source_system"], sr["symbol"]],
                )
    else:
        lot_keys = {
            (
                lot["source_system"],
                lot["broker_platform"],
                lot["symbol"],
                lot.get("share_source") or "",
            )
            for lot in us_lots
        }
        holding_keys = {(lot["source_system"], lot["symbol"]) for lot in us_lots}

        for src_sys, broker, sym, share_src in lot_keys:
            conn.execute(
                f"""
                DELETE FROM us_stock_lots
                WHERE user_id = ?
                  AND source_file_id IN ({sf_placeholders})
                  AND source_system = ?
                  AND broker_platform = ?
                  AND symbol = ?
                  AND COALESCE(share_source, '') = ?
                """,
                [user_id, *prior_sf_ids, src_sys, broker, sym, share_src],
            )

        for src_sys, sym in holding_keys:
            conn.execute(
                f"""
                DELETE FROM consolidated_holdings
                WHERE user_id = ?
                  AND source_file_id IN ({sf_placeholders})
                  AND source_system = ?
                  AND symbol = ?
                """,
                [user_id, *prior_sf_ids, src_sys, sym],
            )
            conn.execute(
                f"""
                DELETE FROM consolidated_transactions
                WHERE user_id = ?
                  AND source_file_id IN ({sf_placeholders})
                  AND source_system = ?
                  AND symbol = ?
                """,
                [user_id, *prior_sf_ids, src_sys, sym],
            )

    for sf_id in prior_sf_ids:
        rem = conn.execute(
            "SELECT COUNT(*) AS cnt FROM us_stock_lots WHERE source_file_id = ?",
            (sf_id,),
        ).fetchone()
        if rem and rem["cnt"] == 0:
            conn.execute("DELETE FROM source_files WHERE id = ?", (sf_id,))

    return active_lots, None


def _norm_ledger_amount(val: Any) -> Decimal:
    if val is None or val == "":
        return Decimal("0.00")
    return Decimal(str(val)).quantize(Decimal("0.01"))


def _norm_fp_text(val: Any) -> str:
    return " ".join(str(val or "").strip().upper().split())


def _norm_fp_dec(val: Any, places: str = "0.01") -> str:
    if val is None or val == "":
        return str(Decimal("0").quantize(Decimal(places)))
    try:
        return str(Decimal(str(val).strip().replace(",", "")).quantize(Decimal(places)))
    except (InvalidOperation, ValueError):
        return _norm_fp_text(val)


def _hash_fp_parts(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def compute_tx_base_fingerprint(tx: Dict[str, Any]) -> str:
    ext_id = str(tx.get("external_order_id") or "").strip()
    if ext_id:
        return _hash_fp_parts(
            "tx_oid",
            _norm_fp_text(tx.get("source_system", "Groww")),
            ext_id,
            _norm_fp_text(tx.get("isin")),
            str(tx.get("execution_date") or "")[:10],
            _norm_fp_text(tx.get("transaction_type")),
            _norm_fp_dec(tx.get("quantity"), "0.0001"),
            _norm_fp_dec(tx.get("gross_amount"), "0.01"),
        )
    return _hash_fp_parts(
        "tx",
        _norm_fp_text(tx.get("source_system", "Groww")),
        _norm_fp_text(tx.get("market", "IN")),
        _norm_fp_text(tx.get("asset_class")),
        _norm_fp_text(tx.get("instrument_name")),
        _norm_fp_text(tx.get("isin")),
        _norm_fp_text(tx.get("folio_no")),
        _norm_fp_text(tx.get("transaction_type")),
        str(tx.get("execution_date") or "")[:10],
        _norm_fp_dec(tx.get("quantity"), "0.0001"),
        _norm_fp_dec(tx.get("unit_price"), "0.0001"),
        _norm_fp_dec(tx.get("gross_amount"), "0.01"),
    )


def compute_ledger_base_fingerprint(fl: Dict[str, Any]) -> str:
    return _hash_fp_parts(
        "fl",
        _norm_fp_text(fl.get("source_platform")),
        str(fl.get("transaction_date") or "")[:10],
        _norm_fp_text(fl.get("transaction_type")),
        _norm_fp_text(fl.get("narration")),
        _norm_fp_dec(fl.get("debit"), "0.01"),
        _norm_fp_dec(fl.get("credit"), "0.01"),
        _norm_fp_dec(fl.get("balance"), "0.01"),
    )


def compute_bank_base_fingerprint(bt: Dict[str, Any]) -> str:
    return _hash_fp_parts(
        "bt",
        _norm_fp_text(bt.get("bank_name")),
        str(bt.get("transaction_date") or "")[:10],
        _norm_fp_text(bt.get("narration")),
        _norm_fp_text(bt.get("reference_no")),
        _norm_fp_dec(bt.get("debit"), "0.01"),
        _norm_fp_dec(bt.get("credit"), "0.01"),
        _norm_fp_dec(bt.get("balance"), "0.01"),
    )


def _assign_fingerprints(rows: List[Dict[str, Any]], base_fn) -> List[Tuple[Dict[str, Any], str]]:
    """Assign deterministic '<sha256>:<occurrence>' fingerprints so identical intra-file rows stay distinct."""
    counts: Dict[str, int] = {}
    out: List[Tuple[Dict[str, Any], str]] = []
    for row in rows:
        base = base_fn(row)
        occ = counts.get(base, 0)
        counts[base] = occ + 1
        out.append((row, f"{base}:{occ}"))
    return out


def _make_ledger_sig(
    source_platform: Any,
    transaction_date: Any,
    transaction_type: Any,
    narration: Any,
    debit: Any,
    credit: Any,
    balance: Any,
) -> Tuple[str, str, str, str, Decimal, Decimal, Decimal]:
    return (
        str(source_platform or "").strip(),
        str(transaction_date or "")[:10],
        str(transaction_type or "").strip(),
        str(narration or "").strip(),
        _norm_ledger_amount(debit),
        _norm_ledger_amount(credit),
        _norm_ledger_amount(balance),
    )


def _make_order_key(
    source_system: Any,
    external_order_id: Any,
    isin: Any,
    execution_date: Any,
) -> Tuple[str, str, str, str]:
    return (
        str(source_system or "").strip(),
        str(external_order_id or "").strip(),
        str(isin or "").strip(),
        str(execution_date or "")[:10],
    )


def _load_existing_dedup_sets(conn, user_id: int) -> Tuple[set, set]:
    existing_ledger_sigs = {
        _make_ledger_sig(
            r["source_platform"],
            r["transaction_date"],
            r["transaction_type"],
            r["narration"],
            r["debit"],
            r["credit"],
            r["balance"],
        )
        for r in conn.execute(
            "SELECT source_platform, transaction_date, transaction_type, narration, debit, credit, balance FROM broker_fund_ledger WHERE user_id = ?",
            (user_id,),
        ).fetchall()
    }
    existing_order_keys = {
        _make_order_key(
            r["source_system"],
            r["external_order_id"],
            r["isin"],
            r["execution_date"],
        )
        for r in conn.execute(
            "SELECT source_system, external_order_id, isin, execution_date FROM consolidated_transactions WHERE user_id = ? AND external_order_id IS NOT NULL",
            (user_id,),
        ).fetchall()
    }
    return existing_ledger_sigs, existing_order_keys


def _apply_symbol_override(parsed: ParsedStatement, symbol: str) -> None:
    ov = symbol.strip().upper()
    if not ov:
        return
    for coll in (parsed.transactions, parsed.holdings, parsed.us_lots):
        for item in coll:
            if item.get("symbol") == "UNKNOWN_SYMBOL":
                item["symbol"] = ov
            if isinstance(item.get("instrument_name"), str):
                item["instrument_name"] = item["instrument_name"].replace("UNKNOWN_SYMBOL", ov)
            if isinstance(item.get("external_order_id"), str):
                item["external_order_id"] = item["external_order_id"].replace("UNKNOWN_SYMBOL", ov)


def _count_superseded_us_lots(
    conn,
    user_id: int,
    statement_type: str,
    us_lots: List[Dict[str, Any]],
) -> int:
    if statement_type not in _US_LOT_SNAPSHOT_TYPES or not us_lots:
        return 0
    prior_sf_rows = conn.execute(
        "SELECT id FROM source_files WHERE user_id = ? AND statement_type = ?",
        (user_id, statement_type),
    ).fetchall()
    prior_sf_ids = [r["id"] for r in prior_sf_rows]
    if not prior_sf_ids:
        return 0
    sf_placeholders = ",".join("?" for _ in prior_sf_ids)
    lot_keys = {
        (
            lot["source_system"],
            lot["broker_platform"],
            lot["symbol"],
            lot.get("share_source") or "",
        )
        for lot in us_lots
    }
    total = 0
    for src_sys, broker, sym, share_src in lot_keys:
        row = conn.execute(
            f"""
            SELECT COUNT(*) AS cnt FROM us_stock_lots
            WHERE user_id = ?
              AND source_file_id IN ({sf_placeholders})
              AND source_system = ?
              AND broker_platform = ?
              AND symbol = ?
              AND COALESCE(share_source, '') = ?
            """,
            [user_id, *prior_sf_ids, src_sys, broker, sym, share_src],
        ).fetchone()
        if row:
            total += int(row["cnt"])
    return total


def persist_parsed_statement(
    conn,
    user_id: int,
    file_path: Path,
    file_hash: str,
    parsed: ParsedStatement,
    existing_ledger_sigs: set,
    existing_order_keys: set,
    commit: bool = True,
    replace_account: bool = False,
) -> Dict[str, Any]:
    """Persist a ParsedStatement to Postgres, handling deduplication and snapshot replacement."""
    dedup_txs = []
    new_order_keys_this_file = set()
    for tx in parsed.transactions:
        ext_id = tx.get("external_order_id")
        if ext_id and tx.get("source_system") == "Paytm_EQ":
            okey = _make_order_key(
                tx["source_system"],
                ext_id,
                tx.get("isin"),
                tx["execution_date"],
            )
            if okey in existing_order_keys:
                continue
            new_order_keys_this_file.add(okey)
        dedup_txs.append(tx)
    existing_order_keys.update(new_order_keys_this_file)

    dedup_ledger = []
    for fl in parsed.fund_ledger:
        sig = _make_ledger_sig(
            fl["source_platform"],
            fl["transaction_date"],
            fl.get("transaction_type"),
            fl.get("narration"),
            fl.get("debit"),
            fl.get("credit"),
            fl.get("balance"),
        )
        if sig in existing_ledger_sigs:
            continue
        existing_ledger_sigs.add(sig)
        dedup_ledger.append(fl)

    lots_to_insert, us_skip_reason = _supersede_us_lot_snapshots(
        conn,
        user_id,
        parsed.statement_type,
        parsed.us_lots,
        period_end=parsed.period_end,
        replace_account=replace_account,
    )
    insert_holdings, in_skip_reason = _supersede_indian_holdings_snapshots(
        conn,
        user_id,
        parsed.statement_type,
        parsed.holdings,
        period_end=parsed.period_end,
    )
    holdings_to_insert = parsed.holdings if insert_holdings else []
    if us_skip_reason:
        # Older US lot snapshot was skipped -> also skip derived US holdings/transactions
        holdings_to_insert = []
        dedup_txs = []

    total_rows = (
        len(holdings_to_insert)
        + len(dedup_txs)
        + len(dedup_ledger)
        + len(lots_to_insert)
        + len(parsed.bank_transactions)
        + len(parsed.epf_entries)
    )

    cur = conn.execute(
        """
        INSERT INTO source_files (user_id, filename, file_path, statement_type, file_hash, rows_parsed, period_start, period_end)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user_id,
            file_path.name,
            str(file_path),
            parsed.statement_type,
            file_hash,
            total_rows,
            parsed.period_start or None,
            parsed.period_end or None,
        ),
    )
    source_file_id = cur.lastrowid

    for h in holdings_to_insert:
        conn.execute(
            """
            INSERT INTO consolidated_holdings (
                user_id, source_file_id, source_system, asset_class, instrument_name, isin, symbol,
                amc_or_exchange, category, sub_category, folio_no, source_platform,
                quantity, avg_buy_price, invested_value, current_price, current_value,
                unrealized_pnl, xirr_pct, as_of_date, market, currency
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                source_file_id,
                h.get("source_system", "Groww"),
                h["asset_class"],
                h["instrument_name"],
                h.get("isin"),
                h.get("symbol"),
                h.get("amc_or_exchange"),
                h.get("category"),
                h.get("sub_category"),
                h.get("folio_no"),
                h["source_platform"],
                h["quantity"],
                h.get("avg_buy_price") or None,
                h["invested_value"],
                h.get("current_price") or None,
                h["current_value"],
                h["unrealized_pnl"],
                h.get("xirr_pct") or None,
                h.get("as_of_date") or None,
                h.get("market", "IN"),
                h.get("currency", "INR"),
            ),
        )

    inserted_tx_count = 0
    for tx, tx_fp in _assign_fingerprints(dedup_txs, compute_tx_base_fingerprint):
        tx_cur = conn.execute(
            """
            INSERT INTO consolidated_transactions (
                user_id, source_file_id, source_system, asset_class, instrument_name, isin, symbol,
                folio_no, transaction_type, quantity, unit_price, gross_amount,
                exchange, external_order_id, execution_date, order_status, market, currency,
                row_fingerprint
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (user_id, row_fingerprint) WHERE row_fingerprint IS NOT NULL DO NOTHING
            """,
            (
                user_id,
                source_file_id,
                tx.get("source_system", "Groww"),
                tx["asset_class"],
                tx["instrument_name"],
                tx.get("isin"),
                tx.get("symbol"),
                tx.get("folio_no"),
                tx["transaction_type"],
                tx["quantity"],
                tx["unit_price"],
                tx["gross_amount"],
                tx.get("exchange"),
                tx.get("external_order_id"),
                tx["execution_date"],
                tx.get("order_status"),
                tx.get("market", "IN"),
                tx.get("currency", "INR"),
                tx_fp,
            ),
        )
        if getattr(tx_cur, "rowcount", 1) > 0:
            inserted_tx_count += 1

    inserted_ledger_count = 0
    for fl, fl_fp in _assign_fingerprints(dedup_ledger, compute_ledger_base_fingerprint):
        fl_cur = conn.execute(
            """
            INSERT INTO broker_fund_ledger (
                user_id, source_file_id, source_platform, transaction_date, settlement_date,
                segment_type, transaction_type, narration, bill_no, voucher_no,
                debit, credit, balance, row_fingerprint
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (user_id, row_fingerprint) WHERE row_fingerprint IS NOT NULL DO NOTHING
            """,
            (
                user_id,
                source_file_id,
                fl["source_platform"],
                fl["transaction_date"],
                fl.get("settlement_date") or None,
                fl.get("segment_type"),
                fl.get("transaction_type"),
                fl.get("narration"),
                fl.get("bill_no"),
                fl.get("voucher_no"),
                fl["debit"],
                fl["credit"],
                fl["balance"],
                fl_fp,
            ),
        )
        if getattr(fl_cur, "rowcount", 1) > 0:
            inserted_ledger_count += 1

    for lot in lots_to_insert:
        conn.execute(
            """
            INSERT INTO us_stock_lots (
                user_id, source_file_id, source_system, broker_platform, asset_class,
                symbol, instrument_name, plan_id, share_source,
                acquired_date, grant_date, holding_period_met_date,
                quantity, available_to_sell, cost_per_share, cost_basis,
                current_price, market_value, gain_loss, gain_loss_pct,
                holding_period, currency
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                source_file_id,
                lot["source_system"],
                lot["broker_platform"],
                lot["asset_class"],
                lot["symbol"],
                lot["instrument_name"],
                lot.get("plan_id"),
                lot.get("share_source"),
                lot["acquired_date"],
                lot.get("grant_date") or None,
                lot.get("holding_period_met_date") or None,
                lot["quantity"],
                lot.get("available_to_sell") or None,
                lot["cost_per_share"],
                lot["cost_basis"],
                lot["current_price"],
                lot["market_value"],
                lot["gain_loss"],
                lot.get("gain_loss_pct") or None,
                lot["holding_period"],
                lot.get("currency", "USD"),
            ),
        )

    inserted_bank_count = 0
    for bt, bt_fp in _assign_fingerprints(parsed.bank_transactions, compute_bank_base_fingerprint):
        bt_cur = conn.execute(
            """
            INSERT INTO bank_transactions (
                user_id, source_file_id, bank_name, transaction_date, narration,
                reference_no, debit, credit, balance, category, matched_platform,
                row_fingerprint
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (user_id, row_fingerprint) WHERE row_fingerprint IS NOT NULL DO NOTHING
            """,
            (
                user_id,
                source_file_id,
                bt["bank_name"],
                bt["transaction_date"],
                bt.get("narration"),
                bt.get("reference_no"),
                bt["debit"],
                bt["credit"],
                bt["balance"],
                bt["category"],
                bt.get("matched_platform"),
                bt_fp,
            ),
        )
        if getattr(bt_cur, "rowcount", 1) > 0:
            inserted_bank_count += 1

    if parsed.epf_entries:
        conn.executemany(
            """
            INSERT INTO epf_passbook_entries (
                user_id, source_file_id, uan, member_id, company_name, financial_year,
                wage_month, transaction_date, particulars, tx_type,
                ee_deposit, er_deposit, eps_contribution, ee_withdrawal, er_withdrawal,
                ee_balance, er_balance, pension_balance
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    user_id,
                    source_file_id,
                    epf.get("uan"),
                    epf["member_id"],
                    epf["company_name"],
                    epf["financial_year"],
                    epf.get("wage_month"),
                    epf.get("transaction_date"),
                    epf.get("particulars"),
                    epf["tx_type"],
                    epf["ee_deposit"],
                    epf["er_deposit"],
                    epf["eps_contribution"],
                    epf["ee_withdrawal"],
                    epf["er_withdrawal"],
                    epf["ee_balance"],
                    epf["er_balance"],
                    epf["pension_balance"],
                )
                for epf in parsed.epf_entries
            ],
        )

    if commit:
        conn.commit()
    skip_reasons = [r for r in (in_skip_reason, us_skip_reason) if r]
    return {
        "filename": file_path.name,
        "status": "imported",
        "statement_type": parsed.statement_type,
        "holdings_count": len(holdings_to_insert),
        "transactions_count": inserted_tx_count,
        "fund_ledger_count": inserted_ledger_count,
        "us_lots_count": len(lots_to_insert),
        "bank_tx_count": inserted_bank_count,
        "epf_count": len(parsed.epf_entries),
        "holdings_skipped_older_snapshot": bool(skip_reasons),
        "warnings": skip_reasons,
    }


def _to_dec_safe(val: Any) -> Optional[Decimal]:
    if val is None or (isinstance(val, str) and not val.strip()):
        return None
    raw = val.strip().replace(",", "") if isinstance(val, str) else val
    try:
        dec = Decimal(str(raw))
    except (InvalidOperation, ValueError):
        return None
    return dec if dec.is_finite() else None


def verify_running_balance(
    rows: List[Dict[str, Any]],
    label: str,
    group_key: str,
    tolerance: Decimal = Decimal("0.05"),
) -> List[Dict[str, Any]]:
    """Verify opening + credits - debits == closing and per-row continuity.

    Auto-detects chronological vs reverse-chronological ordering per group and
    reports exact discontinuities without mutating rows.
    """
    if not rows:
        return []

    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        g = str(r.get(group_key) or label)
        grouped.setdefault(g, []).append(r)

    checks: List[Dict[str, Any]] = []
    for g_name, g_rows in grouped.items():
        if len(g_rows) < 2:
            checks.append({
                "label": label,
                "group": g_name,
                "checked": False,
                "ok": True,
                "rows_count": len(g_rows),
            })
            continue

        def _evaluate(ordered: List[Dict[str, Any]]) -> Dict[str, Any]:
            parsed_vals: List[Tuple[str, Decimal, Decimal, Decimal]] = []
            for r in ordered:
                dt = str(r.get("transaction_date") or "")
                deb = _to_dec_safe(r.get("debit"))
                crd = _to_dec_safe(r.get("credit"))
                bal = _to_dec_safe(r.get("balance"))
                if deb is None or crd is None or bal is None:
                    return {
                        "ok": False,
                        "unreadable": True,
                        "mismatch_count": len(ordered),
                        "samples": [f"{dt}: non-numeric debit/credit/balance"],
                    }
                parsed_vals.append((dt, deb, crd, bal))

            first_dt, first_deb, first_crd, first_bal = parsed_vals[0]
            opening = (first_bal - first_crd + first_deb).quantize(Decimal("0.01"))
            closing = parsed_vals[-1][3].quantize(Decimal("0.01"))
            total_credits = sum((c for _, _, c, _ in parsed_vals), Decimal("0")).quantize(Decimal("0.01"))
            total_debits = sum((d for _, d, _, _ in parsed_vals), Decimal("0")).quantize(Decimal("0.01"))
            expected_closing = (opening + total_credits - total_debits).quantize(Decimal("0.01"))
            diff = (closing - expected_closing).quantize(Decimal("0.01"))

            mismatches: List[str] = []
            prev_bal = parsed_vals[0][3]
            for dt, deb, crd, bal in parsed_vals[1:]:
                exp = prev_bal + crd - deb
                step_diff = (bal - exp).quantize(Decimal("0.01"))
                if abs(step_diff) > tolerance:
                    mismatches.append(f"{dt}: expected {exp:.2f}, got {bal:.2f} (diff {step_diff:+.2f})")
                prev_bal = bal

            return {
                "ok": abs(diff) <= tolerance and len(mismatches) == 0,
                "unreadable": False,
                "opening_balance": float(opening),
                "total_credits": float(total_credits),
                "total_debits": float(total_debits),
                "expected_closing": float(expected_closing),
                "closing_balance": float(closing),
                "diff": float(diff),
                "mismatch_count": len(mismatches),
                "samples": mismatches[:3],
            }

        fwd = _evaluate(g_rows)
        rev = _evaluate(list(reversed(g_rows)))
        if fwd["ok"]:
            chosen, orientation = fwd, "chronological"
        elif rev["ok"]:
            chosen, orientation = rev, "reverse_chronological"
        elif rev["mismatch_count"] < fwd["mismatch_count"]:
            chosen, orientation = rev, "reverse_chronological"
        else:
            chosen, orientation = fwd, "chronological"

        checks.append({
            "label": label,
            "group": g_name,
            "checked": True,
            "orientation": orientation,
            "rows_count": len(g_rows),
            **chosen,
        })
    return checks


def restore_raw_epf_identifiers(
    submitted_entries: List[Dict[str, Any]],
    raw_entries: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Restore server-parsed raw member_id and uan onto submitted EPF rows.

    Upload preview masks member_id and uan before sending rows to the browser, so
    commit must never persist browser-echoed masked identifiers into PostgreSQL.
    Non-identifier edits made during review (company_name, wage_month, amounts, etc.)
    are preserved.
    """
    if not submitted_entries or not raw_entries:
        return submitted_entries

    def _norm_amt(val: Any) -> str:
        try:
            return str(Decimal(str(val if val not in (None, "") else "0")).quantize(Decimal("0.01")))
        except (InvalidOperation, ValueError):
            return str(val or "0").strip()

    def _entry_key(e: Dict[str, Any]) -> Tuple[str, str, str, str, str, str]:
        return (
            str(e.get("financial_year") or ""),
            str(e.get("wage_month") or ""),
            str(e.get("transaction_date") or "")[:10],
            str(e.get("tx_type") or ""),
            _norm_amt(e.get("ee_deposit")),
            _norm_amt(e.get("er_deposit")),
        )

    def _matches_raw_id(submitted_val: Any, raw_val: Any) -> bool:
        sub_s = str(submitted_val or "").strip()
        raw_s = str(raw_val or "").strip()
        if not sub_s or not raw_s:
            return True
        return sub_s == raw_s or sub_s == (mask_identifier(raw_s) or "")

    def _unique_mask_map(field: str) -> Dict[str, str]:
        buckets: Dict[str, set[str]] = {}
        for r in raw_entries:
            val = r.get(field)
            if not val:
                continue
            val_s = str(val).strip()
            m_val = mask_identifier(val_s)
            if m_val:
                buckets.setdefault(m_val, set()).add(val_s)
        return {m: next(iter(vals)) for m, vals in buckets.items() if len(vals) == 1}

    if len(submitted_entries) == len(raw_entries) and all(
        _matches_raw_id(sub.get("member_id"), raw.get("member_id"))
        and _matches_raw_id(sub.get("uan"), raw.get("uan"))
        for sub, raw in zip(submitted_entries, raw_entries)
    ):
        restored: List[Dict[str, Any]] = []
        for sub, raw in zip(submitted_entries, raw_entries):
            item = dict(sub)
            raw_mid = raw.get("member_id")
            if raw_mid:
                item["member_id"] = str(raw_mid)
            if "uan" in raw:
                item["uan"] = raw.get("uan")
            if raw.get("particulars") is not None:
                item["particulars"] = str(raw["particulars"])
            restored.append(item)
        return restored

    raw_by_key: Dict[Tuple[str, str, str, str, str, str], List[Dict[str, Any]]] = {}
    for r in raw_entries:
        raw_by_key.setdefault(_entry_key(r), []).append(r)
    mid_by_mask = _unique_mask_map("member_id")
    uan_by_mask = _unique_mask_map("uan")

    restored = []
    for sub in submitted_entries:
        item = dict(sub)
        matches = raw_by_key.get(_entry_key(item), [])
        matched_raw = matches.pop(0) if matches else None
        if matched_raw is not None:
            if matched_raw.get("member_id"):
                item["member_id"] = str(matched_raw["member_id"])
            if "uan" in matched_raw:
                item["uan"] = matched_raw.get("uan")
            if matched_raw.get("particulars") is not None:
                item["particulars"] = str(matched_raw["particulars"])
        else:
            sub_mid = str(item.get("member_id") or "")
            if sub_mid in mid_by_mask:
                item["member_id"] = mid_by_mask[sub_mid]
            sub_uan = str(item.get("uan") or "")
            if sub_uan in uan_by_mask:
                item["uan"] = uan_by_mask[sub_uan]
            sub_part = str(item.get("particulars") or "")
            for m_val, raw_val in mid_by_mask.items():
                if m_val in sub_part:
                    sub_part = sub_part.replace(m_val, raw_val)
            if sub_part:
                item["particulars"] = sub_part
        restored.append(item)
    return restored


def preview_staged_file(
    file_path: Path,
    user_id: int = 1,
    symbol_override: str = "",
) -> Dict[str, Any]:
    """Parse a staged file without writing to DB and return a reviewable preview payload."""
    conn = get_connection()
    try:
        file_hash = _sha256(file_path)
        existing = conn.execute(
            "SELECT id, filename, rows_parsed, statement_type, period_start FROM source_files WHERE user_id = ? AND file_hash = ?",
            (user_id, file_hash),
        ).fetchone()
        if existing:
            return {
                "filename": file_path.name,
                "status": "skipped_duplicate",
                "statement_type": existing["statement_type"],
                "rows_parsed": existing["rows_parsed"],
            }

        parsed = _parse_any_file(file_path)
        if symbol_override:
            _apply_symbol_override(parsed, symbol_override)

        needs_sym = any(t.get("symbol") == "UNKNOWN_SYMBOL" for t in parsed.transactions) or any(
            l.get("symbol") == "UNKNOWN_SYMBOL" for l in parsed.us_lots
        ) or any(h.get("symbol") == "UNKNOWN_SYMBOL" for h in parsed.holdings)

        warnings: List[str] = list(parsed.warnings)
        if needs_sym:
            warnings.append(
                "Stock ticker symbol could not be detected automatically. Please enter the ticker symbol before approving."
            )
        supersedes_count = _count_superseded_us_lots(conn, user_id, parsed.statement_type, parsed.us_lots)
        if supersedes_count > 0:
            warnings.append(
                f"Approving this upload will replace {supersedes_count} existing lot(s) for the matching symbol/source."
            )

        if parsed.statement_type in _INDIAN_HOLDINGS_SNAPSHOT_TYPES and parsed.holdings:
            _, existing_max_dt = _get_existing_indian_max_as_of(conn, user_id, parsed.statement_type)
            incoming_dt = _extract_snapshot_date(parsed.holdings, parsed.period_end)
            if incoming_dt and existing_max_dt and incoming_dt < existing_max_dt:
                warnings.append(
                    f"This holdings snapshot ({incoming_dt}) is older than your existing snapshot ({existing_max_dt}); "
                    "approving will keep the newer holdings."
                )

        balance_checks: List[Dict[str, Any]] = []
        if parsed.bank_transactions:
            balance_checks.extend(
                verify_running_balance(parsed.bank_transactions, label="Bank Statement", group_key="bank_name")
            )
        if parsed.fund_ledger:
            balance_checks.extend(
                verify_running_balance(parsed.fund_ledger, label="Broker Fund Ledger", group_key="source_platform")
            )
        for chk in balance_checks:
            if not chk.get("ok"):
                if chk.get("unreadable"):
                    warnings.append(
                        f"{chk['label']} ({chk['group']}) balance check could not run due to unreadable numeric values."
                    )
                else:
                    sample_txt = f" First discontinuity: {chk['samples'][0]}." if chk.get("samples") else ""
                    warnings.append(
                        f"{chk['label']} ({chk['group']}) balance mismatch: "
                        f"opening ({chk['opening_balance']:.2f}) + credits ({chk['total_credits']:.2f}) "
                        f"- debits ({chk['total_debits']:.2f}) = {chk['expected_closing']:.2f}, "
                        f"closing = {chk['closing_balance']:.2f} (diff {chk['diff']:+.2f}, "
                        f"{chk['mismatch_count']} row discontinuity/ies).{sample_txt}"
                    )

        return {
            "filename": file_path.name,
            "status": "needs_input" if needs_sym else "ready_for_review",
            "missing_field": "symbol" if needs_sym else None,
            "warnings": warnings,
            "balance_checks": balance_checks,
            "supersedes_count": supersedes_count,
            "statement_type": parsed.statement_type,
            "period_start": parsed.period_start,
            "period_end": parsed.period_end,
            "counts": {
                "holdings": len(parsed.holdings),
                "transactions": len(parsed.transactions),
                "fund_ledger": len(parsed.fund_ledger),
                "us_lots": len(parsed.us_lots),
                "bank_transactions": len(parsed.bank_transactions),
                "epf_entries": len(parsed.epf_entries),
            },
            "holdings": parsed.holdings,
            "transactions": parsed.transactions,
            "fund_ledger": parsed.fund_ledger,
            "us_lots": parsed.us_lots,
            "bank_transactions": parsed.bank_transactions,
            "epf_entries": mask_epf_entries_for_output(parsed.epf_entries),
        }
    finally:
        conn.close()


def ingest_directory(
    dirs: Optional[List[Path]] = None,
    db_path: Path = DB_PATH,
    force_reparse: bool = False,
    platform: str = "All",
    asset_type: str = "All",
    user_id: int = 1,
    explicit_files: Optional[List[Path]] = None,
    symbol_overrides: Optional[Dict[str, str]] = None,
) -> List[Dict]:
    init_db(db_path)
    conn = get_connection(db_path)
    results: List[Dict] = []

    try:
        if explicit_files is not None:
            files = [p for p in explicit_files if p.is_file() and p.suffix.lower() in {".xlsx", ".xls", ".pdf", ".csv", ".tsv", ".txt"}]
        else:
            scan_dirs = dirs if dirs is not None else get_user_dirs(conn, user_id)
            files = []
            for d in scan_dirs:
                if d.exists():
                    files.extend(
                        p
                        for p in sorted(d.iterdir())
                        if p.is_file() and p.suffix.lower() in {".xlsx", ".xls", ".pdf", ".csv", ".tsv", ".txt"}
                    )

        target_types = [
            st for st in STATEMENT_META if _matches_scope(st, platform, asset_type)
        ]
        target_type_set = set(target_types)

        existing_files: Dict[str, Tuple[int, str]] = {
            r["file_hash"]: (r["rows_parsed"], r["statement_type"])
            for r in conn.execute(
                "SELECT file_hash, rows_parsed, statement_type FROM source_files WHERE user_id = ?",
                (user_id,),
            ).fetchall()
        }

        # Phase 1: Parse all in-scope files BEFORE deleting or modifying any DB rows
        staged_to_persist: List[Tuple[Path, str, ParsedStatement]] = []
        seen_hashes_in_batch: set[str] = set()
        parse_error_count = 0
        for file_path in files:
            file_hash = _sha256(file_path)
            if file_hash in existing_files:
                ex_rows, ex_stmt_type = existing_files[file_hash]
                if not force_reparse:
                    results.append(
                        {
                            "filename": file_path.name,
                            "status": "skipped_duplicate",
                            "rows_parsed": ex_rows,
                        }
                    )
                    continue
                if ex_stmt_type not in target_type_set:
                    results.append(
                        {
                            "filename": file_path.name,
                            "status": "skipped_out_of_scope",
                            "statement_type": ex_stmt_type,
                        }
                    )
                    continue
            if file_hash in seen_hashes_in_batch:
                results.append(
                    {
                        "filename": file_path.name,
                        "status": "skipped_duplicate",
                        "rows_parsed": 0,
                    }
                )
                continue

            try:
                parsed = _parse_any_file(file_path)
            except Exception as exc:
                parse_error_count += 1
                logger.warning("Failed to parse %s during ingest (user_id=%s): %s", file_path.name, user_id, exc)
                results.append(
                    {
                        "filename": file_path.name,
                        "status": "error",
                        "error": str(exc) or exc.__class__.__name__,
                    }
                )
                continue

            if not _matches_scope(parsed.statement_type, platform, asset_type):
                results.append(
                    {
                        "filename": file_path.name,
                        "status": "skipped_out_of_scope",
                        "statement_type": parsed.statement_type,
                    }
                )
                continue

            needs_sym = any(t.get("symbol") == "UNKNOWN_SYMBOL" for t in parsed.transactions) or any(
                l.get("symbol") == "UNKNOWN_SYMBOL" for l in parsed.us_lots
            )
            if needs_sym:
                ov = (symbol_overrides or {}).get(file_path.name, "").strip().upper()
                if not ov:
                    results.append(
                        {
                            "filename": file_path.name,
                            "status": "needs_input",
                            "missing_field": "symbol",
                            "statement_type": parsed.statement_type,
                            "error": (
                                "Could not detect stock symbol from filename or PDF content. "
                                "Please specify the stock ticker symbol."
                            ),
                        }
                    )
                    continue
                _apply_symbol_override(parsed, ov)

            seen_hashes_in_batch.add(file_hash)
            staged_to_persist.append((file_path, file_hash, parsed))

        # Safety: if force_reparse hit ANY parse error, abort before deleting existing rows
        if force_reparse and parse_error_count > 0:
            logger.warning(
                "Aborting force re-parse (user_id=%s, platform=%s, asset_type=%s) due to %d parse error(s); existing data preserved.",
                user_id,
                platform,
                asset_type,
                parse_error_count,
            )
            return results

        # Phase 2: Replace and persist all parsed files inside a single DB transaction
        try:
            if force_reparse and target_types:
                placeholders = ",".join("?" for _ in target_types)
                conn.execute(
                    f"DELETE FROM source_files WHERE user_id = ? AND statement_type IN ({placeholders})",
                    [user_id, *target_types],
                )

            existing_ledger_sigs, existing_order_keys = _load_existing_dedup_sets(conn, user_id)

            for file_path, file_hash, parsed in staged_to_persist:
                results.append(
                    persist_parsed_statement(
                        conn,
                        user_id,
                        file_path,
                        file_hash,
                        parsed,
                        existing_ledger_sigs,
                        existing_order_keys,
                        commit=False,
                    )
                )
            reconcile_paytm_demat_cost_basis(conn, user_id=user_id, commit=False)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    finally:
        conn.close()

    return results


def reconcile_paytm_demat_cost_basis(conn, user_id: int = 1, commit: bool = True) -> None:
    """Derive invested_value & unrealized_pnl for Paytm Demat Equity/ETF holdings from Paytm_EQ + gap-fill Paytm_ATS FIFO lots."""
    holdings = conn.execute(
        "SELECT id, isin, quantity, current_value FROM consolidated_holdings WHERE user_id = ? AND source_system = 'Paytm_PDF' AND asset_class IN ('Equity', 'ETF')",
        (user_id,),
    ).fetchall()
    if not holdings:
        return

    eq_trades = conn.execute(
        f"SELECT execution_date, isin, transaction_type, quantity, unit_price FROM consolidated_transactions WHERE user_id = ? AND source_system = 'Paytm_EQ' AND {EXECUTED_ORDER_SQL} ORDER BY execution_date ASC, id ASC",
        (user_id,),
    ).fetchall()

    def _paytm_trade_key(t: Dict[str, Any]) -> Tuple[str, Optional[str], str, Decimal, Decimal]:
        return (
            str(t["execution_date"])[:10],
            t["isin"],
            str(t["transaction_type"] or "").upper(),
            Decimal(str(t["quantity"] or 0)).normalize(),
            Decimal(str(t["unit_price"] or 0)).normalize(),
        )

    eq_keys = {_paytm_trade_key(t) for t in eq_trades}

    ats_trades = conn.execute(
        f"SELECT execution_date, isin, transaction_type, quantity, unit_price FROM consolidated_transactions WHERE user_id = ? AND source_system = 'Paytm_ATS' AND {EXECUTED_ORDER_SQL} ORDER BY execution_date ASC, id ASC",
        (user_id,),
    ).fetchall()
    gap_ats_trades = [t for t in ats_trades if _paytm_trade_key(t) not in eq_keys]

    trades = sorted(list(eq_trades) + gap_ats_trades, key=lambda t: t["execution_date"])

    lots_by_isin: Dict[str, deque] = {}
    for t in trades:
        isin = t["isin"]
        if not isin:
            continue
        q = Decimal(t["quantity"])
        p = Decimal(t["unit_price"])
        lots = lots_by_isin.setdefault(isin, deque())
        if t["transaction_type"] == "BUY":
            lots.append([q, p])
        elif t["transaction_type"] == "SELL":
            rem = q
            while rem > 0 and lots:
                if lots[0][0] <= rem:
                    rem -= lots[0][0]
                    lots.popleft()
                else:
                    lots[0][0] -= rem
                    rem = Decimal("0")

    holding_updates = []
    for h in holdings:
        isin = h["isin"]
        demat_qty = Decimal(h["quantity"])
        cur_val = Decimal(h["current_value"])
        lots = lots_by_isin.get(isin, deque())
        derived_cost = sum((l[0] * l[1] for l in lots), Decimal("0")).quantize(Decimal("0.01"))
        avg_buy = (derived_cost / demat_qty).quantize(Decimal("0.0001")) if derived_cost > 0 and demat_qty > 0 else None
        pnl = (cur_val - derived_cost).quantize(Decimal("0.01")) if derived_cost > 0 else Decimal("0.00")
        holding_updates.append((str(derived_cost), str(avg_buy) if avg_buy is not None else None, str(pnl), h["id"]))

    if holding_updates:
        conn.executemany(
            """
            UPDATE consolidated_holdings
            SET invested_value = ?, avg_buy_price = ?, unrealized_pnl = ?
            WHERE id = ?
            """,
            holding_updates,
        )
    if commit:
        conn.commit()


if __name__ == "__main__":
    summary = ingest_directory(force_reparse=True)
    for item in summary:
        print(item)
