import hashlib
from collections import deque
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from app.db import DB_PATH, get_connection, init_db
import app.parsers  # noqa: F401 - registers all platform parsers
from app.parsers.base import ParsedStatement, resolve_parser

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


def get_user_dirs(conn, user_id: int) -> List[Path]:
    row = conn.execute("SELECT slug FROM users WHERE id = ?", (user_id,)).fetchone()
    dirs: List[Path] = []
    if row:
        user_root = DATA_DIR / "users" / row["slug"]
        user_root.mkdir(parents=True, exist_ok=True)
        dirs.append(user_root)
        dirs.extend(d for d in sorted(user_root.iterdir()) if d.is_dir())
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
        raise ValueError(f"No registered parser found for {file_path}")
    return parser.parse(file_path)


def _matches_scope(stmt_type: str, platform: str, asset_type: str) -> bool:
    p_meta, a_meta = STATEMENT_META.get(stmt_type, ("Unknown", "Unknown"))
    if platform != "All" and p_meta != platform:
        return False
    if asset_type != "All" and a_meta != asset_type:
        return False
    return True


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
        if force_reparse:
            target_types = [
                st for st in STATEMENT_META if _matches_scope(st, platform, asset_type)
            ]
            if target_types:
                placeholders = ",".join("?" for _ in target_types)
                conn.execute(
                    f"DELETE FROM source_files WHERE user_id = ? AND statement_type IN ({placeholders})",
                    [user_id, *target_types],
                )
                conn.commit()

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

        existing_ledger_sigs = {
            (
                r["source_platform"],
                r["transaction_date"],
                r["transaction_type"] or "",
                r["narration"] or "",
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
            (
                r["source_system"],
                r["external_order_id"],
                r["isin"] or "",
                r["execution_date"],
            )
            for r in conn.execute(
                "SELECT source_system, external_order_id, isin, execution_date FROM consolidated_transactions WHERE user_id = ? AND external_order_id IS NOT NULL",
                (user_id,),
            ).fetchall()
        }

        for file_path in files:
            file_hash = _sha256(file_path)
            existing = conn.execute(
                "SELECT id, filename, rows_parsed, statement_type, period_start FROM source_files WHERE user_id = ? AND file_hash = ?",
                (user_id, file_hash),
            ).fetchone()
            if existing:
                results.append(
                    {
                        "filename": file_path.name,
                        "status": "skipped_duplicate",
                        "rows_parsed": existing["rows_parsed"],
                    }
                )
                continue

            parsed = _parse_any_file(file_path)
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
                for coll in (parsed.transactions, parsed.holdings, parsed.us_lots):
                    for item in coll:
                        if item.get("symbol") == "UNKNOWN_SYMBOL":
                            item["symbol"] = ov
                        if isinstance(item.get("instrument_name"), str):
                            item["instrument_name"] = item["instrument_name"].replace("UNKNOWN_SYMBOL", ov)
                        if isinstance(item.get("external_order_id"), str):
                            item["external_order_id"] = item["external_order_id"].replace("UNKNOWN_SYMBOL", ov)

            dedup_txs = []
            new_order_keys_this_file = set()
            for tx in parsed.transactions:
                ext_id = tx.get("external_order_id")
                if ext_id and tx.get("source_system") == "Paytm_EQ":
                    okey = (tx["source_system"], ext_id, tx.get("isin") or "", tx["execution_date"])
                    if okey in existing_order_keys:
                        continue
                    new_order_keys_this_file.add(okey)
                dedup_txs.append(tx)
            existing_order_keys.update(new_order_keys_this_file)

            dedup_ledger = []
            for fl in parsed.fund_ledger:
                sig = (
                    fl["source_platform"],
                    fl["transaction_date"],
                    fl["transaction_type"] or "",
                    fl["narration"] or "",
                    fl["debit"],
                    fl["credit"],
                    fl["balance"],
                )
                if sig in existing_ledger_sigs:
                    continue
                existing_ledger_sigs.add(sig)
                dedup_ledger.append(fl)

            total_rows = len(parsed.holdings) + len(dedup_txs) + len(dedup_ledger) + len(parsed.us_lots) + len(parsed.bank_transactions)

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

            for h in parsed.holdings:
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
                        h["isin"],
                        h["symbol"],
                        h["amc_or_exchange"],
                        h["category"],
                        h["sub_category"],
                        h["folio_no"],
                        h["source_platform"],
                        h["quantity"],
                        h["avg_buy_price"] or None,
                        h["invested_value"],
                        h["current_price"] or None,
                        h["current_value"],
                        h["unrealized_pnl"],
                        h["xirr_pct"] or None,
                        h["as_of_date"] or None,
                        h.get("market", "IN"),
                        h.get("currency", "INR"),
                    ),
                )

            for tx in dedup_txs:
                conn.execute(
                    """
                    INSERT INTO consolidated_transactions (
                        user_id, source_file_id, source_system, asset_class, instrument_name, isin, symbol,
                        folio_no, transaction_type, quantity, unit_price, gross_amount,
                        exchange, external_order_id, execution_date, order_status, market, currency
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        user_id,
                        source_file_id,
                        tx.get("source_system", "Groww"),
                        tx["asset_class"],
                        tx["instrument_name"],
                        tx["isin"],
                        tx["symbol"],
                        tx.get("folio_no"),
                        tx["transaction_type"],
                        tx["quantity"],
                        tx["unit_price"],
                        tx["gross_amount"],
                        tx["exchange"],
                        tx["external_order_id"],
                        tx["execution_date"],
                        tx["order_status"],
                        tx.get("market", "IN"),
                        tx.get("currency", "INR"),
                    ),
                )

            for fl in dedup_ledger:
                conn.execute(
                    """
                    INSERT INTO broker_fund_ledger (
                        user_id, source_file_id, source_platform, transaction_date, settlement_date,
                        segment_type, transaction_type, narration, bill_no, voucher_no,
                        debit, credit, balance
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        user_id,
                        source_file_id,
                        fl["source_platform"],
                        fl["transaction_date"],
                        fl["settlement_date"] or None,
                        fl["segment_type"],
                        fl["transaction_type"],
                        fl["narration"],
                        fl["bill_no"],
                        fl["voucher_no"],
                        fl["debit"],
                        fl["credit"],
                        fl["balance"],
                    ),
                )

            for lot in parsed.us_lots:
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
                        lot["plan_id"],
                        lot["share_source"],
                        lot["acquired_date"],
                        lot["grant_date"] or None,
                        lot["holding_period_met_date"] or None,
                        lot["quantity"],
                        lot["available_to_sell"] or None,
                        lot["cost_per_share"],
                        lot["cost_basis"],
                        lot["current_price"],
                        lot["market_value"],
                        lot["gain_loss"],
                        lot["gain_loss_pct"] or None,
                        lot["holding_period"],
                        lot.get("currency", "USD"),
                    ),
                )

            for bt in parsed.bank_transactions:
                conn.execute(
                    """
                    INSERT INTO bank_transactions (
                        user_id, source_file_id, bank_name, transaction_date, narration,
                        reference_no, debit, credit, balance, category, matched_platform
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        user_id,
                        source_file_id,
                        bt["bank_name"],
                        bt["transaction_date"],
                        bt["narration"],
                        bt["reference_no"],
                        bt["debit"],
                        bt["credit"],
                        bt["balance"],
                        bt["category"],
                        bt["matched_platform"],
                    ),
                )

            for epf in parsed.epf_entries:
                conn.execute(
                    """
                    INSERT INTO epf_passbook_entries (
                        user_id, source_file_id, uan, member_id, company_name, financial_year,
                        wage_month, transaction_date, particulars, tx_type,
                        ee_deposit, er_deposit, eps_contribution, ee_withdrawal, er_withdrawal,
                        ee_balance, er_balance, pension_balance
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        user_id,
                        source_file_id,
                        epf["uan"],
                        epf["member_id"],
                        epf["company_name"],
                        epf["financial_year"],
                        epf["wage_month"],
                        epf["transaction_date"],
                        epf["particulars"],
                        epf["tx_type"],
                        epf["ee_deposit"],
                        epf["er_deposit"],
                        epf["eps_contribution"],
                        epf["ee_withdrawal"],
                        epf["er_withdrawal"],
                        epf["ee_balance"],
                        epf["er_balance"],
                        epf["pension_balance"],
                    ),
                )

            conn.commit()
            results.append(
                {
                    "filename": file_path.name,
                    "status": "imported",
                    "statement_type": parsed.statement_type,
                    "holdings_count": len(parsed.holdings),
                    "transactions_count": len(dedup_txs),
                    "fund_ledger_count": len(dedup_ledger),
                    "us_lots_count": len(parsed.us_lots),
                    "bank_tx_count": len(parsed.bank_transactions),
                    "epf_count": len(parsed.epf_entries),
                }
            )
        reconcile_paytm_demat_cost_basis(conn, user_id=user_id)
    finally:
        conn.close()

    return results


