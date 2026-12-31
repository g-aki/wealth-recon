from __future__ import annotations

from collections import deque
from datetime import date
from decimal import Decimal
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from app.db import get_connection
from app.privacy import mask_epf_entries_for_output, mask_identifier

logger = logging.getLogger(__name__)


def _norm_folio(folio: str | None) -> str:
    if not folio:
        return ""
    return re.sub(r"\s+", "", folio).split("/")[0]


def _norm_name(name: str | None) -> str:
    if not name:
        return ""
    s = name.lower()
    s = re.sub(r"\b(direct|plan|growth|regular|fund)\b", " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return " ".join(s.split())


def compute_xirr(cashflows: List[Tuple[date, float]]) -> Optional[float]:
    """Compute annualized XIRR (%) using Newton-Raphson with bisection fallback."""
    cleaned = [(d, float(amt)) for d, amt in cashflows if abs(float(amt)) > 1e-6]
    if len(cleaned) < 2:
        return None
    has_neg = any(a < 0 for _, a in cleaned)
    has_pos = any(a > 0 for _, a in cleaned)
    if not (has_neg and has_pos):
        return None

    cleaned.sort(key=lambda x: x[0])
    d0 = cleaned[0][0]
    d_last = cleaned[-1][0]
    if (d_last - d0).days < 30:
        return None

    times = [((d - d0).days / 365.0) for d, _ in cleaned]
    amounts = [a for _, a in cleaned]

    def npv(rate: float) -> float:
        base = 1.0 + rate
        if base <= 1e-9:
            return float("inf")
        return sum(a / (base ** t) for a, t in zip(amounts, times))

    def d_npv(rate: float) -> float:
        base = 1.0 + rate
        if base <= 1e-9:
            return 0.0
        return sum(-t * a / (base ** (t + 1.0)) for a, t in zip(amounts, times))

    # Newton-Raphson attempt
    r = 0.12
    for _ in range(60):
        val = npv(r)
        if abs(val) < 1e-5:
            if -0.99 < r < 10.0:
                return round(r * 100.0, 2)
            break
        deriv = d_npv(r)
        if abs(deriv) < 1e-12:
            break
        nxt = r - val / deriv
        if nxt <= -0.99 or nxt > 10.0:
            break
        if abs(nxt - r) < 1e-7:
            return round(nxt * 100.0, 2)
        r = nxt

    # Bisection fallback
    lo, hi = -0.95, 5.0
    f_lo, f_hi = npv(lo), npv(hi)
    if f_lo * f_hi > 0:
        return None
    for _ in range(100):
        mid = (lo + hi) / 2.0
        f_mid = npv(mid)
        if abs(f_mid) < 1e-5 or (hi - lo) < 1e-7:
            return round(mid * 100.0, 2)
        if f_lo * f_mid <= 0:
            hi, f_hi = mid, f_mid
        else:
            lo, f_lo = mid, f_mid
    return None


def _classify_ledger_cashflow(r: Dict[str, Any]) -> Optional[str]:
    seg = str(r.get("segment_type") or "").upper()
    ttype = str(r.get("transaction_type") or "").upper()
    narr = str(r.get("narration") or "").upper()
    if seg in ("DEPOSIT", "PAYIN", "UPI", "PAYU_DEPOSIT", "GROWW_UPI", "PAYTM_DEPOSIT"):
        return "DEPOSIT"
    if seg in ("WITHDRAWAL", "PAYOUT", "GROWW_WITHDRAW", "STOCK_PAYOUT", "PAYTM_WITHDRAWAL"):
        return "WITHDRAWAL"
    if "ADD FUNDS" in narr or "FUNDS ADDED" in narr or "DEPOSIT" in ttype or "RECIEPT" in ttype or "RECEIPT BANK" in ttype:
        return "DEPOSIT"
    if "WITHDRAW" in narr or "PAYOUT" in ttype or "PAYMENT BANK" in ttype:
        return "WITHDRAWAL"
    return None


def _tx_to_cf(txs: List[Dict[str, Any]]) -> List[Tuple[date, float]]:
    cfs: List[Tuple[date, float]] = []
    for t in txs:
        dt = date.fromisoformat(str(t["execution_date"]))
        amt = float(Decimal(str(t["gross_amount"])))
        if t["transaction_type"] == "BUY":
            cfs.append((dt, -abs(amt)))
        elif t["transaction_type"] == "SELL":
            cfs.append((dt, abs(amt)))
    return cfs


def get_xirr_analysis(user_id: int = 1, as_of: str | None = None) -> Dict[str, Any]:
    from app.foundation import EXECUTED_ORDER_SQL, is_executed_order_status, load_current_holdings

    today = date.fromisoformat(as_of) if as_of else date.today()
    conn = get_connection()
    try:
        holdings, _, _ = load_current_holdings(conn, user_id)

        in_txs = [
            t
            for t in conn.execute(
                f"SELECT * FROM consolidated_transactions WHERE user_id = ? AND market = 'IN' AND {EXECUTED_ORDER_SQL} ORDER BY execution_date ASC, id ASC",
                (user_id,),
            ).fetchall()
            if is_executed_order_status(t.get("order_status"))
        ]

        ledger_rows = conn.execute(
            "SELECT * FROM broker_fund_ledger WHERE user_id = ? ORDER BY transaction_date ASC, id ASC",
            (user_id,),
        ).fetchall()

        us_lots = conn.execute(
            "SELECT * FROM us_stock_lots WHERE user_id = ? ORDER BY acquired_date ASC, id ASC",
            (user_id,),
        ).fetchall()

        # Partition India transactions by source
        groww_txs = [t for t in in_txs if t["source_system"] == "Groww"]
        paytm_eq = [t for t in in_txs if t["source_system"] == "Paytm_EQ"]
        eq_keys = {(t["execution_date"], t["isin"], t["transaction_type"]) for t in paytm_eq}
        paytm_ats_gap = [
            t for t in in_txs
            if t["source_system"] == "Paytm_ATS"
            and (t["execution_date"], t["isin"], t["transaction_type"]) not in eq_keys
        ]
        paytm_mf_txs = [t for t in in_txs if t["source_system"] == "Paytm_PDF" and t["asset_class"] == "Mutual Fund"]
        cams_mf_txs = [t for t in in_txs if t["source_system"] == "CAMS_PDF" and t["asset_class"] == "Mutual Fund"]
        zerodha_txs = [t for t in in_txs if t["source_system"] == "Zerodha"]

        # Totals (full holdings for reporting)
        groww_cur = sum((float(Decimal(str(h["current_value"]))) for h in holdings if h["source_system"] == "Groww"), 0.0)
        groww_inv = sum((float(Decimal(str(h["invested_value"]))) for h in holdings if h["source_system"] == "Groww"), 0.0)
        paytm_cur = sum((float(Decimal(str(h["current_value"]))) for h in holdings if h["source_system"] == "Paytm_PDF"), 0.0)
        paytm_eq_cur = sum(
            (
                float(Decimal(str(h["current_value"])))
                for h in holdings
                if h["source_system"] == "Paytm_PDF" and h["asset_class"] != "Mutual Fund"
            ),
            0.0,
        )
        paytm_mf_cur = sum(
            (
                float(Decimal(str(h["current_value"])))
                for h in holdings
                if h["source_system"] == "Paytm_PDF" and h["asset_class"] == "Mutual Fund"
            ),
            0.0,
        )
        paytm_inv = sum((float(Decimal(str(h["invested_value"]))) for h in holdings if h["source_system"] == "Paytm_PDF"), 0.0)
        zerodha_cur = sum((float(Decimal(str(h["current_value"]))) for h in holdings if h["source_system"] == "Zerodha"), 0.0)
        zerodha_inv = sum((float(Decimal(str(h["invested_value"]))) for h in holdings if h["source_system"] == "Zerodha"), 0.0)

        # Ledger cashflow XIRR (bank deposits/withdrawals to broker wallets)
        # Note: Paytm MF purchases bypass the equity broker wallet, so only equity/ETF/bond holdings are included.
        def _ledger_xirr(platform_name: str, terminal_holdings: float) -> Optional[float]:
            p_rows = [r for r in ledger_rows if r["source_platform"] == platform_name]
            if not p_rows:
                return None
            cfs: List[Tuple[date, float]] = []
            latest_bal = float(Decimal(str(p_rows[-1]["balance"])))
            for r in p_rows:
                kind = _classify_ledger_cashflow(r)
                dt = date.fromisoformat(str(r["transaction_date"]))
                cr = float(Decimal(str(r["credit"])))
                dr = float(Decimal(str(r["debit"])))
                if kind == "DEPOSIT" and cr > 0:
                    cfs.append((dt, -cr))
                elif kind == "WITHDRAWAL" and dr > 0:
                    cfs.append((dt, dr))
            if terminal_holdings + latest_bal > 0:
                cfs.append((today, terminal_holdings + latest_bal))
            return compute_xirr(cfs)

        all_in_cur = groww_cur + paytm_cur + zerodha_cur
        all_in_inv = groww_inv + paytm_inv + zerodha_inv

        # Per-holding India XIRR (build matched-cashflow sets first so platform XIRR excludes unmatched holdings)
        cams_by_folio: Dict[str, List[Dict[str, Any]]] = {}
        for t in cams_mf_txs:
            cams_by_folio.setdefault(_norm_folio(t.get("folio_no")), []).append(t)

        groww_eq_by_isin: Dict[str, List[Dict[str, Any]]] = {}
        for t in groww_txs:
            if t.get("isin") and t["asset_class"] != "Mutual Fund":
                groww_eq_by_isin.setdefault(t["isin"], []).append(t)

        paytm_eq_by_isin: Dict[str, List[Dict[str, Any]]] = {}
        for t in paytm_eq + paytm_ats_gap:
            if t.get("isin"):
                paytm_eq_by_isin.setdefault(t["isin"], []).append(t)

        zerodha_by_isin: Dict[str, List[Dict[str, Any]]] = {}
        for t in zerodha_txs:
            if t.get("isin"):
                zerodha_by_isin.setdefault(t["isin"], []).append(t)

        holding_xirrs: List[Dict[str, Any]] = []
        matched_cfs_by_platform: Dict[str, List[Tuple[date, float]]] = {
            "Groww": [],
            "Paytm Money": [],
            "Zerodha": [],
        }
        matched_cur_by_platform: Dict[str, float] = {"Groww": 0.0, "Paytm Money": 0.0, "Zerodha": 0.0}
        excluded_by_platform: Dict[str, List[Dict[str, Any]]] = {"Groww": [], "Paytm Money": [], "Zerodha": []}

        for h in holdings:
            inv = float(Decimal(str(h["invested_value"])))
            cur = float(Decimal(str(h["current_value"])))
            plat_label = (
                "Zerodha"
                if h["source_system"] == "Zerodha"
                else ("Paytm Money" if h["source_platform"] in ("Paytm Money", "External") else "Groww")
            )
            matched_txs: List[Dict[str, Any]] = []
            if h["source_system"] == "Zerodha":
                matched_txs = zerodha_by_isin.get(h.get("isin") or "", [])
            elif h["source_system"] == "Paytm_PDF" and h["asset_class"] != "Mutual Fund":
                matched_txs = paytm_eq_by_isin.get(h.get("isin") or "", [])
            elif h["asset_class"] != "Mutual Fund":
                matched_txs = groww_eq_by_isin.get(h.get("isin") or "", [])
            else:
                folio = _norm_folio(h.get("folio_no"))
                cand = cams_by_folio.get(folio, []) if folio else []
                if cand:
                    h_words = set(_norm_name(h["instrument_name"]).split())
                    by_name: Dict[str, List[Dict[str, Any]]] = {}
                    for c in cand:
                        by_name.setdefault(c["instrument_name"], []).append(c)
                    best_name = max(by_name.keys(), key=lambda nm: len(h_words & set(_norm_name(nm).split())))
                    matched_txs = by_name[best_name]
                elif h["source_system"] == "Paytm_PDF":
                    nm = _norm_name(h["instrument_name"])
                    matched_txs = [t for t in paytm_mf_txs if _norm_name(t["instrument_name"]) == nm]
                    if not matched_txs:
                        matched_txs = [t for t in cams_mf_txs if _norm_name(t["instrument_name"]) == nm]
                else:
                    nm = _norm_name(h["instrument_name"])
                    matched_txs = [t for t in groww_txs if t["asset_class"] == "Mutual Fund" and _norm_name(t["instrument_name"]) == nm]

            tx_cfs = _tx_to_cf(matched_txs)
            if tx_cfs:
                matched_cfs_by_platform[plat_label].extend(tx_cfs)
                matched_cur_by_platform[plat_label] += cur
            else:
                excluded_by_platform[plat_label].append(
                    {
                        "instrument_name": h["instrument_name"],
                        "platform": plat_label,
                        "asset_class": h["asset_class"],
                        "current_value": round(cur, 2),
                        "reason": "NO_MATCHING_CASHFLOWS",
                    }
                )

            cfs = list(tx_cfs)
            if cur > 0:
                cfs.append((today, cur))
            xirr_val = compute_xirr(cfs)
            buy_txs = [t for t in matched_txs if str(t.get("transaction_type") or "").upper() == "BUY"]
            first_dt = str(buy_txs[0]["execution_date"]) if buy_txs else None
            days_held = (today - date.fromisoformat(first_dt)).days if first_dt else None
            abs_ret = round(((cur - inv) / inv) * 100.0, 2) if inv > 0 else 0.0

            holding_xirrs.append(
                {
                    "instrument_name": h["instrument_name"],
                    "platform": plat_label,
                    "asset_class": h["asset_class"],
                    "invested_value": round(inv, 2),
                    "current_value": round(cur, 2),
                    "abs_return_pct": abs_ret,
                    "xirr_pct": xirr_val,
                    "first_buy_date": first_dt,
                    "days_held": days_held,
                }
            )
        holding_xirrs.sort(key=lambda x: x["current_value"], reverse=True)

        # Platform-level XIRR uses ONLY holdings with matching cashflows (excludes external/unmatched holdings)
        groww_cfs = list(matched_cfs_by_platform["Groww"]) + (
            [(today, matched_cur_by_platform["Groww"])] if matched_cur_by_platform["Groww"] > 0 else []
        )
        paytm_cfs = list(matched_cfs_by_platform["Paytm Money"]) + (
            [(today, matched_cur_by_platform["Paytm Money"])] if matched_cur_by_platform["Paytm Money"] > 0 else []
        )
        zerodha_cfs = list(matched_cfs_by_platform["Zerodha"]) + (
            [(today, matched_cur_by_platform["Zerodha"])] if matched_cur_by_platform["Zerodha"] > 0 else []
        )
        all_matched_cur = sum(matched_cur_by_platform.values())
        all_in_cfs = (
            list(matched_cfs_by_platform["Groww"])
            + list(matched_cfs_by_platform["Paytm Money"])
            + list(matched_cfs_by_platform["Zerodha"])
            + ([(today, all_matched_cur)] if all_matched_cur > 0 else [])
        )
        all_excluded = (
            excluded_by_platform["Groww"]
            + excluded_by_platform["Paytm Money"]
            + excluded_by_platform["Zerodha"]
        )

        # US Portfolio XIRR (USD)
        us_cfs: List[Tuple[date, float]] = []
        us_inv = 0.0
        us_cur = 0.0
        us_by_sym: Dict[str, List[Tuple[date, float]]] = {}
        us_sym_totals: Dict[str, Dict[str, float]] = {}

        for lot in us_lots:
            dt = date.fromisoformat(str(lot["acquired_date"]))
            cb = float(Decimal(str(lot["cost_basis"])))
            mv = float(Decimal(str(lot["market_value"])))
            sym = lot["symbol"]
            us_inv += cb
            us_cur += mv
            us_cfs.append((dt, -cb))
            us_by_sym.setdefault(sym, []).append((dt, -cb))
            t = us_sym_totals.setdefault(sym, {"invested": 0.0, "current": 0.0})
            t["invested"] += cb
            t["current"] += mv

        if us_cur > 0:
            us_cfs.append((today, us_cur))
        us_xirr = compute_xirr(us_cfs)

        us_positions_xirr = []
        for sym, cfs in us_by_sym.items():
            tot = us_sym_totals[sym]
            pos_cfs = list(cfs) + ([(today, tot["current"])] if tot["current"] > 0 else [])
            us_positions_xirr.append(
                {
                    "symbol": sym,
                    "invested_usd": round(tot["invested"], 2),
                    "current_usd": round(tot["current"], 2),
                    "abs_return_pct": round(((tot["current"] - tot["invested"]) / tot["invested"]) * 100.0, 2) if tot["invested"] > 0 else 0.0,
                    "xirr_pct": compute_xirr(pos_cfs),
                }
            )

        return {
            "as_of_date": today.isoformat(),
            "portfolio_in": {
                "invested": round(all_in_inv, 2),
                "current_value": round(all_in_cur, 2),
                "matched_current_value": round(all_matched_cur, 2),
                "excluded_value": round(sum(e["current_value"] for e in all_excluded), 2),
                "excluded_holdings_count": len(all_excluded),
                "abs_return_pct": round(((all_in_cur - all_in_inv) / all_in_inv) * 100.0, 2) if all_in_inv > 0 else 0.0,
                "xirr_pct": compute_xirr(all_in_cfs),
            },
            "by_platform_in": {
                "Groww": {
                    "invested": round(groww_inv, 2),
                    "current_value": round(groww_cur, 2),
                    "matched_current_value": round(matched_cur_by_platform["Groww"], 2),
                    "excluded_value": round(sum(e["current_value"] for e in excluded_by_platform["Groww"]), 2),
                    "excluded_holdings": excluded_by_platform["Groww"],
                    "abs_return_pct": round(((groww_cur - groww_inv) / groww_inv) * 100.0, 2) if groww_inv > 0 else 0.0,
                    "tx_xirr_pct": compute_xirr(groww_cfs),
                    "ledger_xirr_pct": _ledger_xirr("Groww", groww_cur),
                },
                "Paytm Money": {
                    "invested": round(paytm_inv, 2),
                    "current_value": round(paytm_cur, 2),
                    "matched_current_value": round(matched_cur_by_platform["Paytm Money"], 2),
                    "excluded_value": round(sum(e["current_value"] for e in excluded_by_platform["Paytm Money"]), 2),
                    "excluded_holdings": excluded_by_platform["Paytm Money"],
                    "ledger_excluded_mf_value": round(paytm_mf_cur, 2),
                    "abs_return_pct": round(((paytm_cur - paytm_inv) / paytm_inv) * 100.0, 2) if paytm_inv > 0 else 0.0,
                    "tx_xirr_pct": compute_xirr(paytm_cfs),
                    "ledger_xirr_pct": _ledger_xirr("Paytm Money", paytm_eq_cur),
                },
                "Zerodha": {
                    "invested": round(zerodha_inv, 2),
                    "current_value": round(zerodha_cur, 2),
                    "matched_current_value": round(matched_cur_by_platform["Zerodha"], 2),
                    "excluded_value": round(sum(e["current_value"] for e in excluded_by_platform["Zerodha"]), 2),
                    "excluded_holdings": excluded_by_platform["Zerodha"],
                    "abs_return_pct": round(((zerodha_cur - zerodha_inv) / zerodha_inv) * 100.0, 2) if zerodha_inv > 0 else 0.0,
                    "tx_xirr_pct": compute_xirr(zerodha_cfs),
                    "ledger_xirr_pct": None,
                },
            },
            "excluded_holdings": all_excluded,
            "portfolio_us": {
                "invested_usd": round(us_inv, 2),
                "current_value_usd": round(us_cur, 2),
                "abs_return_pct": round(((us_cur - us_inv) / us_inv) * 100.0, 2) if us_inv > 0 else 0.0,
                "xirr_pct": us_xirr,
                "by_symbol": us_positions_xirr,
            },
            "holdings": holding_xirrs,
        }
    finally:
        conn.close()


def get_cashflow_reconciliation(user_id: int = 1) -> Dict[str, Any]:
    """3-Way Cashflow Audit: Bank Statements <-> Broker Fund Ledgers <-> Holdings."""
    conn = get_connection()
    try:
        bank_rows = conn.execute(
            "SELECT * FROM bank_transactions WHERE user_id = ? ORDER BY transaction_date DESC, id DESC",
            (user_id,),
        ).fetchall()

        ledger_rows = conn.execute(
            "SELECT * FROM broker_fund_ledger WHERE user_id = ? ORDER BY transaction_date ASC, id ASC",
            (user_id,),
        ).fetchall()

        from app.foundation import load_current_holdings

        holdings, _, _ = load_current_holdings(conn, user_id)

        # Leg 2: Broker Fund Ledgers (Groww & Paytm Money)
        broker_summary: Dict[str, Dict[str, Any]] = {}
        ledger_deposits: List[Dict[str, Any]] = []
        for r in ledger_rows:
            plat = r["source_platform"]
            b = broker_summary.setdefault(
                plat,
                {
                    "platform": plat,
                    "deposits": 0.0,
                    "withdrawals": 0.0,
                    "net_cash_in": 0.0,
                    "latest_balance": 0.0,
                    "entries_count": 0,
                },
            )
            kind = _classify_ledger_cashflow(r)
            cr = float(Decimal(str(r["credit"])))
            dr = float(Decimal(str(r["debit"])))
            bal = float(Decimal(str(r["balance"])))
            b["entries_count"] += 1
            b["latest_balance"] = bal

            if kind == "DEPOSIT" and cr > 0:
                b["deposits"] += cr
                ledger_deposits.append({"platform": plat, "date": str(r["transaction_date"]), "amount": cr, "type": "DEPOSIT", "matched": False})
            elif kind == "WITHDRAWAL" and dr > 0:
                b["withdrawals"] += dr
                ledger_deposits.append({"platform": plat, "date": str(r["transaction_date"]), "amount": dr, "type": "WITHDRAWAL", "matched": False})

        for b in broker_summary.values():
            b["deposits"] = round(b["deposits"], 2)
            b["withdrawals"] = round(b["withdrawals"], 2)
            b["net_cash_in"] = round(b["deposits"] - b["withdrawals"], 2)
            b["latest_balance"] = round(b["latest_balance"], 2)

        # Also load MF BUY/SELL and IPO/Bond BUY transactions (direct UPI/ASBA payments bypass Broker Stocks Wallet)
        from app.foundation import EXECUTED_ORDER_SQL

        direct_orders = conn.execute(
            f"""
            SELECT source_system, asset_class, transaction_type, execution_date, gross_amount, instrument_name
            FROM consolidated_transactions
            WHERE user_id = ? AND market = 'IN'
              AND {EXECUTED_ORDER_SQL}
              AND (
                (asset_class = 'Mutual Fund' AND transaction_type IN ('BUY', 'SELL') AND source_system IN ('Groww', 'Paytm_PDF', 'CAMS_PDF', 'CAMS_XLS'))
                OR (asset_class IN ('Equity', 'Bond') AND transaction_type = 'BUY' AND source_system IN ('Groww', 'Paytm_EQ', 'Zerodha'))
              )
            ORDER BY execution_date ASC
            """,
            (user_id,),
        ).fetchall()
        mf_buy_pool = [
            {
                "platform": "Paytm Money" if r["source_system"] == "Paytm_PDF" else ("Groww" if r["source_system"] == "Groww" else "Mutual Fund / RTA"),
                "date": str(r["execution_date"]),
                "amount": float(Decimal(str(r["gross_amount"]))),
                "matched": False,
            }
            for r in direct_orders
            if r["asset_class"] == "Mutual Fund" and r["transaction_type"] == "BUY"
        ]
        mf_sell_pool = [
            {
                "date": str(r["execution_date"]),
                "amount": float(Decimal(str(r["gross_amount"]))),
                "matched": False,
            }
            for r in direct_orders
            if r["asset_class"] == "Mutual Fund" and r["transaction_type"] == "SELL"
        ]
        ipo_bond_pool = [
            {
                "date": str(r["execution_date"]),
                "amount": float(Decimal(str(r["gross_amount"]))),
                "matched": False,
            }
            for r in direct_orders
            if r["asset_class"] in ("Equity", "Bond") and r["transaction_type"] == "BUY"
        ]

        # Build pool of bank REVERSAL credits so failed/reversed UPI debits are marked SETTLED
        import re as _re

        def _extract_refs(text: str) -> set[str]:
            return set(_re.findall(r"\b\d{10,16}\b", text or ""))

        reversal_pool = [
            {
                "bank_name": bt["bank_name"],
                "date": str(bt["transaction_date"]),
                "amount": float(Decimal(str(bt["credit"]))),
                "refs": _extract_refs(str(bt["narration"] or "")) | _extract_refs(str(bt.get("reference_no") or "")),
                "matched": False,
            }
            for bt in bank_rows
            if bt["category"] == "REVERSAL" and float(Decimal(str(bt["credit"]))) > 0
        ]

        # Pre-pass 1: exact reference number match across ALL BROKER_TRANSFER debits first
        # so an unrelated debit never steals a reversal via fuzzy date matching.
        reversed_bt_ids: set[int] = set()
        for bt in bank_rows:
            if bt["category"] != "BROKER_TRANSFER":
                continue
            dr = float(Decimal(str(bt["debit"])))
            if dr <= 0:
                continue
            bt_refs = _extract_refs(str(bt["narration"] or "")) | _extract_refs(str(bt.get("reference_no") or ""))
            if not bt_refs:
                continue
            for rv in reversal_pool:
                if rv["matched"] or abs(rv["amount"] - dr) >= 0.05:
                    continue
                if bt_refs & rv["refs"]:
                    rv["matched"] = True
                    reversed_bt_ids.add(bt["id"])
                    break

        # Pre-pass 2: same bank + same amount + reversal on or after debit (0..7 days)
        for bt in bank_rows:
            if bt["category"] != "BROKER_TRANSFER" or bt["id"] in reversed_bt_ids:
                continue
            dr = float(Decimal(str(bt["debit"])))
            if dr <= 0:
                continue
            b_dt = date.fromisoformat(str(bt["transaction_date"]))
            for rv in reversal_pool:
                if rv["matched"] or rv["bank_name"] != bt["bank_name"] or abs(rv["amount"] - dr) >= 0.05:
                    continue
                r_dt = date.fromisoformat(rv["date"])
                if 0 <= (r_dt - b_dt).days <= 7:
                    rv["matched"] = True
                    reversed_bt_ids.add(bt["id"])
                    break

        # Leg 1: Bank Transactions matching Broker Transfers (Wallet OR Direct MF SIP/Lumpsum)
        bank_to_brokers = 0.0
        bank_from_brokers = 0.0
        bank_dividends = 0.0
        matched_transfers = 0
        unmatched_bank_transfers = 0
        transfer_items: List[Dict[str, Any]] = []

        for bt in bank_rows:
            dr = float(Decimal(str(bt["debit"])))
            cr = float(Decimal(str(bt["credit"])))
            cat = bt["category"]
            if cat == "DIVIDEND":
                bank_dividends += cr
            elif cat == "BROKER_TRANSFER":
                amt = dr if dr > 0 else cr
                ttype = "DEPOSIT" if dr > 0 else "WITHDRAWAL"
                b_dt = date.fromisoformat(str(bt["transaction_date"]))
                plat = bt.get("matched_platform")

                if bt["id"] in reversed_bt_ids:
                    transfer_items.append(
                        {
                            "bank_name": bt["bank_name"],
                            "date": str(bt["transaction_date"]),
                            "platform": plat or "Unknown",
                            "direction": "TO_BROKER",
                            "amount": round(amt, 2),
                            "narration": bt["narration"],
                            "status": "SETTLED",
                        }
                    )
                    continue

                bank_to_brokers += dr
                bank_from_brokers += cr

                match_found = False
                for ld in ledger_deposits:
                    if ld["matched"] or ld["type"] != ttype:
                        continue
                    if plat and ld["platform"] != plat:
                        continue
                    if abs(ld["amount"] - amt) <= 1.0:
                        l_dt = date.fromisoformat(ld["date"])
                        if abs((l_dt - b_dt).days) <= 3:
                            ld["matched"] = True
                            match_found = True
                            break

                # Fallback 1: direct UPI MF purchase (ICCL/Groww/Paytm MF) matched to MF BUY order
                # Allow 0.02% tolerance (min ₹2) to account for 0.005% RTA stamp duty deducted from gross_amount
                if not match_found and dr > 0:
                    tol = max(2.0, amt * 0.0002)
                    for mf in mf_buy_pool:
                        if mf["matched"]:
                            continue
                        if abs(mf["amount"] - amt) <= tol:
                            m_dt = date.fromisoformat(mf["date"])
                            if abs((m_dt - b_dt).days) <= 5:
                                mf["matched"] = True
                                match_found = True
                                break

                # Fallback 2: IPO / Bond / NCD / NFO ASBA or UPI purchase matched to Equity/Bond BUY order
                if not match_found and dr > 0 and plat in ("IPO / Bond", "Mutual Fund / RTA"):
                    for ib in ipo_bond_pool:
                        if ib["matched"]:
                            continue
                        if abs(ib["amount"] - amt) <= 5.0:
                            i_dt = date.fromisoformat(ib["date"])
                            if abs((i_dt - b_dt).days) <= 5:
                                ib["matched"] = True
                                match_found = True
                                break

                # Fallback 3: MF redemption credit matched to MF SELL order (T+2 to T+5 settlement)
                if not match_found and cr > 0 and plat == "Mutual Fund / RTA":
                    tol = max(2.0, amt * 0.0002)
                    for ms in mf_sell_pool:
                        if ms["matched"]:
                            continue
                        if abs(ms["amount"] - amt) <= tol:
                            m_dt = date.fromisoformat(ms["date"])
                            if abs((b_dt - m_dt).days) <= 6:
                                ms["matched"] = True
                                match_found = True
                                break

                if match_found:
                    matched_transfers += 1
                else:
                    unmatched_bank_transfers += 1

                transfer_items.append(
                    {
                        "bank_name": bt["bank_name"],
                        "date": str(bt["transaction_date"]),
                        "platform": plat or "Unknown",
                        "direction": "TO_BROKER" if dr > 0 else "FROM_BROKER",
                        "amount": round(amt, 2),
                        "narration": bt["narration"],
                        "status": "MATCHED" if match_found else "UNMATCHED",
                    }
                )

        # Post-pass: if an unmatched TO_BROKER debit is later returned by the same platform
        # as an unmatched FROM_BROKER credit of the exact same amount (e.g. refund/unallotted IPO), mark both SETTLED
        for out_item in transfer_items:
            if out_item["status"] != "UNMATCHED" or out_item["direction"] != "TO_BROKER":
                continue
            out_dt = date.fromisoformat(out_item["date"])
            for in_item in transfer_items:
                if in_item["status"] != "UNMATCHED" or in_item["direction"] != "FROM_BROKER":
                    continue
                if in_item["platform"] != out_item["platform"]:
                    continue
                if abs(float(in_item["amount"]) - float(out_item["amount"])) < 0.05:
                    in_dt = date.fromisoformat(in_item["date"])
                    if 0 <= (in_dt - out_dt).days <= 90:
                        out_item["status"] = "SETTLED"
                        in_item["status"] = "SETTLED"
                        unmatched_bank_transfers = max(0, unmatched_bank_transfers - 2)
                        break

        # Leg 3: Holdings totals
        total_invested = sum((float(Decimal(str(h["invested_value"]))) for h in holdings), 0.0)
        total_current = sum((float(Decimal(str(h["current_value"]))) for h in holdings), 0.0)
        total_idle_cash = sum(b["latest_balance"] for b in broker_summary.values())
        total_ledger_net = sum(b["net_cash_in"] for b in broker_summary.values())

        return {
            "has_bank_statements": len(bank_rows) > 0,
            "leg1_bank": {
                "bank_rows_count": len(bank_rows),
                "transfers_to_brokers": round(bank_to_brokers, 2),
                "transfers_from_brokers": round(bank_from_brokers, 2),
                "net_bank_outflow": round(bank_to_brokers - bank_from_brokers, 2),
                "dividends_received": round(bank_dividends, 2),
                "matched_transfers": matched_transfers,
                "unmatched_transfers": unmatched_bank_transfers,
            },
            "leg2_broker_ledgers": {
                "total_deposits": round(sum(b["deposits"] for b in broker_summary.values()), 2),
                "total_withdrawals": round(sum(b["withdrawals"] for b in broker_summary.values()), 2),
                "net_cash_deposited": round(total_ledger_net, 2),
                "total_idle_cash": round(total_idle_cash, 2),
                "by_platform": list(broker_summary.values()),
            },
            "leg3_holdings": {
                "total_invested": round(total_invested, 2),
                "total_current_value": round(total_current, 2),
                "portfolio_plus_cash": round(total_current + total_idle_cash, 2),
            },
            "transfer_items": transfer_items,
        }
    finally:
        conn.close()


_EPFO_INTEREST_RATES: Dict[str, float] = {
    "FY 2012-13": 8.50,
    "FY 2013-14": 8.75,
    "FY 2014-15": 8.75,
    "FY 2015-16": 8.80,
    "FY 2016-17": 8.65,
    "FY 2017-18": 8.55,
    "FY 2018-19": 8.65,
    "FY 2019-20": 8.50,
    "FY 2020-21": 8.50,
    "FY 2021-22": 8.10,
    "FY 2022-23": 8.15,
    "FY 2023-24": 8.25,
    "FY 2024-25": 8.25,
    "FY 2025-26": 8.25,
    "FY 2026-27": 8.25,
}


def _fy_month_index(fy: str, tx_date: str) -> int:
    try:
        y = int(tx_date[:4])
        m = int(tx_date[5:7])
        fy_start = int(fy[3:7])
        return max(0, min(11, (y - fy_start) * 12 + (m - 4)))
    except Exception as exc:
        logger.warning("Invalid EPF tx_date %r for %s; defaulting to month index 0: %s", tx_date, fy, exc)
        return 0


def _compute_epf_interest_audit(entries: List[Dict[str, Any]], as_of: date) -> Dict[str, Any]:
    """Validate credited EPF interest per FY against EPFO's monthly opening-balance formula."""
    if not entries:
        return {
            "summary": {
                "total_actual_interest": 0.0,
                "total_expected_completed": 0.0,
                "pending_interest_amount": 0.0,
                "pending_fys": [],
                "matched_fys_count": 0,
                "variance_fys_count": 0,
                "ongoing_ytd_accrued": 0.0,
            },
            "rows": [],
        }

    cur_fy_start = as_of.year if as_of.month >= 4 else as_of.year - 1
    cur_fy = f"FY {cur_fy_start}-{(cur_fy_start + 1) % 100:02d}"
    cur_month_idx = (as_of.year - cur_fy_start) * 12 + (as_of.month - 4)

    # Map sending Member ID -> earliest principal TRANSFER_IN date on receiving account
    # so mid-year transfers don't double-count the 1-month settlement overlap.
    tr_in_date_by_old_mid: Dict[str, str] = {}
    by_mid: Dict[str, List[Dict[str, Any]]] = {}
    for e in entries:
        by_mid.setdefault(e["member_id"], []).append(e)
        if e["tx_type"] == "TRANSFER_IN" and "INTEREST" not in e["particulars"].upper():
            m_old = re.search(r"Old\s*Member\s*Id[-\s]*:\s*([A-Z0-9/\-]+)", e["particulars"], re.I)
            if m_old:
                old_mid = m_old.group(1).strip()
                dt = e["transaction_date"]
                if old_mid not in tr_in_date_by_old_mid or dt < tr_in_date_by_old_mid[old_mid]:
                    tr_in_date_by_old_mid[old_mid] = dt

    all_fys = sorted({e["financial_year"] for e in entries})
    fy_agg: Dict[str, Dict[str, Any]] = {
        fy: {
            "actual_interest": 0.0,
            "transfer_interest": 0.0,
            "expected_interest": 0.0,
            "has_transfer_event": False,
        }
        for fy in all_fys
    }

    for mid, m_entries in by_mid.items():
        m_fys = sorted({e["financial_year"] for e in m_entries})
        bal = 0.0
        for fy in m_fys:
            rate = _EPFO_INTEREST_RATES.get(fy, 8.25)
            monthly_net = [0.0] * 12
            actual_int = 0.0
            tr_int = 0.0
            has_transfer = False
            for e in m_entries:
                if e["financial_year"] != fy:
                    continue
                if e["tx_type"] == "INTEREST":
                    actual_int += e["ee_deposit"] + e["er_deposit"]
                    continue
                if e["tx_type"] in ("TRANSFER_IN", "TRANSFER_OUT"):
                    has_transfer = True
                if e["tx_type"] == "TRANSFER_IN" and "INTEREST" in e["particulars"].upper():
                    tr_int += e["ee_deposit"] + e["er_deposit"]
                tx_dt = e["transaction_date"]
                if e["tx_type"] == "TRANSFER_OUT" and mid in tr_in_date_by_old_mid:
                    if tr_in_date_by_old_mid[mid] < tx_dt:
                        tx_dt = tr_in_date_by_old_mid[mid]
                idx = _fy_month_index(fy, tx_dt)
                net = (e["ee_deposit"] + e["er_deposit"]) - (e["ee_withdrawal"] + e["er_withdrawal"])
                monthly_net[idx] += net

            months_to_accrue = (
                max(0, min(12, cur_month_idx + 1)) if fy == cur_fy else 12
            )
            exp = 0.0
            for m in range(12):
                if m < months_to_accrue and bal > 0:
                    exp += bal * (rate / 1200.0)
                bal += monthly_net[m]
                if -1.0 < bal < 1.0:
                    bal = 0.0
            if fy == cur_fy:
                bal += actual_int
            else:
                bal += actual_int if actual_int > 0 else exp

            fy_agg[fy]["actual_interest"] += actual_int
            fy_agg[fy]["transfer_interest"] += tr_int
            fy_agg[fy]["expected_interest"] += exp
            if has_transfer:
                fy_agg[fy]["has_transfer_event"] = True

    rows: List[Dict[str, Any]] = []
    pending_fys: List[str] = []
    pending_amt = 0.0
    total_actual = 0.0
    total_exp_completed = 0.0
    matched_count = 0
    variance_count = 0
    ongoing_ytd = 0.0

    for fy in all_fys:
        rate = _EPFO_INTEREST_RATES.get(fy, 8.25)
        a = fy_agg[fy]
        actual = round(a["actual_interest"], 2)
        expected = round(a["expected_interest"], 2)
        tr_int = round(a["transfer_interest"], 2)
        diff = round(actual - expected, 2)
        is_ongoing = fy == cur_fy

        total_actual += actual
        if is_ongoing:
            ongoing_ytd += expected
            status = "ONGOING_FY"
            note = f"Current ongoing FY — provisional YTD interest accrued through {as_of.strftime('%b %Y')}."
        elif actual == 0.0 and expected >= 10.0:
            total_exp_completed += expected
            status = "PENDING_CREDIT"
            pending_fys.append(fy)
            pending_amt += expected
            note = f"FY interest ({rate:.2f}%) not yet credited in uploaded passbook."
        elif abs(diff) <= 50.0:
            total_exp_completed += expected
            status = "MATCHED"
            matched_count += 1
            note = "Matches EPFO monthly opening-balance formula."
        elif a["has_transfer_event"]:
            total_exp_completed += expected
            status = "TRANSFER_TIMING"
            note = (
                f"Mid-year EPF transfer settlement timing (₹{tr_int:,.2f} interest settled via Transfer-In)."
                if tr_int > 0
                else "Mid-year EPF transfer settlement timing between old and new Member IDs."
            )
        else:
            total_exp_completed += expected
            status = "VARIANCE"
            variance_count += 1
            note = "Difference between passbook interest and expected monthly calculation."

        rows.append(
            {
                "financial_year": fy,
                "rate_pct": rate,
                "actual_interest": actual,
                "expected_interest": expected,
                "transfer_interest": tr_int,
                "difference": diff,
                "status": status,
                "note": note,
            }
        )

    return {
        "summary": {
            "total_actual_interest": round(total_actual, 2),
            "total_expected_completed": round(total_exp_completed, 2),
            "pending_interest_amount": round(pending_amt, 2),
            "pending_fys": pending_fys,
            "matched_fys_count": matched_count,
            "variance_fys_count": variance_count,
            "ongoing_ytd_accrued": round(ongoing_ytd, 2),
        },
        "rows": rows,
    }


def _load_epf_entries_raw(conn, user_id: int) -> List[Dict[str, Any]]:
    """Load deduplicated, unmasked EPF passbook entries for server-side calculations."""
    raw_rows = [
        dict(r)
        for r in conn.execute(
            """
            SELECT * FROM epf_passbook_entries
            WHERE user_id = ?
            ORDER BY transaction_date ASC, id ASC
            """,
            (user_id,),
        ).fetchall()
    ]
    if not raw_rows:
        return []

    seen_keys: set[tuple] = set()
    entries: List[Dict[str, Any]] = []
    for r in raw_rows:
        k = (
            r["member_id"],
            r["financial_year"],
            r["wage_month"] or "",
            str(r["transaction_date"]),
            r["tx_type"],
            (r["particulars"] or "").strip(),
            float(Decimal(str(r["ee_deposit"]))),
            float(Decimal(str(r["er_deposit"]))),
            float(Decimal(str(r["ee_withdrawal"]))),
            float(Decimal(str(r["er_withdrawal"]))),
        )
        if k in seen_keys:
            continue
        seen_keys.add(k)
        entries.append(
            {
                "id": r["id"],
                "uan": r["uan"] or "",
                "member_id": r["member_id"],
                "company_name": r["company_name"],
                "financial_year": r["financial_year"],
                "wage_month": r["wage_month"] or "",
                "transaction_date": str(r["transaction_date"]),
                "particulars": r["particulars"],
                "tx_type": r["tx_type"],
                "ee_deposit": float(Decimal(str(r["ee_deposit"]))),
                "er_deposit": float(Decimal(str(r["er_deposit"]))),
                "eps_contribution": float(Decimal(str(r["eps_contribution"]))),
                "ee_withdrawal": float(Decimal(str(r["ee_withdrawal"]))),
                "er_withdrawal": float(Decimal(str(r["er_withdrawal"]))),
            }
        )
    return entries


def load_epf_entries(user_id: int = 1) -> List[Dict[str, Any]]:
    """Return unmasked, deduplicated EPF entries for internal backend engines only.

    Do NOT return this list directly from an API endpoint; mask at the response boundary.
    """
    conn = get_connection()
    try:
        return _load_epf_entries_raw(conn, user_id)
    finally:
        conn.close()


def get_epf_summary(user_id: int = 1) -> Dict[str, Any]:
    """Consolidated EPF statement across multiple employers, Member IDs, and financial years."""
    conn = get_connection()
    try:
        entries = _load_epf_entries_raw(conn, user_id)
        if not entries:
            return {
                "has_epf": False,
                "summary": {
                    "net_epf_balance": 0.0,
                    "total_ee_contrib": 0.0,
                    "total_er_contrib": 0.0,
                    "total_interest": 0.0,
                    "total_eps_pension": 0.0,
                    "total_withdrawals": 0.0,
                    "total_transfers_in": 0.0,
                    "total_transfers_out": 0.0,
                    "unmatched_transfer_gap": 0.0,
                    "companies_count": 0,
                    "entries_count": 0,
                },
                "by_company": [],
                "by_fy": [],
                "entries": [],
                "transfer_audit": {
                    "transfers": [],
                    "matched_count": 0,
                    "mismatch_count": 0,
                    "missing_source_count": 0,
                    "missing_dest_count": 0,
                    "matched_amount": 0.0,
                    "unpaired_amount": 0.0,
                    "missing_fys": [],
                },
                "interest_audit": _compute_epf_interest_audit([], date.today()),
            }

        # Pre-scan TRANSFER_IN entries to identify Old Member IDs (used to pair outgoing Claims / Para 43 transfers)
        transfer_in_groups: Dict[Tuple[str, str], Dict[str, Any]] = {}
        transfer_in_from_mids: set[str] = set()
        member_company_map: Dict[str, str] = {}

        for e in entries:
            member_company_map.setdefault(e["member_id"], e["company_name"])
            if e["tx_type"] == "TRANSFER_IN":
                m_old = re.search(r"Old\s*Member\s*Id[-\s]*:\s*([A-Z0-9/\-]+)", e["particulars"], re.I)
                from_mid = m_old.group(1).strip() if m_old else "UNKNOWN"
                to_mid = e["member_id"]
                transfer_in_from_mids.add(from_mid)
                grp = transfer_in_groups.setdefault(
                    (from_mid, to_mid),
                    {
                        "from_member_id": from_mid,
                        "to_member_id": to_mid,
                        "to_company": e["company_name"],
                        "transfer_in_principal": 0.0,
                        "transfer_in_interest": 0.0,
                        "transfer_in_total": 0.0,
                        "transfer_in_dates": [],
                    },
                )
                amt = e["ee_deposit"] + e["er_deposit"]
                if "INTEREST" in e["particulars"].upper():
                    grp["transfer_in_interest"] += amt
                else:
                    grp["transfer_in_principal"] += amt
                grp["transfer_in_total"] += amt
                if e["transaction_date"] not in grp["transfer_in_dates"]:
                    grp["transfer_in_dates"].append(e["transaction_date"])

        # Reclassify Para 43(1)(i) or paired Claim entries as TRANSFER_OUT
        for e in entries:
            if e["tx_type"] == "WITHDRAWAL":
                u_part = e["particulars"].upper()
                if "PARA 43" in u_part or ("CLAIM" in u_part and e["member_id"] in transfer_in_from_mids):
                    e["tx_type"] = "TRANSFER_OUT"

        by_company: Dict[str, Dict[str, Any]] = {}
        by_fy: Dict[str, Dict[str, Any]] = {}

        tot_ee = 0.0
        tot_er = 0.0
        tot_int = 0.0
        tot_eps = 0.0
        tot_wdl = 0.0
        tot_tr_in = 0.0
        tot_tr_out = 0.0

        for e in entries:
            mid = e["member_id"]
            fy = e["financial_year"]
            tt = e["tx_type"]
            ee_d, er_d = e["ee_deposit"], e["er_deposit"]
            ee_w, er_w = e["ee_withdrawal"], e["er_withdrawal"]
            eps = e["eps_contribution"]

            comp = by_company.setdefault(
                mid,
                {
                    "member_id": mid,
                    "company_name": e["company_name"],
                    "uan": e["uan"],
                    "fys_set": set(),
                    "ee_contrib": 0.0,
                    "er_contrib": 0.0,
                    "interest": 0.0,
                    "transfers_in": 0.0,
                    "transfers_out": 0.0,
                    "withdrawals": 0.0,
                    "eps_pension": 0.0,
                    "closing_balance": 0.0,
                },
            )
            if not comp["uan"] and e["uan"]:
                comp["uan"] = e["uan"]
            comp["fys_set"].add(fy)

            fy_row = by_fy.setdefault(
                fy,
                {
                    "financial_year": fy,
                    "ee_contrib": 0.0,
                    "er_contrib": 0.0,
                    "interest": 0.0,
                    "transfers_in": 0.0,
                    "transfers_out": 0.0,
                    "withdrawals": 0.0,
                    "eps_pension": 0.0,
                    "net_change": 0.0,
                },
            )

            if tt == "CONTRIBUTION":
                comp["ee_contrib"] += ee_d
                comp["er_contrib"] += er_d
                fy_row["ee_contrib"] += ee_d
                fy_row["er_contrib"] += er_d
                tot_ee += ee_d
                tot_er += er_d
            elif tt == "INTEREST":
                amt = ee_d + er_d
                comp["interest"] += amt
                fy_row["interest"] += amt
                tot_int += amt
            elif tt == "TRANSFER_IN":
                amt = ee_d + er_d
                comp["transfers_in"] += amt
                fy_row["transfers_in"] += amt
                tot_tr_in += amt
            elif tt == "TRANSFER_OUT":
                amt = ee_w + er_w
                comp["transfers_out"] += amt
                fy_row["transfers_out"] += amt
                tot_tr_out += amt
            elif tt == "WITHDRAWAL":
                amt = ee_w + er_w
                comp["withdrawals"] += amt
                fy_row["withdrawals"] += amt
                tot_wdl += amt

            comp["eps_pension"] += eps
            fy_row["eps_pension"] += eps
            tot_eps += eps

            net_delta = (ee_d + er_d) - (ee_w + er_w)
            comp["closing_balance"] += net_delta
            fy_row["net_change"] += net_delta

        companies_list: List[Dict[str, Any]] = []
        for c in by_company.values():
            cb = round(c["closing_balance"], 2)
            if (c["transfers_out"] > 0 and cb <= 1.0) or c["member_id"] in transfer_in_from_mids:
                status = "TRANSFERRED"
            elif c["withdrawals"] > 0 and cb <= 1.0:
                status = "SETTLED"
            else:
                status = "ACTIVE"
            companies_list.append(
                {
                    "member_id": c["member_id"],
                    "company_name": c["company_name"],
                    "uan": c["uan"],
                    "fys_covered": sorted(c["fys_set"]),
                    "ee_contrib": round(c["ee_contrib"], 2),
                    "er_contrib": round(c["er_contrib"], 2),
                    "interest": round(c["interest"], 2),
                    "transfers_in": round(c["transfers_in"], 2),
                    "transfers_out": round(c["transfers_out"], 2),
                    "withdrawals": round(c["withdrawals"], 2),
                    "eps_pension": round(c["eps_pension"], 2),
                    "closing_balance": cb,
                    "status": status,
                }
            )
        companies_list.sort(key=lambda x: (x["status"] != "ACTIVE", -x["closing_balance"]))

        fy_list: List[Dict[str, Any]] = []
        running_bal = 0.0
        for fy_key in sorted(by_fy.keys()):
            f = by_fy[fy_key]
            running_bal += f["net_change"]
            fy_list.append(
                {
                    "financial_year": fy_key,
                    "ee_contrib": round(f["ee_contrib"], 2),
                    "er_contrib": round(f["er_contrib"], 2),
                    "interest": round(f["interest"], 2),
                    "transfers_in": round(f["transfers_in"], 2),
                    "transfers_out": round(f["transfers_out"], 2),
                    "withdrawals": round(f["withdrawals"], 2),
                    "eps_pension": round(f["eps_pension"], 2),
                    "net_change": round(f["net_change"], 2),
                    "closing_balance": round(running_bal, 2),
                }
            )

        # Build Transfer Reconciliation Audit & FY Coverage Check
        outgoing_by_mid: Dict[str, Dict[str, Any]] = {}
        for e in entries:
            if e["tx_type"] == "TRANSFER_OUT":
                mid = e["member_id"]
                out_row = outgoing_by_mid.setdefault(
                    mid,
                    {
                        "member_id": mid,
                        "company_name": e["company_name"],
                        "amount": 0.0,
                        "dates": [],
                    },
                )
                out_row["amount"] += e["ee_withdrawal"] + e["er_withdrawal"]
                if e["transaction_date"] not in out_row["dates"]:
                    out_row["dates"].append(e["transaction_date"])

        transfers_audit_list: List[Dict[str, Any]] = []
        matched_out_mids: set[str] = set()
        for (from_mid, to_mid), grp in transfer_in_groups.items():
            out_info = outgoing_by_mid.get(from_mid)
            tr_in_total = round(grp["transfer_in_total"], 2)
            tr_out_amt = round(out_info["amount"], 2) if out_info else 0.0
            source_corpus = (
                round(by_company[from_mid]["closing_balance"], 2)
                if (not out_info and from_mid in by_company)
                else 0.0
            )

            if out_info:
                diff = round(tr_out_amt - tr_in_total, 2)
                matched_out_mids.add(from_mid)
                if abs(diff) <= 1.0:
                    status = "MATCHED"
                    note = "Transfer out matches transfer in (principal + interest) to the rupee."
                else:
                    status = "MISMATCH"
                    note = f"Transfer out ({tr_out_amt:,.2f}) differs from transfer in ({tr_in_total:,.2f})."
            else:
                if from_mid in member_company_map:
                    last_fy = sorted(by_company[from_mid]["fys_set"])[-1] if by_company.get(from_mid, {}).get("fys_set") else "earlier FY"
                    diff = round(source_corpus - tr_in_total, 2)
                    status = "MISSING_SOURCE"
                    note = (
                        f"Passbook uploaded through {last_fy} (₹{source_corpus:,.2f} verified), "
                        f"missing transfer-out entry (₹{abs(diff):,.2f} gap, likely FY interest before transfer)."
                    )
                else:
                    diff = round(0.0 - tr_in_total, 2)
                    status = "MISSING_SOURCE"
                    note = f"Sending employer passbook ({mask_identifier(from_mid) or from_mid}) not uploaded yet."

            transfers_audit_list.append(
                {
                    "from_member_id": from_mid,
                    "from_company": member_company_map.get(from_mid, "Missing Passbook"),
                    "to_member_id": to_mid,
                    "to_company": grp["to_company"],
                    "transfer_out_amount": tr_out_amt,
                    "source_corpus_amount": source_corpus,
                    "transfer_out_date": out_info["dates"][0] if out_info and out_info["dates"] else None,
                    "transfer_in_principal": round(grp["transfer_in_principal"], 2),
                    "transfer_in_interest": round(grp["transfer_in_interest"], 2),
                    "transfer_in_total": tr_in_total,
                    "transfer_in_dates": sorted(grp["transfer_in_dates"]),
                    "diff": diff,
                    "status": status,
                    "note": note,
                }
            )

        for from_mid, out_info in outgoing_by_mid.items():
            if from_mid not in matched_out_mids:
                tr_out_amt = round(out_info["amount"], 2)
                transfers_audit_list.append(
                    {
                        "from_member_id": from_mid,
                        "from_company": out_info["company_name"],
                        "to_member_id": "UNKNOWN",
                        "to_company": "Missing Receiving Passbook",
                        "transfer_out_amount": tr_out_amt,
                        "source_corpus_amount": 0.0,
                        "transfer_out_date": out_info["dates"][0] if out_info["dates"] else None,
                        "transfer_in_principal": 0.0,
                        "transfer_in_interest": 0.0,
                        "transfer_in_total": 0.0,
                        "transfer_in_dates": [],
                        "diff": tr_out_amt,
                        "status": "MISSING_DESTINATION",
                        "note": "Receiving employer passbook for this transfer out is not uploaded yet.",
                    }
                )

        # Check for missing FYs between earliest and latest FY per employer
        missing_fys: List[Dict[str, str]] = []
        for c in companies_list:
            years = []
            for fy_str in c["fys_covered"]:
                m_yr = re.search(r"(\d{4})", fy_str)
                if m_yr:
                    years.append(int(m_yr.group(1)))
            if len(years) >= 2:
                y_min, y_max = min(years), max(years)
                y_set = set(years)
                for y in range(y_min, y_max + 1):
                    if y not in y_set:
                        missing_fys.append(
                            {
                                "member_id": c["member_id"],
                                "company_name": c["company_name"],
                                "expected_fy": f"FY {y}-{(y + 1) % 100:02d}",
                            }
                        )

        matched_count = sum(1 for t in transfers_audit_list if t["status"] == "MATCHED")
        mismatch_count = sum(1 for t in transfers_audit_list if t["status"] == "MISMATCH")
        missing_source_count = sum(1 for t in transfers_audit_list if t["status"] == "MISSING_SOURCE")
        missing_dest_count = sum(1 for t in transfers_audit_list if t["status"] == "MISSING_DESTINATION")
        matched_amount = round(sum(t["transfer_in_total"] for t in transfers_audit_list if t["status"] == "MATCHED"), 2)
        unpaired_amount = round(
            sum(abs(t["diff"]) for t in transfers_audit_list if t["status"] != "MATCHED"), 2
        )

        # Exclude pre-transfer balances of accounts already marked TRANSFERRED via a downstream TRANSFER_IN
        net_epf_balance = round(
            sum(c["closing_balance"] for c in companies_list if c["status"] != "TRANSFERRED"), 2
        )
        interest_audit = _compute_epf_interest_audit(entries, date.today())

        # Mask sensitive EPF identifiers (UAN & Member ID) at the API response boundary
        masked_companies = [
            {
                **c,
                "member_id": mask_identifier(c["member_id"]) or "",
                "uan": mask_identifier(c["uan"]) or "",
            }
            for c in companies_list
        ]
        masked_transfers = [
            {
                **t,
                "from_member_id": mask_identifier(t["from_member_id"]) or "",
                "to_member_id": mask_identifier(t["to_member_id"]) or "",
            }
            for t in transfers_audit_list
        ]
        masked_missing_fys = [
            {
                **m,
                "member_id": mask_identifier(m["member_id"]) or "",
            }
            for m in missing_fys
        ]
        masked_entries = mask_epf_entries_for_output(list(reversed(entries)))

        return {
            "has_epf": True,
            "summary": {
                "net_epf_balance": net_epf_balance,
                "total_ee_contrib": round(tot_ee, 2),
                "total_er_contrib": round(tot_er, 2),
                "total_interest": round(tot_int, 2),
                "total_eps_pension": round(tot_eps, 2),
                "total_withdrawals": round(tot_wdl, 2),
                "total_transfers_in": round(tot_tr_in, 2),
                "total_transfers_out": round(tot_tr_out, 2),
                "unmatched_transfer_gap": round(sum(t["diff"] for t in transfers_audit_list), 2),
                "companies_count": len(companies_list),
                "entries_count": len(entries),
            },
            "by_company": masked_companies,
            "by_fy": fy_list,
            "entries": masked_entries,
            "transfer_audit": {
                "transfers": masked_transfers,
                "matched_count": matched_count,
                "mismatch_count": mismatch_count,
                "missing_source_count": missing_source_count,
                "missing_dest_count": missing_dest_count,
                "matched_amount": matched_amount,
                "unpaired_amount": unpaired_amount,
                "missing_fys": masked_missing_fys,
            },
            "interest_audit": interest_audit,
        }
    finally:
        conn.close()


def get_indian_capital_gains(user_id: int = 1) -> Dict[str, Any]:
    """Compute FIFO realized STCG/LTCG by Indian FY using shared corporate-action FIFO & dated tax rules."""
    from app.fifo_engine import load_approved_corporate_actions, run_fifo_with_corporate_actions
    from app.foundation import EXECUTED_ORDER_SQL, is_executed_order_status
    from app.fund_classifier import classify_tax_asset_type
    from app.tax_rules import apply_s112a_grandfathering, classify_term_and_rate

    conn = get_connection()
    try:
        rows = [
            dict(r)
            for r in conn.execute(
                f"""
                SELECT * FROM consolidated_transactions
                WHERE user_id = ? AND market = 'IN'
                  AND source_system IN ('Groww', 'Paytm_EQ', 'Paytm_ATS', 'Paytm_PDF', 'Zerodha')
                  AND {EXECUTED_ORDER_SQL}
                ORDER BY execution_date ASC, id ASC
                """,
                (user_id,),
            ).fetchall()
            if is_executed_order_status(r.get("order_status"))
        ]

        def _paytm_trade_key(r: Dict[str, Any]) -> Tuple[str, str, str, Decimal, Decimal]:
            return (
                str(r["execution_date"])[:10],
                r["isin"] or "",
                str(r["transaction_type"] or "").upper(),
                Decimal(str(r["quantity"] or 0)).normalize(),
                Decimal(str(r["unit_price"] or 0)).normalize(),
            )

        eq_keys = {
            _paytm_trade_key(r)
            for r in rows
            if r["source_system"] == "Paytm_EQ"
        }

        deduped_rows = [
            r for r in rows
            if not (r["source_system"] == "Paytm_ATS" and _paytm_trade_key(r) in eq_keys)
        ]

        def _broker_for(r: Dict[str, Any]) -> str:
            ss = r["source_system"]
            return "Groww" if ss == "Groww" else ("Zerodha" if ss == "Zerodha" else "Paytm Money")

        approved_actions = load_approved_corporate_actions(conn, user_id)
        _, fifo_events, fifo_unmatched = run_fifo_with_corporate_actions(
            deduped_rows,
            approved_actions,
            key_fn=lambda r: (
                _broker_for(r),
                r["asset_class"],
                r["isin"] or _norm_name(r["instrument_name"]),
            ),
        )

        realized_lots: List[Dict[str, Any]] = []
        unmatched_sells: List[Dict[str, Any]] = []

        for ev in fifo_events:
            broker, asset_class, _ = ev.key
            r = ev.sell_tx
            buy_dt = date.fromisoformat(ev.buy_date)
            sell_dt = date.fromisoformat(ev.sell_date)
            fy_start = sell_dt.year if sell_dt.month >= 4 else sell_dt.year - 1
            fy = f"FY {fy_start}-{(fy_start + 1) % 100:02d}"

            tax_asset_type = classify_tax_asset_type(
                asset_class,
                r["instrument_name"],
                category=r.get("category"),
                market="IN",
            )
            eff_unit_cost, gf_applied, gf_missing = apply_s112a_grandfathering(
                ev.buy_unit_cost,
                ev.fmv_2018_01_31,
                ev.sell_unit_price,
                buy_dt,
                tax_asset_type,
            )
            rule_info = classify_term_and_rate(tax_asset_type, buy_dt, sell_dt)
            buy_cost = float(ev.qty * eff_unit_cost)
            sell_val = float(ev.qty * ev.sell_unit_price)
            gain = sell_val - buy_cost
            est_tax = max(0.0, gain) * (rule_info["rate_pct"] / 100.0)

            realized_lots.append(
                {
                    "financial_year": fy,
                    "broker": broker,
                    "asset_class": asset_class,
                    "tax_asset_type": tax_asset_type,
                    "instrument_name": r["instrument_name"],
                    "isin": r["isin"],
                    "buy_date": ev.buy_date,
                    "sell_date": ev.sell_date,
                    "holding_days": rule_info["holding_days"],
                    "term": rule_info["term"],
                    "rule_id": rule_info["rule_id"],
                    "regime": rule_info["regime"],
                    "tax_rate_pct": rule_info["rate_pct"],
                    "estimated_tax": round(est_tax, 2),
                    "is_bonus": ev.is_bonus,
                    "grandfathering_applied": gf_applied,
                    "grandfathering_fmv_missing": gf_missing,
                    "quantity": round(float(ev.qty), 4),
                    "buy_value": round(buy_cost, 2),
                    "sell_value": round(sell_val, 2),
                    "gain": round(gain, 2),
                }
            )

        for um in fifo_unmatched:
            broker, asset_class, _ = um.key
            r = um.sell_tx
            sell_dt = date.fromisoformat(um.sell_date)
            fy_start = sell_dt.year if sell_dt.month >= 4 else sell_dt.year - 1
            fy = f"FY {fy_start}-{(fy_start + 1) % 100:02d}"
            unmatched_sells.append(
                {
                    "financial_year": fy,
                    "broker": broker,
                    "asset_class": asset_class,
                    "instrument_name": r["instrument_name"],
                    "isin": r["isin"],
                    "sell_date": um.sell_date,
                    "unmatched_qty": round(float(um.unmatched_qty), 4),
                    "sell_value": round(float(um.unmatched_qty * um.sell_unit_price), 2),
                }
            )

        # Aggregate by FY, (FY, Broker), and (FY, Regime)
        by_fy_map: Dict[str, Dict[str, Any]] = {}
        by_fy_broker_map: Dict[Tuple[str, str], Dict[str, Any]] = {}
        by_regime_map: Dict[Tuple[str, str], Dict[str, Any]] = {}
        for lot in realized_lots:
            fy = lot["financial_year"]
            brk = lot["broker"]
            reg = lot["regime"]
            for target in (
                by_fy_map.setdefault(
                    fy,
                    {
                        "financial_year": fy,
                        "lots_count": 0,
                        "stcg_gain": 0.0,
                        "ltcg_gain": 0.0,
                        "total_gain": 0.0,
                        "buy_cost": 0.0,
                        "sell_proceeds": 0.0,
                    },
                ),
                by_fy_broker_map.setdefault(
                    (fy, brk),
                    {
                        "financial_year": fy,
                        "broker": brk,
                        "lots_count": 0,
                        "stcg_gain": 0.0,
                        "ltcg_gain": 0.0,
                        "total_gain": 0.0,
                        "buy_cost": 0.0,
                        "sell_proceeds": 0.0,
                    },
                ),
                by_regime_map.setdefault(
                    (fy, reg),
                    {
                        "financial_year": fy,
                        "regime": reg,
                        "lots_count": 0,
                        "stcg_gain": 0.0,
                        "ltcg_gain": 0.0,
                        "total_gain": 0.0,
                        "buy_cost": 0.0,
                        "sell_proceeds": 0.0,
                    },
                ),
            ):
                target["lots_count"] += 1
                if lot["term"] == "LTCG":
                    target["ltcg_gain"] += lot["gain"]
                else:
                    target["stcg_gain"] += lot["gain"]
                target["total_gain"] += lot["gain"]
                target["buy_cost"] += lot["buy_value"]
                target["sell_proceeds"] += lot["sell_value"]

        by_fy = []
        for fy in sorted(by_fy_map):
            r = by_fy_map[fy]
            by_fy.append({k: (round(v, 2) if isinstance(v, float) else v) for k, v in r.items()})

        by_fy_broker = []
        for key in sorted(by_fy_broker_map):
            r = by_fy_broker_map[key]
            by_fy_broker.append({k: (round(v, 2) if isinstance(v, float) else v) for k, v in r.items()})

        by_regime = []
        for key in sorted(by_regime_map):
            r = by_regime_map[key]
            by_regime.append({k: (round(v, 2) if isinstance(v, float) else v) for k, v in r.items()})

        total_stcg = round(sum(r["stcg_gain"] for r in by_fy), 2)
        total_ltcg = round(sum(r["ltcg_gain"] for r in by_fy), 2)
        total_cost = round(sum(r["buy_cost"] for r in by_fy), 2)
        total_proceeds = round(sum(r["sell_proceeds"] for r in by_fy), 2)
        unmatched_proceeds = round(sum(u["sell_value"] for u in unmatched_sells), 2)

        return {
            "summary": {
                "total_stcg": total_stcg,
                "total_ltcg": total_ltcg,
                "total_realized_gain": round(total_stcg + total_ltcg, 2),
                "total_buy_cost": total_cost,
                "total_sell_proceeds": total_proceeds,
                "lots_count": len(realized_lots),
                "unmatched_sells_count": len(unmatched_sells),
                "unmatched_proceeds": unmatched_proceeds,
                "corporate_actions_applied": len(approved_actions),
                "grandfathering_fmv_missing_count": sum(1 for l in realized_lots if l["grandfathering_fmv_missing"]),
            },
            "by_fy": by_fy,
            "by_fy_broker": by_fy_broker,
            "by_regime": by_regime,
            "realized_lots": sorted(realized_lots, key=lambda x: x["sell_date"], reverse=True),
            "unmatched_sells": unmatched_sells,
        }
    finally:
        conn.close()


def get_us_realized_capital_gains(
    conn,
    user_id: int,
    fx,
    fallback_dec: Decimal,
    rate_type: str = "tt_buy",
) -> Dict[str, Any]:
    """Compute FIFO realized STCG/LTCG using shared corporate-action FIFO, Rule 115 FX, and ESPP FMV cost."""
    from app.fifo_engine import load_approved_corporate_actions, run_fifo_with_corporate_actions
    from app.foundation import EXECUTED_ORDER_SQL, is_executed_order_status
    from app.fx_rates import FxWarningCollector
    from app.tax_rules import classify_term_and_rate, compute_espp_tax_cost_basis, rule115_fx_date

    fx_warnings = FxWarningCollector()
    rows = [
        dict(r)
        for r in conn.execute(
            f"""
            SELECT * FROM consolidated_transactions
            WHERE user_id = ? AND market = 'US' AND UPPER(transaction_type) IN ('BUY', 'SELL')
              AND {EXECUTED_ORDER_SQL}
            ORDER BY execution_date ASC, id ASC
            """,
            (user_id,),
        ).fetchall()
        if is_executed_order_status(r.get("order_status"))
    ]

    approved_actions = load_approved_corporate_actions(conn, user_id)

    def _us_unit_cost(obj: Dict[str, Any], qty: Decimal, amt: Decimal) -> Decimal:
        raw_cost = (amt / qty) if amt > 0 else Decimal(str(obj.get("unit_price") or 0))
        src = str(obj.get("share_source") or obj.get("source_system") or "").upper()
        fmv_raw = obj.get("fmv_at_purchase")
        fmv_dec = Decimal(str(fmv_raw)) if fmv_raw not in (None, "") else None
        if "ESPP" in src:
            return compute_espp_tax_cost_basis(raw_cost, fmv_dec, taxed_as_perquisite=True)
        return raw_cost

    _, fifo_events, fifo_unmatched = run_fifo_with_corporate_actions(
        rows,
        approved_actions,
        key_fn=lambda r: (r["symbol"] or r["instrument_name"] or "UNKNOWN").upper(),
        unit_cost_fn=_us_unit_cost,
    )

    realized_lots: List[Dict[str, Any]] = []
    unmatched_sells: List[Dict[str, Any]] = []

    for ev in fifo_events:
        sym = str(ev.key)
        sell_dt = date.fromisoformat(ev.sell_date)
        buy_dt = date.fromisoformat(ev.buy_date)
        fy_start = sell_dt.year if sell_dt.month >= 4 else sell_dt.year - 1
        fy = f"FY {fy_start}-{(fy_start + 1) % 100:02d}"

        # Income-tax Rule 115: last day of month preceding month of transfer
        sell_r115_dt = rule115_fx_date(sell_dt)
        sell_fx, sell_fx_dt, sell_fx_status = fx.resolve(sell_r115_dt, rate_type=rate_type, default_rate=fallback_dec)
        fx_warnings.record(f"US realized sale ({sym}, Rule 115)", sell_r115_dt, sell_fx, sell_fx_dt, sell_fx_status)

        buy_r115_dt = rule115_fx_date(buy_dt)
        buy_fx, buy_fx_dt, buy_fx_status = fx.resolve(buy_r115_dt, rate_type="tt_buy", default_rate=fallback_dec)
        fx_warnings.record(f"US realized cost ({sym}, Rule 115)", buy_r115_dt, buy_fx, buy_fx_dt, buy_fx_status)

        rule_info = classify_term_and_rate("US_EQUITY", buy_dt, sell_dt)
        buy_usd = float(ev.qty * ev.buy_unit_cost)
        sell_usd = float(ev.qty * ev.sell_unit_price)
        gain_usd = sell_usd - buy_usd
        buy_inr = buy_usd * float(buy_fx)
        sell_inr = sell_usd * float(sell_fx)
        gain_inr = sell_inr - buy_inr

        realized_lots.append(
            {
                "financial_year": fy,
                "symbol": sym,
                "buy_date": ev.buy_date,
                "sell_date": ev.sell_date,
                "holding_days": rule_info["holding_days"],
                "term": rule_info["term"],
                "rule_id": rule_info["rule_id"],
                "regime": rule_info["regime"],
                "tax_rate_pct": rule_info["rate_pct"],
                "sell_fx_rule": "RULE_115_PREV_MONTH_END",
                "sell_fx_target_date": sell_r115_dt.isoformat(),
                "sell_fx_date": sell_fx_dt,
                "sell_fx_status": sell_fx_status,
                "quantity": round(float(ev.qty), 4),
                "buy_usd": round(buy_usd, 2),
                "sell_usd": round(sell_usd, 2),
                "gain_usd": round(gain_usd, 2),
                "buy_inr": round(buy_inr, 2),
                "sell_inr": round(sell_inr, 2),
                "gain_inr": round(gain_inr, 2),
            }
        )

    for um in fifo_unmatched:
        sell_dt = date.fromisoformat(um.sell_date)
        fy_start = sell_dt.year if sell_dt.month >= 4 else sell_dt.year - 1
        fy = f"FY {fy_start}-{(fy_start + 1) % 100:02d}"
        unmatched_sells.append(
            {
                "financial_year": fy,
                "symbol": str(um.key),
                "sell_date": um.sell_date,
                "unmatched_qty": round(float(um.unmatched_qty), 4),
                "sell_usd": round(float(um.unmatched_qty * um.sell_unit_price), 2),
            }
        )

    by_fy_map: Dict[str, Dict[str, Any]] = {}
    for lot in realized_lots:
        fy = lot["financial_year"]
        agg = by_fy_map.setdefault(
            fy,
            {
                "financial_year": fy,
                "lots_count": 0,
                "stcg_usd": 0.0,
                "ltcg_usd": 0.0,
                "total_usd": 0.0,
                "stcg_inr": 0.0,
                "ltcg_inr": 0.0,
                "total_inr": 0.0,
            },
        )
        agg["lots_count"] += 1
        if lot["term"] == "LTCG":
            agg["ltcg_usd"] += lot["gain_usd"]
            agg["ltcg_inr"] += lot["gain_inr"]
        else:
            agg["stcg_usd"] += lot["gain_usd"]
            agg["stcg_inr"] += lot["gain_inr"]
        agg["total_usd"] += lot["gain_usd"]
        agg["total_inr"] += lot["gain_inr"]

    by_fy = [
        {k: (round(v, 2) if isinstance(v, float) else v) for k, v in by_fy_map[fy].items()}
        for fy in sorted(by_fy_map)
    ]

    return {
        "summary": {
            "total_stcg_usd": round(sum(r["stcg_usd"] for r in by_fy), 2),
            "total_ltcg_usd": round(sum(r["ltcg_usd"] for r in by_fy), 2),
            "total_gain_usd": round(sum(r["total_usd"] for r in by_fy), 2),
            "total_stcg_inr": round(sum(r["stcg_inr"] for r in by_fy), 2),
            "total_ltcg_inr": round(sum(r["ltcg_inr"] for r in by_fy), 2),
            "total_gain_inr": round(sum(r["total_inr"] for r in by_fy), 2),
            "lots_count": len(realized_lots),
            "unmatched_sells_count": len(unmatched_sells),
        },
        "by_fy": by_fy,
        "realized_lots": sorted(realized_lots, key=lambda x: x["sell_date"], reverse=True),
        "unmatched_sells": unmatched_sells,
        "fx_warnings": fx_warnings.to_dict(),
    }