def reconcile_paytm_demat_cost_basis(conn, user_id: int = 1) -> None:
    """Derive invested_value & unrealized_pnl for Paytm Demat Equity/ETF holdings from Paytm_EQ + gap-fill Paytm_ATS FIFO lots."""
    holdings = conn.execute(
        "SELECT id, isin, quantity, current_value FROM consolidated_holdings WHERE user_id = ? AND source_system = 'Paytm_PDF' AND asset_class IN ('Equity', 'ETF')",
        (user_id,),
    ).fetchall()
    if not holdings:
        return

    eq_trades = conn.execute(
        "SELECT execution_date, isin, transaction_type, quantity, unit_price FROM consolidated_transactions WHERE user_id = ? AND source_system = 'Paytm_EQ' ORDER BY execution_date ASC, id ASC",
        (user_id,),
    ).fetchall()
    eq_keys = {(t["execution_date"], t["isin"], t["transaction_type"]) for t in eq_trades}

    ats_trades = conn.execute(
        "SELECT execution_date, isin, transaction_type, quantity, unit_price FROM consolidated_transactions WHERE user_id = ? AND source_system = 'Paytm_ATS' ORDER BY execution_date ASC, id ASC",
        (user_id,),
    ).fetchall()
    gap_ats_trades = [t for t in ats_trades if (t["execution_date"], t["isin"], t["transaction_type"]) not in eq_keys]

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

    for h in holdings:
        isin = h["isin"]
        demat_qty = Decimal(h["quantity"])
        cur_val = Decimal(h["current_value"])
        lots = lots_by_isin.get(isin, deque())
        derived_cost = sum((l[0] * l[1] for l in lots), Decimal("0")).quantize(Decimal("0.01"))
        avg_buy = (derived_cost / demat_qty).quantize(Decimal("0.0001")) if derived_cost > 0 and demat_qty > 0 else None
        pnl = (cur_val - derived_cost).quantize(Decimal("0.01")) if derived_cost > 0 else Decimal("0.00")

        conn.execute(
            """
            UPDATE consolidated_holdings
            SET invested_value = ?, avg_buy_price = ?, unrealized_pnl = ?
            WHERE id = ?
            """,
            (str(derived_cost), str(avg_buy) if avg_buy is not None else None, str(pnl), h["id"]),
        )
    conn.commit()


if __name__ == "__main__":
    summary = ingest_directory(force_reparse=True)
    for item in summary:
        print(item)
