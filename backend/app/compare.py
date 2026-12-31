from __future__ import annotations

from collections import deque
from datetime import date, timedelta
from decimal import Decimal
import re
from typing import Any, Dict, List

from app.db import get_connection
from app.foundation import EXECUTED_ORDER_SQL, is_executed_order_status, load_current_holdings


def _norm_folio(folio: str | None) -> str:
    if not folio:
        return ""
    return re.sub(r"\s+", "", folio).split("/")[0]


def _norm_name(name: str | None) -> str:
    if not name:
        return ""
    s = name.lower()
    for token in ["direct", "plan", "growth", "fund", "mutual", "-", "(", ")"]:
        s = s.replace(token, " ")
    return re.sub(r"\s+", " ", s).strip()


def compare_mf_sources(user_id: int = 1) -> Dict[str, Any]:
    conn = get_connection()
    try:
        groww_h = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM consolidated_holdings WHERE user_id = ? AND source_system = 'Groww' AND asset_class = 'Mutual Fund'",
                (user_id,),
            ).fetchall()
        ]
        cams_pdf_h = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM consolidated_holdings WHERE user_id = ? AND source_system = 'CAMS_PDF' AND asset_class = 'Mutual Fund'",
                (user_id,),
            ).fetchall()
        ]

        # Group by (folio, scheme-ish) or folio for matching
        cams_by_folio: Dict[str, List[Dict[str, Any]]] = {}
        for c in cams_pdf_h:
            f = _norm_folio(c.get("folio_no"))
            cams_by_folio.setdefault(f, []).append(c)

        used_cams_ids = set()
        rows: List[Dict[str, Any]] = []

        for g in groww_h:
            gf = _norm_folio(g.get("folio_no"))
            candidates = [c for c in cams_by_folio.get(gf, []) if c["id"] not in used_cams_ids]

            matched_c = None
            if len(candidates) == 1:
                matched_c = candidates[0]
            elif len(candidates) > 1:
                g_words = set(_norm_name(g["instrument_name"]).split())
                g_u = Decimal(g["quantity"])
                matched_c = max(
                    candidates,
                    key=lambda c: (
                        len(g_words & set(_norm_name(c["instrument_name"]).split())),
                        -abs(g_u - Decimal(c["quantity"])),
                    ),
                )

            if matched_c:
                used_cams_ids.add(matched_c["id"])
                g_units = Decimal(g["quantity"])
                c_units = Decimal(matched_c["quantity"])
                g_inv = Decimal(g["invested_value"])
                c_inv = Decimal(matched_c["invested_value"])
                g_val = Decimal(g["current_value"])
                c_val = Decimal(matched_c["current_value"])

                unit_diff = (g_units - c_units).quantize(Decimal("0.001"))
                cost_diff = (g_inv - c_inv).quantize(Decimal("0.01"))
                val_diff = (g_val - c_val).quantize(Decimal("0.01"))

                if abs(unit_diff) <= Decimal("0.05") and abs(val_diff) <= Decimal("5.00"):
                    status = "MATCHED"
                elif abs(unit_diff) <= Decimal("0.05"):
                    status = "VALUE_DIFF"
                else:
                    status = "UNIT_MISMATCH"

                rows.append(
                    {
                        "status": status,
                        "folio_no": gf,
                        "groww_scheme": g["instrument_name"],
                        "cams_scheme": matched_c["instrument_name"],
                        "isin": matched_c.get("isin"),
                        "source": g.get("source_platform"),
                        "groww_units": float(g_units),
                        "cams_units": float(c_units),
                        "unit_diff": float(unit_diff),
                        "groww_invested": float(g_inv),
                        "cams_cost": float(c_inv),
                        "cost_diff": float(cost_diff),
                        "groww_value": float(g_val),
                        "cams_value": float(c_val),
                        "value_diff": float(val_diff),
                    }
                )
            else:
                rows.append(
                    {
                        "status": "ONLY_IN_GROWW",
                        "folio_no": gf,
                        "groww_scheme": g["instrument_name"],
                        "cams_scheme": None,
                        "isin": None,
                        "source": g.get("source_platform"),
                        "groww_units": float(Decimal(g["quantity"])),
                        "cams_units": None,
                        "unit_diff": None,
                        "groww_invested": float(Decimal(g["invested_value"])),
                        "cams_cost": None,
                        "cost_diff": None,
                        "groww_value": float(Decimal(g["current_value"])),
                        "cams_value": None,
                        "value_diff": None,
                    }
                )

        for c in cams_pdf_h:
            if c["id"] not in used_cams_ids:
                rows.append(
                    {
                        "status": "ONLY_IN_CAMS",
                        "folio_no": _norm_folio(c.get("folio_no")),
                        "groww_scheme": None,
                        "cams_scheme": c["instrument_name"],
                        "isin": c.get("isin"),
                        "source": c.get("source_platform"),
                        "groww_units": None,
                        "cams_units": float(Decimal(c["quantity"])),
                        "unit_diff": None,
                        "groww_invested": None,
                        "cams_cost": float(Decimal(c["invested_value"])),
                        "cost_diff": None,
                        "groww_value": None,
                        "cams_value": float(Decimal(c["current_value"])),
                        "value_diff": None,
                    }
                )

        # Transaction overlap summary across Groww MF, CAMS_PDF, CAMS_XLS
        txs = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM consolidated_transactions WHERE user_id = ? AND asset_class = 'Mutual Fund'",
                (user_id,),
            ).fetchall()
        ]
        by_source: Dict[str, List[Dict[str, Any]]] = {
            "Groww": [],
            "CAMS_PDF": [],
            "CAMS_XLS": [],
            "Paytm_PDF": [],
        }
        for t in txs:
            by_source.setdefault(t["source_system"], []).append(t)

        def _sig(t: Dict[str, Any]) -> tuple:
            return (
                t["execution_date"],
                t["transaction_type"],
                str(Decimal(t["quantity"]).quantize(Decimal("0.01"))),
            )

        groww_sigs = {_sig(t) for t in by_source["Groww"]}
        pdf_sigs = {_sig(t) for t in by_source["CAMS_PDF"]}
        xls_sigs = {_sig(t) for t in by_source["CAMS_XLS"]}
        paytm_sigs = {_sig(t) for t in by_source["Paytm_PDF"]}

        paytm_h = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM consolidated_holdings WHERE user_id = ? AND source_system = 'Paytm_PDF' AND asset_class = 'Mutual Fund'",
                (user_id,),
            ).fetchall()
        ]

        status_counts = {}
        for r in rows:
            status_counts[r["status"]] = status_counts.get(r["status"], 0) + 1

        return {
            "holdings_summary": {
                "groww_count": len(groww_h),
                "cams_pdf_count": len(cams_pdf_h),
                "paytm_pdf_count": len(paytm_h),
                "groww_total_invested": float(sum(Decimal(x["invested_value"]) for x in groww_h)),
                "cams_total_cost": float(sum(Decimal(x["invested_value"]) for x in cams_pdf_h)),
                "groww_total_value": float(sum(Decimal(x["current_value"]) for x in groww_h)),
                "cams_total_value": float(sum(Decimal(x["current_value"]) for x in cams_pdf_h)),
                "paytm_total_invested": float(sum(Decimal(x["invested_value"]) for x in paytm_h)),
                "paytm_total_value": float(sum(Decimal(x["current_value"]) for x in paytm_h)),
                "status_counts": status_counts,
            },
            "transactions_overlap": {
                "groww_mf_orders": len(by_source["Groww"]),
                "cams_pdf_orders": len(by_source["CAMS_PDF"]),
                "cams_xls_orders": len(by_source["CAMS_XLS"]),
                "paytm_pdf_orders": len(by_source["Paytm_PDF"]),
                "groww_confirmed_in_cams_pdf": len(groww_sigs & pdf_sigs),
                "cams_xls_duplicated_in_cams_pdf": len(xls_sigs & pdf_sigs),
                "paytm_confirmed_in_cams_pdf": len(paytm_sigs & pdf_sigs),
                "only_in_groww_orders": len(groww_sigs - pdf_sigs),
            },
            "holdings_comparison": rows,
        }
    finally:
        conn.close()


def get_linked_mf_transactions(user_id: int = 1) -> Dict[str, Any]:
    conn = get_connection()
    try:
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM consolidated_transactions WHERE user_id = ? AND asset_class = 'Mutual Fund' ORDER BY execution_date DESC, id DESC",
                (user_id,),
            ).fetchall()
        ]

        # Group by (execution_date, transaction_type, rounded units to 2 decimals)
        groups: Dict[tuple, List[Dict[str, Any]]] = {}
        for r in rows:
            qty_key = str(Decimal(r["quantity"]).quantize(Decimal("0.01")))
            key = (r["execution_date"], r["transaction_type"], qty_key)
            groups.setdefault(key, []).append(r)

        priority = {"CAMS_PDF": 0, "Groww": 1, "Paytm_PDF": 2, "CAMS_XLS": 3}
        linked_items: List[Dict[str, Any]] = []

        sorted_groups = sorted(groups.items(), key=lambda item: item[0][0], reverse=True)
        for idx, ((exec_date, tx_type, _), occs) in enumerate(sorted_groups, start=1):
            occs_sorted = sorted(occs, key=lambda x: priority.get(x["source_system"], 9))
            primary = occs_sorted[0]
            sources = sorted({o["source_system"] for o in occs_sorted}, key=lambda s: priority.get(s, 9))
            isin = next((o["isin"] for o in occs_sorted if o.get("isin")), None)
            folio = next((o["folio_no"] for o in occs_sorted if o.get("folio_no")), None)

            amounts = [Decimal(o["gross_amount"]) for o in occs_sorted]
            has_amt_diff = (max(amounts) - min(amounts)) > Decimal("2.00")

            linked_items.append(
                {
                    "link_id": f"MF-{idx:03d}",
                    "execution_date": exec_date,
                    "transaction_type": tx_type,
                    "instrument_name": primary["instrument_name"],
                    "isin": isin,
                    "folio_no": folio,
                    "quantity": float(Decimal(primary["quantity"])),
                    "unit_price": float(Decimal(primary["unit_price"])),
                    "gross_amount": float(Decimal(primary["gross_amount"])),
                    "sources": sources,
                    "source_count": len(sources),
                    "link_status": "MULTI_SOURCE" if len(sources) > 1 else "SINGLE_SOURCE",
                    "has_amount_diff": has_amt_diff,
                    "occurrences": [
                        {
                            "source_system": o["source_system"],
                            "instrument_name": o["instrument_name"],
                            "folio_no": o["folio_no"],
                            "quantity": float(Decimal(o["quantity"])),
                            "unit_price": float(Decimal(o["unit_price"])),
                            "gross_amount": float(Decimal(o["gross_amount"])),
                            "exchange": o["exchange"],
                        }
                        for o in occs_sorted
                    ],
                }
            )

        multi_count = sum(1 for x in linked_items if x["source_count"] > 1)
        return {
            "summary": {
                "raw_rows": len(rows),
                "unique_events": len(linked_items),
                "linked_multi_source": multi_count,
                "single_source_only": len(linked_items) - multi_count,
            },
            "items": linked_items,
        }
    finally:
        conn.close()


def _merge_intervals(intervals: List[tuple[date, date]]) -> List[tuple[date, date]]:
    if not intervals:
        return []
    ordered = sorted(intervals)
    merged = [ordered[0]]
    for start, end in ordered[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end + timedelta(days=1):
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    return merged


def get_statement_timeline_coverage(user_id: int = 1) -> Dict[str, Any]:
    conn = get_connection()
    try:
        files = [
            dict(r)
            for r in conn.execute(
                "SELECT filename, statement_type, period_start, period_end, rows_parsed FROM source_files WHERE user_id = ? AND period_start IS NOT NULL ORDER BY period_start",
                (user_id,),
            ).fetchall()
        ]

        settlements = [
            dict(r)
            for r in conn.execute(
                "SELECT transaction_date, debit, credit, narration FROM broker_fund_ledger WHERE user_id = ? AND source_platform = 'Paytm Money' AND segment_type = 'STOCKS_SETTLEMENT' ORDER BY transaction_date",
                (user_id,),
            ).fetchall()
        ]

        eq_files = [f for f in files if f["statement_type"] in ("paytm_eq_orders", "paytm_ats_orders")]
        ledger_files = [f for f in files if f["statement_type"] == "paytm_fund_ledger"]

        eq_intervals = _merge_intervals(
            [(date.fromisoformat(f["period_start"]), date.fromisoformat(f["period_end"])) for f in eq_files]
        )
        ledger_intervals = _merge_intervals(
            [(date.fromisoformat(f["period_start"]), date.fromisoformat(f["period_end"])) for f in ledger_files]
        )

        missing_eq_gaps: List[Dict[str, Any]] = []
        if not eq_files and not settlements:
            expected_start_str = ""
            expected_end_str = ""
        else:
            # Anchor expected equity tradebook window from earliest Paytm equity settlement/file to latest
            expected_start = (
                date.fromisoformat(settlements[0]["transaction_date"])
                if settlements
                else eq_intervals[0][0]
            )
            expected_end = (
                eq_intervals[-1][1]
                if eq_intervals
                else date.fromisoformat(settlements[-1]["transaction_date"])
            )
            expected_start_str = expected_start.isoformat()
            expected_end_str = expected_end.isoformat()

            cursor = expected_start
            for cov_start, cov_end in eq_intervals:
                if cursor < cov_start:
                    gap_start = cursor
                    gap_end = cov_start - timedelta(days=1)
                    gap_settlements = [
                        s
                        for s in settlements
                        if gap_start.isoformat() <= s["transaction_date"] <= gap_end.isoformat()
                    ]
                    missing_eq_gaps.append(
                        {
                            "statement_type": "Paytm Money Equity Tradebook",
                            "gap_start": gap_start.isoformat(),
                            "gap_end": gap_end.isoformat(),
                            "days_missing": (gap_end - gap_start).days + 1,
                            "unmatched_settlements_count": len(gap_settlements),
                            "sample_settlement_dates": [s["transaction_date"] for s in gap_settlements[:5]],
                        }
                    )
                cursor = max(cursor, cov_end + timedelta(days=1))

            if cursor <= expected_end:
                gap_settlements = [
                    s
                    for s in settlements
                    if cursor.isoformat() <= s["transaction_date"] <= expected_end.isoformat()
                ]
                missing_eq_gaps.append(
                    {
                        "statement_type": "Paytm Money Equity Tradebook",
                        "gap_start": cursor.isoformat(),
                        "gap_end": expected_end.isoformat(),
                        "days_missing": (expected_end - cursor).days + 1,
                        "unmatched_settlements_count": len(gap_settlements),
                        "sample_settlement_dates": [s["transaction_date"] for s in gap_settlements[:5]],
                    }
                )

        # Bank statements coverage grouped by bank_name + Indian FY
        bank_file_rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT sf.filename, sf.statement_type, sf.period_start, sf.period_end, sf.rows_parsed,
                       COALESCE(MIN(bt.bank_name), 'Unknown Bank') AS bank_name,
                       MIN(bt.transaction_date) AS min_tx,
                       MAX(bt.transaction_date) AS max_tx
                FROM source_files sf
                LEFT JOIN bank_transactions bt ON bt.source_file_id = sf.id
                WHERE sf.user_id = ? AND sf.statement_type = 'bank_statement'
                GROUP BY sf.id, sf.filename, sf.statement_type, sf.period_start, sf.period_end, sf.rows_parsed
                ORDER BY bank_name, COALESCE(sf.period_start, MIN(bt.transaction_date)), sf.filename
                """,
                (user_id,),
            ).fetchall()
        ]

        ledger_transfers = [
            dict(r)
            for r in conn.execute(
                """
                SELECT transaction_date, source_platform, debit, credit, narration
                FROM broker_fund_ledger
                WHERE user_id = ? AND segment_type IN ('DEPOSIT', 'WITHDRAWAL')
                ORDER BY transaction_date
                """,
                (user_id,),
            ).fetchall()
        ]

        def _indian_fy(d: date) -> Tuple[str, date, date]:
            start_yr = d.year if d.month >= 4 else d.year - 1
            return (
                f"FY {start_yr}-{(start_yr + 1) % 100:02d}",
                date(start_yr, 4, 1),
                date(start_yr + 1, 3, 31),
            )

        def _iter_fys(start_d: date, end_d: date) -> List[Tuple[str, date, date]]:
            _, fy_s, fy_e = _indian_fy(start_d)
            _, end_fy_s, _ = _indian_fy(end_d)
            out: List[Tuple[str, date, date]] = []
            cur_s = fy_s
            while cur_s <= end_fy_s:
                lbl, s, e = _indian_fy(cur_s)
                out.append((lbl, s, e))
                cur_s = date(cur_s.year + 1, 4, 1)
            return out

        latest_activity_dates = [
            date.fromisoformat(t["transaction_date"]) for t in ledger_transfers if t.get("transaction_date")
        ] + [
            date.fromisoformat(f["period_end"] or f["max_tx"])
            for f in bank_file_rows
            if (f.get("period_end") or f.get("max_tx"))
        ]
        overall_latest_date = max(latest_activity_dates) if latest_activity_dates else date.today()

        # Find which ledger transfers are unmatched against any bank_transaction (date +/- 3 days, same amount)
        all_bank_txs = [
            dict(r)
            for r in conn.execute(
                """
                SELECT transaction_date, debit, credit
                FROM bank_transactions
                WHERE user_id = ? AND category = 'BROKER_TRANSFER'
                """,
                (user_id,),
            ).fetchall()
        ]
        unmatched_ledger_dates: List[str] = []
        for lt in ledger_transfers:
            lt_amt = float(lt.get("credit") or 0) or float(lt.get("debit") or 0)
            lt_d = date.fromisoformat(lt["transaction_date"])
            matched = False
            for bt in all_bank_txs:
                bt_amt = float(bt.get("debit") or 0) or float(bt.get("credit") or 0)
                bt_d = date.fromisoformat(bt["transaction_date"])
                if abs(lt_amt - bt_amt) < 1.0 and abs((lt_d - bt_d).days) <= 3:
                    matched = True
                    break
            if not matched:
                unmatched_ledger_dates.append(lt["transaction_date"])

        banks_grouped: Dict[str, List[Dict[str, Any]]] = {}
        for f in bank_file_rows:
            banks_grouped.setdefault(f["bank_name"], []).append(f)

        bank_statements: List[Dict[str, Any]] = []
        for b_name in sorted(banks_grouped.keys()):
            b_files = banks_grouped[b_name]
            raw_intervals: List[Tuple[date, date]] = []
            covered_fys_set: set[str] = set()
            formatted_files: List[Dict[str, Any]] = []
            for f in b_files:
                ps = f.get("period_start") or f.get("min_tx")
                pe = f.get("period_end") or f.get("max_tx")
                fy_labels: List[str] = []
                if ps and pe:
                    sd, ed = date.fromisoformat(ps), date.fromisoformat(pe)
                    raw_intervals.append((sd, ed))
                    # Tag FYs covered (avoid tagging Apr 1 boundary spillover as a full extra FY unless >5 days into new FY)
                    for lbl, fy_s, fy_e in _iter_fys(sd, ed):
                        overlap_start = max(sd, fy_s)
                        overlap_end = min(ed, fy_e)
                        if (overlap_end - overlap_start).days >= 5 or len(_iter_fys(sd, ed)) == 1:
                            covered_fys_set.add(lbl)
                            fy_labels.append(lbl)
                formatted_files.append(
                    {
                        "filename": f["filename"],
                        "statement_type": f["statement_type"],
                        "period_start": ps or "",
                        "period_end": pe or "",
                        "rows_parsed": f["rows_parsed"],
                        "fy_label": ", ".join(fy_labels) if fy_labels else "—",
                    }
                )

            merged_bank_intervals = _merge_intervals(raw_intervals)
            b_expected_start = merged_bank_intervals[0][0] if merged_bank_intervals else date.today()
            b_expected_end = max(
                merged_bank_intervals[-1][1] if merged_bank_intervals else date.today(),
                overall_latest_date,
            )

            covered_fys = sorted(covered_fys_set)
            missing_bank_gaps: List[Dict[str, Any]] = []
            for lbl, fy_s, fy_e in _iter_fys(b_expected_start, b_expected_end):
                if lbl not in covered_fys_set:
                    gap_end_capped = min(fy_e, b_expected_end)
                    if (gap_end_capped - fy_s).days < 5:
                        continue
                    unmatched_in_gap = [
                        d for d in unmatched_ledger_dates if fy_s.isoformat() <= d <= gap_end_capped.isoformat()
                    ]
                    missing_bank_gaps.append(
                        {
                            "statement_type": f"{b_name} ({lbl})",
                            "gap_start": fy_s.isoformat(),
                            "gap_end": gap_end_capped.isoformat(),
                            "days_missing": (gap_end_capped - fy_s).days + 1,
                            "unmatched_settlements_count": len(unmatched_in_gap),
                            "sample_settlement_dates": unmatched_in_gap[:5],
                        }
                    )

            bank_statements.append(
                {
                    "bank_name": b_name,
                    "expected_window": {
                        "start": b_expected_start.isoformat(),
                        "end": b_expected_end.isoformat(),
                    },
                    "files": formatted_files,
                    "covered_intervals": [
                        {"start": s.isoformat(), "end": e.isoformat()} for s, e in merged_bank_intervals
                    ],
                    "covered_fys": covered_fys,
                    "missing_gaps": missing_bank_gaps,
                }
            )

        return {
            "paytm_eq_tradebook": {
                "expected_window": {
                    "start": expected_start_str,
                    "end": expected_end_str,
                },
                "files": eq_files,
                "covered_intervals": [
                    {"start": s.isoformat(), "end": e.isoformat()} for s, e in eq_intervals
                ],
                "missing_gaps": missing_eq_gaps,
            },
            "paytm_fund_ledger": {
                "files": ledger_files,
                "covered_intervals": [
                    {"start": s.isoformat(), "end": e.isoformat()} for s, e in ledger_intervals
                ],
                "missing_gaps": [],
            },
            "bank_statements": bank_statements,
        }
    finally:
        conn.close()


def get_paytm_reconciliation(user_id: int = 1) -> Dict[str, Any]:
    conn = get_connection()
    try:
        holdings = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM consolidated_holdings WHERE user_id = ? AND source_system = 'Paytm_PDF' AND asset_class IN ('Equity', 'ETF') ORDER BY current_value DESC",
                (user_id,),
            ).fetchall()
        ]
        eq_trades = [
            dict(r)
            for r in conn.execute(
                f"SELECT * FROM consolidated_transactions WHERE user_id = ? AND source_system = 'Paytm_EQ' AND {EXECUTED_ORDER_SQL} ORDER BY execution_date ASC, id ASC",
                (user_id,),
            ).fetchall()
            if is_executed_order_status(r.get("order_status"))
        ]
        eq_keys = {(t["execution_date"], t["isin"], t["transaction_type"]) for t in eq_trades}
        ats_trades = [
            dict(r)
            for r in conn.execute(
                f"SELECT * FROM consolidated_transactions WHERE user_id = ? AND source_system = 'Paytm_ATS' AND {EXECUTED_ORDER_SQL} ORDER BY execution_date ASC, id ASC",
                (user_id,),
            ).fetchall()
            if is_executed_order_status(r.get("order_status"))
        ]
        gap_ats_trades = [t for t in ats_trades if (t["execution_date"], t["isin"], t["transaction_type"]) not in eq_keys]
        trades = sorted(eq_trades + gap_ats_trades, key=lambda t: (t["execution_date"], t["id"]))
        settlements = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM broker_fund_ledger WHERE user_id = ? AND source_platform = 'Paytm Money' AND segment_type = 'STOCKS_SETTLEMENT' ORDER BY transaction_date ASC, id ASC",
                (user_id,),
            ).fetchall()
        ]

        # 1. FIFO lots per ISIN
        lots_by_isin: Dict[str, deque] = {}
        daily_trade_net: Dict[str, Decimal] = {}
        for t in trades:
            isin = t["isin"]
            q = Decimal(t["quantity"])
            p = Decimal(t["unit_price"])
            amt = Decimal(t["gross_amount"])
            dt = t["execution_date"]
            # Net cashflow from ledger perspective: BUY = negative (debit), SELL = positive (credit)
            daily_trade_net[dt] = daily_trade_net.get(dt, Decimal("0")) + (
                -amt if t["transaction_type"] == "BUY" else amt
            )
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

        holdings_audit: List[Dict[str, Any]] = []
        matched_qty_count = 0
        for h in holdings:
            isin = h["isin"]
            demat_qty = Decimal(h["quantity"])
            lots = lots_by_isin.get(isin, deque())
            fifo_qty = sum((l[0] for l in lots), Decimal("0"))
            derived_cost = sum((l[0] * l[1] for l in lots), Decimal("0")).quantize(Decimal("0.01"))
            cur_val = Decimal(h["current_value"])
            pnl = (cur_val - derived_cost).quantize(Decimal("0.01")) if derived_cost > 0 else Decimal("0.00")

            if fifo_qty == demat_qty:
                status = "EXACT_MATCH"
                note = "Demat qty matches Tradebook FIFO"
                matched_qty_count += 1
            elif fifo_qty > 0 and demat_qty == fifo_qty * Decimal("2"):
                status = "CORPORATE_ACTION"
                note = "Demat qty is 2x FIFO (likely 1:1 bonus/split)"
            elif fifo_qty == 0:
                status = "NO_TRADEBOOK_COST"
                note = "Likely Demerger / IPO / pre-period allotment"
            else:
                status = "GAP_MISMATCH"
                note = f"Diff of {demat_qty - fifo_qty} units (likely in missing Tradebook gap)"

            holdings_audit.append(
                {
                    "instrument_name": h["instrument_name"],
                    "isin": isin,
                    "asset_class": h["asset_class"],
                    "demat_qty": float(demat_qty),
                    "fifo_qty": float(fifo_qty),
                    "qty_diff": float(demat_qty - fifo_qty),
                    "derived_invested": float(derived_cost),
                    "current_value": float(cur_val),
                    "unrealized_pnl": float(pnl),
                    "status": status,
                    "note": note,
                }
            )

        # 2. Match Tradebook daily net cashflows against Fund Ledger STOCKS_SETTLEMENT (T+0 to T+3)
        ledger_matches = 0
        unmatched_trade_days = 0
        used_ledger_ids = set()
        trade_ledger_links: List[Dict[str, Any]] = []

        for dt_str, net_val in sorted(daily_trade_net.items(), reverse=True):
            t_date = date.fromisoformat(dt_str)
            # Look for ledger settlements within [t_date, t_date + 3 days] whose net (credit - debit) is close to net_val
            candidates = [
                s
                for s in settlements
                if s["id"] not in used_ledger_ids
                and t_date <= date.fromisoformat(s["transaction_date"]) <= t_date + timedelta(days=3)
            ]
            # Check single settlement match or sum of same-day settlements
            matched_s = None
            for s in candidates:
                s_net = Decimal(s["credit"]) - Decimal(s["debit"])
                # Allow small tolerance for brokerage/STT/GST/stamp duty (~2% or ₹150)
                if (s_net < 0 and net_val < 0) or (s_net > 0 and net_val > 0):
                    if abs(abs(s_net) - abs(net_val)) <= max(Decimal("150"), abs(net_val) * Decimal("0.02")):
                        matched_s = s
                        break

            if matched_s:
                used_ledger_ids.add(matched_s["id"])
                ledger_matches += 1
                s_net = Decimal(matched_s["credit"]) - Decimal(matched_s["debit"])
                trade_ledger_links.append(
                    {
                        "trade_date": dt_str,
                        "tradebook_net": float(net_val.quantize(Decimal("0.01"))),
                        "settlement_date": matched_s["transaction_date"],
                        "ledger_net": float(s_net.quantize(Decimal("0.01"))),
                        "charges_diff": float((abs(s_net) - abs(net_val)).quantize(Decimal("0.01"))),
                        "narration": matched_s["narration"],
                        "status": "MATCHED",
                    }
                )
            else:
                unmatched_trade_days += 1
                trade_ledger_links.append(
                    {
                        "trade_date": dt_str,
                        "tradebook_net": float(net_val.quantize(Decimal("0.01"))),
                        "settlement_date": None,
                        "ledger_net": None,
                        "charges_diff": None,
                        "narration": None,
                        "status": "UNMATCHED",
                    }
                )

        return {
            "summary": {
                "demat_holdings_count": len(holdings),
                "exact_qty_matches": matched_qty_count,
                "total_derived_invested": float(
                    sum((Decimal(str(x["derived_invested"])) for x in holdings_audit), Decimal("0"))
                ),
                "total_current_value": float(
                    sum((Decimal(str(x["current_value"])) for x in holdings_audit), Decimal("0"))
                ),
                "trade_days_total": len(daily_trade_net),
                "trade_days_matched_to_ledger": ledger_matches,
                "ledger_settlements_total": len(settlements),
            },
            "holdings_audit": holdings_audit,
            "trade_ledger_links": trade_ledger_links,
        }
    finally:
        conn.close()


def get_groww_stocks_audit(user_id: int = 1) -> Dict[str, Any]:
    conn = get_connection()
    try:
        holdings = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM consolidated_holdings WHERE user_id = ? AND source_system = 'Groww' AND asset_class IN ('Equity', 'ETF', 'Bond') ORDER BY invested_value DESC",
                (user_id,),
            ).fetchall()
        ]
        orders = [
            dict(r)
            for r in conn.execute(
                f"SELECT * FROM consolidated_transactions WHERE user_id = ? AND source_system = 'Groww' AND asset_class IN ('Equity', 'ETF', 'Bond') AND {EXECUTED_ORDER_SQL} ORDER BY execution_date ASC, id ASC",
                (user_id,),
            ).fetchall()
            if is_executed_order_status(r.get("order_status"))
        ]

        lots_by_isin: Dict[str, deque] = {}
        for t in orders:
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

        rows: List[Dict[str, Any]] = []
        exact_qty = 0
        exact_cost = 0
        for h in holdings:
            isin = h["isin"]
            hq = Decimal(h["quantity"])
            rep_cost = Decimal(h["invested_value"])
            cur_val = Decimal(h["current_value"])

            lots = lots_by_isin.get(isin, deque())
            fq = sum((l[0] for l in lots), Decimal("0"))
            fc = sum((l[0] * l[1] for l in lots), Decimal("0")).quantize(Decimal("0.01"))

            qty_diff = hq - fq
            cost_diff = (rep_cost - fc).quantize(Decimal("0.01"))
            if qty_diff == 0:
                exact_qty += 1
                if abs(cost_diff) <= Decimal("50.00"):
                    status = "MATCHED"
                    exact_cost += 1
                else:
                    status = "COST_DIFF"
            else:
                status = "QTY_MISMATCH"

            rows.append(
                {
                    "instrument_name": h["instrument_name"],
                    "isin": isin,
                    "asset_class": h["asset_class"],
                    "holding_qty": float(hq),
                    "fifo_qty": float(fq),
                    "qty_diff": float(qty_diff),
                    "reported_cost": float(rep_cost),
                    "fifo_cost": float(fc),
                    "cost_diff": float(cost_diff),
                    "current_value": float(cur_val),
                    "status": status,
                }
            )

        return {
            "summary": {
                "holdings_count": len(holdings),
                "orders_count": len(orders),
                "exact_qty_matches": exact_qty,
                "exact_cost_matches": exact_cost,
                "total_reported_cost": float(sum((Decimal(h["invested_value"]) for h in holdings), Decimal("0"))),
                "total_fifo_cost": float(sum((Decimal(str(r["fifo_cost"])) for r in rows), Decimal("0"))),
                "total_current_value": float(sum((Decimal(h["current_value"]) for h in holdings), Decimal("0"))),
            },
            "items": rows,
        }
    finally:
        conn.close()


def get_paytm_mf_audit(user_id: int = 1) -> Dict[str, Any]:
    conn = get_connection()
    try:
        paytm_h = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM consolidated_holdings WHERE user_id = ? AND source_system = 'Paytm_PDF' AND asset_class = 'Mutual Fund'",
                (user_id,),
            ).fetchall()
        ]
        cams_h = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM consolidated_holdings WHERE user_id = ? AND source_system = 'CAMS_PDF' AND asset_class = 'Mutual Fund'",
                (user_id,),
            ).fetchall()
        ]
        paytm_orders = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM consolidated_transactions WHERE user_id = ? AND source_system = 'Paytm_PDF' AND asset_class = 'Mutual Fund'",
                (user_id,),
            ).fetchall()
        ]
        cams_orders = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM consolidated_transactions WHERE user_id = ? AND source_system = 'CAMS_PDF' AND asset_class = 'Mutual Fund'",
                (user_id,),
            ).fetchall()
        ]

        # Map Paytm scheme -> folio_no from Paytm MF orders
        scheme_folio: Dict[str, str] = {}
        for o in paytm_orders:
            if o.get("folio_no"):
                scheme_folio[_norm_name(o["instrument_name"])] = _norm_folio(o["folio_no"])

        used_cams_ids = set()
        rows: List[Dict[str, Any]] = []
        status_counts: Dict[str, int] = {}

        for p in paytm_h:
            p_norm = _norm_name(p["instrument_name"])
            p_words = set(p_norm.split())
            p_units = Decimal(p["quantity"])
            p_folio = scheme_folio.get(p_norm)

            candidates = [c for c in cams_h if c["id"] not in used_cams_ids]
            if p_folio:
                folio_cands = [c for c in candidates if _norm_folio(c.get("folio_no")) == p_folio]
                if folio_cands:
                    candidates = folio_cands

            matched_c = None
            if candidates:
                matched_c = max(
                    candidates,
                    key=lambda c: (
                        len(p_words & set(_norm_name(c["instrument_name"]).split())),
                        -abs(p_units - Decimal(c["quantity"])),
                    ),
                )
                # Ensure reasonable match (unit diff <= 1 or strong name overlap)
                if (
                    abs(p_units - Decimal(matched_c["quantity"])) > Decimal("5")
                    and len(p_words & set(_norm_name(matched_c["instrument_name"]).split())) < 2
                ):
                    matched_c = None

            if matched_c:
                used_cams_ids.add(matched_c["id"])
                c_units = Decimal(matched_c["quantity"])
                unit_diff = (p_units - c_units).quantize(Decimal("0.001"))
                status = "MATCHED" if abs(unit_diff) <= Decimal("0.05") else "UNIT_MISMATCH"
                status_counts[status] = status_counts.get(status, 0) + 1
                rows.append(
                    {
                        "status": status,
                        "folio_no": _norm_folio(matched_c.get("folio_no")) or p_folio or "—",
                        "paytm_scheme": p["instrument_name"],
                        "cams_scheme": matched_c["instrument_name"],
                        "isin": matched_c.get("isin"),
                        "paytm_units": float(p_units),
                        "cams_units": float(c_units),
                        "unit_diff": float(unit_diff),
                        "paytm_value": float(Decimal(p["current_value"])),
                        "cams_value": float(Decimal(matched_c["current_value"])),
                    }
                )
            else:
                status_counts["ONLY_IN_PAYTM"] = status_counts.get("ONLY_IN_PAYTM", 0) + 1
                rows.append(
                    {
                        "status": "ONLY_IN_PAYTM",
                        "folio_no": p_folio or "—",
                        "paytm_scheme": p["instrument_name"],
                        "cams_scheme": None,
                        "isin": None,
                        "paytm_units": float(p_units),
                        "cams_units": None,
                        "unit_diff": None,
                        "paytm_value": float(Decimal(p["current_value"])),
                        "cams_value": None,
                    }
                )

        def _sig(t: Dict[str, Any]) -> tuple:
            return (
                t["execution_date"],
                t["transaction_type"],
                str(Decimal(t["quantity"]).quantize(Decimal("0.01"))),
            )

        p_sigs = {_sig(t) for t in paytm_orders}
        c_sigs = {_sig(t) for t in cams_orders}

        return {
            "summary": {
                "paytm_count": len(paytm_h),
                "paytm_total_value": float(sum((Decimal(x["current_value"]) for x in paytm_h), Decimal("0"))),
                "paytm_total_invested": float(sum((Decimal(x["invested_value"]) for x in paytm_h), Decimal("0"))),
                "status_counts": status_counts,
                "paytm_orders_count": len(paytm_orders),
                "paytm_confirmed_in_cams": len(p_sigs & c_sigs),
            },
            "items": rows,
        }
    finally:
        conn.close()


def _fifo_lots_with_dates(
    txs: List[Dict[str, Any]],
    key_fn,
    corporate_actions: List[Dict[str, Any]] | None = None,
) -> Dict[str, deque]:
    """Build remaining open FIFO lots using the shared corporate-action-aware FIFO engine."""
    from app.fifo_engine import run_fifo_with_corporate_actions

    rem_by_key, _, _ = run_fifo_with_corporate_actions(txs, corporate_actions, key_fn=key_fn)
    return {
        k: deque([[lot.qty, lot.unit_cost, lot.buy_date] for lot in q])
        for k, q in rem_by_key.items()
    }


def get_holding_horizon_analysis(as_of: str | None = None, user_id: int = 1) -> Dict[str, Any]:
    from app.fifo_engine import load_approved_corporate_actions
    from app.fund_classifier import classify_tax_asset_type
    from app.tax_rules import classify_term_and_rate

    as_of_date = date.fromisoformat(as_of) if as_of else date.today()
    cutoff = (as_of_date - timedelta(days=365)).isoformat()
    conn = get_connection()
    try:
        # Unified primary Indian holdings (matches Overview, Balance Sheet, Rebalance, Stress Test)
        holdings, _, _ = load_current_holdings(conn, user_id)
        approved_actions = load_approved_corporate_actions(conn, user_id)

        # 1. Groww Stocks/ETF/Bond FIFO lots
        groww_eq_txs = [
            dict(r)
            for r in conn.execute(
                f"SELECT * FROM consolidated_transactions WHERE user_id = ? AND source_system = 'Groww' AND asset_class IN ('Equity', 'ETF', 'Bond') AND {EXECUTED_ORDER_SQL} ORDER BY execution_date ASC, id ASC",
                (user_id,),
            ).fetchall()
            if is_executed_order_status(r.get("order_status"))
        ]
        groww_eq_lots = _fifo_lots_with_dates(groww_eq_txs, lambda t: t.get("isin"), approved_actions)

        # 2. Paytm Stocks/ETF FIFO lots (Paytm_EQ + gap-fill Paytm_ATS)
        eq_trades = [
            dict(r)
            for r in conn.execute(
                f"SELECT * FROM consolidated_transactions WHERE user_id = ? AND source_system = 'Paytm_EQ' AND {EXECUTED_ORDER_SQL} ORDER BY execution_date ASC, id ASC",
                (user_id,),
            ).fetchall()
            if is_executed_order_status(r.get("order_status"))
        ]
        eq_keys = {(t["execution_date"], t["isin"], t["transaction_type"]) for t in eq_trades}
        ats_trades = [
            dict(r)
            for r in conn.execute(
                f"SELECT * FROM consolidated_transactions WHERE user_id = ? AND source_system = 'Paytm_ATS' AND {EXECUTED_ORDER_SQL} ORDER BY execution_date ASC, id ASC",
                (user_id,),
            ).fetchall()
            if is_executed_order_status(r.get("order_status"))
        ]
        gap_ats = [t for t in ats_trades if (t["execution_date"], t["isin"], t["transaction_type"]) not in eq_keys]
        paytm_eq_txs = sorted(eq_trades + gap_ats, key=lambda t: (t["execution_date"], t["id"]))
        paytm_eq_lots = _fifo_lots_with_dates(paytm_eq_txs, lambda t: t.get("isin"), approved_actions)

        # 2b. Zerodha Equity FIFO lots from Zerodha tradebook
        zerodha_txs = [
            dict(r)
            for r in conn.execute(
                f"SELECT * FROM consolidated_transactions WHERE user_id = ? AND source_system = 'Zerodha' AND {EXECUTED_ORDER_SQL} ORDER BY execution_date ASC, id ASC",
                (user_id,),
            ).fetchall()
            if is_executed_order_status(r.get("order_status"))
        ]
        zerodha_lots = _fifo_lots_with_dates(zerodha_txs, lambda t: t.get("isin"), approved_actions)
        zerodha_earliest_date = zerodha_txs[0]["execution_date"] if zerodha_txs else None

        # 3. MF FIFO lots from CAMS_PDF (by normalized folio + name) and Groww MF orders (for Demat MFs)
        cams_mf_txs = [
            dict(r)
            for r in conn.execute(
                f"SELECT * FROM consolidated_transactions WHERE user_id = ? AND source_system = 'CAMS_PDF' AND asset_class = 'Mutual Fund' AND {EXECUTED_ORDER_SQL} ORDER BY execution_date ASC, id ASC",
                (user_id,),
            ).fetchall()
            if is_executed_order_status(r.get("order_status"))
        ]
        cams_mf_by_folio: Dict[str, List[Dict[str, Any]]] = {}
        for t in cams_mf_txs:
            cams_mf_by_folio.setdefault(_norm_folio(t.get("folio_no")), []).append(t)

        groww_mf_txs = [
            dict(r)
            for r in conn.execute(
                f"SELECT * FROM consolidated_transactions WHERE user_id = ? AND source_system = 'Groww' AND asset_class = 'Mutual Fund' AND {EXECUTED_ORDER_SQL} ORDER BY execution_date ASC, id ASC",
                (user_id,),
            ).fetchall()
            if is_executed_order_status(r.get("order_status"))
        ]
        groww_mf_lots = _fifo_lots_with_dates(groww_mf_txs, lambda t: _norm_name(t.get("instrument_name")), approved_actions)

        paytm_mf_txs = [
            dict(r)
            for r in conn.execute(
                f"SELECT * FROM consolidated_transactions WHERE user_id = ? AND source_system = 'Paytm_PDF' AND asset_class = 'Mutual Fund' AND {EXECUTED_ORDER_SQL} ORDER BY execution_date ASC, id ASC",
                (user_id,),
            ).fetchall()
            if is_executed_order_status(r.get("order_status"))
        ]
        paytm_mf_lots = _fifo_lots_with_dates(paytm_mf_txs, lambda t: _norm_name(t.get("instrument_name")), approved_actions)

        def _empty_bucket() -> Dict[str, Decimal]:
            return {
                "lt_invested": Decimal("0"),
                "lt_current": Decimal("0"),
                "st_invested": Decimal("0"),
                "st_current": Decimal("0"),
                "unclassified_invested": Decimal("0"),
                "unclassified_current": Decimal("0"),
            }

        totals = {
            "All": _empty_bucket(),
            "Groww": _empty_bucket(),
            "Paytm Money": _empty_bucket(),
            "Zerodha": _empty_bucket(),
        }
        items: List[Dict[str, Any]] = []

        for h in holdings:
            if h["source_system"] == "Zerodha":
                plat = "Zerodha"
            elif h["source_platform"] in ("Paytm Money", "External"):
                plat = "Paytm Money"
            else:
                plat = "Groww"
            qty = Decimal(h["quantity"])
            inv = Decimal(h["invested_value"])
            cur = Decimal(h["current_value"])

            lots: deque = deque()
            if h["source_system"] == "Zerodha":
                z_lots = zerodha_lots.get(h.get("isin") or "", deque())
                if z_lots:
                    lots = z_lots
                elif zerodha_earliest_date:
                    lots = deque([[qty, inv / qty if qty > 0 else Decimal("0"), zerodha_earliest_date]])
            elif h["source_system"] == "Paytm_PDF" and h["asset_class"] != "Mutual Fund":
                lots = paytm_eq_lots.get(h.get("isin") or "", deque())
            elif h["asset_class"] != "Mutual Fund":
                lots = groww_eq_lots.get(h.get("isin") or "", deque())
            else:
                # Mutual Fund: try matching CAMS_PDF transactions in same folio first
                folio = _norm_folio(h.get("folio_no"))
                folio_txs = cams_mf_by_folio.get(folio, []) if folio else []
                if folio_txs:
                    h_words = set(_norm_name(h["instrument_name"]).split())
                    # Group folio_txs by instrument_name and pick best name match
                    by_name: Dict[str, List[Dict[str, Any]]] = {}
                    for ft in folio_txs:
                        by_name.setdefault(ft["instrument_name"], []).append(ft)
                    best_name = max(
                        by_name.keys(),
                        key=lambda nm: len(h_words & set(_norm_name(nm).split())),
                    )
                    lots = _fifo_lots_with_dates(by_name[best_name], lambda t: t["instrument_name"], approved_actions).get(
                        best_name, deque()
                    )
                if not lots and h["source_system"] == "Paytm_PDF":
                    lots = paytm_mf_lots.get(_norm_name(h["instrument_name"]), deque())
                if not lots:
                    lots = groww_mf_lots.get(_norm_name(h["instrument_name"]), deque())

            tax_asset_type = classify_tax_asset_type(
                h["asset_class"],
                h["instrument_name"],
                category=h.get("category"),
                market="IN",
            )
            lt_qty = Decimal("0")
            lt_cost = Decimal("0")
            st_qty = Decimal("0")
            st_cost = Decimal("0")

            for lq, lp, ldt in lots:
                buy_dt = date.fromisoformat(str(ldt)[:10])
                term_info = classify_term_and_rate(tax_asset_type, buy_dt, as_of_date)
                if term_info["term"] == "LTCG":
                    lt_qty += lq
                    lt_cost += lq * lp
                else:
                    st_qty += lq
                    st_cost += lq * lp

            matched_qty = lt_qty + st_qty
            if matched_qty > 0 and qty > 0:
                # Scale current value proportionally; scale invested if FIFO covers all units
                lt_ratio = min(Decimal("1"), lt_qty / qty)
                st_ratio = min(Decimal("1") - lt_ratio, st_qty / qty)
                unclass_ratio = max(Decimal("0"), Decimal("1") - lt_ratio - st_ratio)

                lt_cur = (cur * lt_ratio).quantize(Decimal("0.01"))
                st_cur = (cur * st_ratio).quantize(Decimal("0.01"))
                unclass_cur = (cur * unclass_ratio).quantize(Decimal("0.01"))

                # Use holding's invested_value apportioned if FIFO matches qty, else exact FIFO cost
                if abs(matched_qty - qty) <= Decimal("0.5"):
                    lt_inv = (inv * lt_ratio).quantize(Decimal("0.01"))
                    st_inv = (inv - lt_inv).quantize(Decimal("0.01"))
                    unclass_inv = Decimal("0")
                else:
                    lt_inv = lt_cost.quantize(Decimal("0.01"))
                    st_inv = st_cost.quantize(Decimal("0.01"))
                    unclass_inv = (inv - lt_inv - st_inv).quantize(Decimal("0.01"))
            else:
                lt_cur = Decimal("0")
                st_cur = Decimal("0")
                lt_inv = Decimal("0")
                st_inv = Decimal("0")
                unclass_inv = inv
                unclass_cur = cur

            for bkey in ("All", plat):
                totals[bkey]["lt_invested"] += lt_inv
                totals[bkey]["lt_current"] += lt_cur
                totals[bkey]["st_invested"] += st_inv
                totals[bkey]["st_current"] += st_cur
                totals[bkey]["unclassified_invested"] += unclass_inv
                totals[bkey]["unclassified_current"] += unclass_cur

            items.append(
                {
                    "platform": plat,
                    "asset_class": h["asset_class"],
                    "instrument_name": h["instrument_name"],
                    "lt_invested": float(lt_inv),
                    "lt_current": float(lt_cur),
                    "lt_pnl": float((lt_cur - lt_inv).quantize(Decimal("0.01"))),
                    "st_invested": float(st_inv),
                    "st_current": float(st_cur),
                    "st_pnl": float((st_cur - st_inv).quantize(Decimal("0.01"))),
                    "unclassified_invested": float(unclass_inv),
                    "unclassified_current": float(unclass_cur),
                    "unclassified_pnl": float((unclass_cur - unclass_inv).quantize(Decimal("0.01"))),
                }
            )

        def _fmt_bucket(b: Dict[str, Decimal]) -> Dict[str, Any]:
            tot_cur = b["lt_current"] + b["st_current"] + b["unclassified_current"]
            return {
                "lt_invested": float(b["lt_invested"]),
                "lt_current": float(b["lt_current"]),
                "lt_pnl": float((b["lt_current"] - b["lt_invested"]).quantize(Decimal("0.01"))),
                "lt_pct": float((b["lt_current"] / tot_cur * Decimal("100")).quantize(Decimal("0.01")))
                if tot_cur > 0
                else 0.0,
                "st_invested": float(b["st_invested"]),
                "st_current": float(b["st_current"]),
                "st_pnl": float((b["st_current"] - b["st_invested"]).quantize(Decimal("0.01"))),
                "st_pct": float((b["st_current"] / tot_cur * Decimal("100")).quantize(Decimal("0.01")))
                if tot_cur > 0
                else 0.0,
                "unclassified_invested": float(b["unclassified_invested"]),
                "unclassified_current": float(b["unclassified_current"]),
                "unclassified_pnl": float((b["unclassified_current"] - b["unclassified_invested"]).quantize(Decimal("0.01"))),
            }

        return {
            "cutoff_date": cutoff,
            "summary": {k: _fmt_bucket(v) for k, v in totals.items()},
            "items": items,
        }
    finally:
        conn.close()


def get_cdsl_cas_reconciliation(user_id: int = 1, as_of_date: Optional[str] = None) -> Dict[str, Any]:
    """Cross-verify Groww, Paytm Money, and Zerodha holdings against CDSL CAS depository snapshot."""
    conn = get_connection()
    try:
        snaps = [
            r["as_of_date"]
            for r in conn.execute(
                """
                SELECT DISTINCT as_of_date
                FROM consolidated_holdings
                WHERE user_id = ? AND source_system = 'CDSL_CAS' AND as_of_date IS NOT NULL
                ORDER BY as_of_date DESC
                """,
                (user_id,),
            ).fetchall()
        ]
        if not snaps:
            return {
                "has_cdsl_cas": False,
                "as_of_date": None,
                "available_snapshots": [],
                "summary": {
                    "cas_count": 0,
                    "broker_count": 0,
                    "cas_total_value": 0.0,
                    "broker_total_value": 0.0,
                    "status_counts": {},
                    "by_asset_class": [],
                },
                "items": [],
            }

        target_date = as_of_date if (as_of_date and as_of_date in snaps) else snaps[0]

        cas_rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT * FROM consolidated_holdings
                WHERE user_id = ? AND source_system = 'CDSL_CAS' AND as_of_date = ?
                ORDER BY current_value DESC
                """,
                (user_id, target_date),
            ).fetchall()
        ]

        broker_rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT * FROM consolidated_holdings
                WHERE user_id = ? AND market = 'IN'
                  AND source_system IN ('Groww', 'Paytm_PDF', 'Zerodha')
                ORDER BY current_value DESC
                """,
                (user_id,),
            ).fetchall()
        ]

        def _broker_dp(src: str) -> str:
            if src == "Groww":
                return "Groww"
            if src == "Zerodha":
                return "Zerodha"
            if src == "Paytm_PDF":
                return "Paytm Money"
            return src

        def _norm_folio(f: Optional[str]) -> str:
            return re.sub(r"\s+", "", str(f or "")).split("/")[0].upper()

        _MF_STOP = {"fund", "direct", "plan", "growth", "option", "regular", "dir", "gr", "dp", "erstwhile", "formerly", "mf", "idcw"}

        def _scheme_tokens(name: Optional[str]) -> set[str]:
            words = re.findall(r"[a-z0-9]+", (name or "").lower())
            return {w for w in words if len(w) > 1 and w not in _MF_STOP}

        broker_used: set[int] = set()
        items: List[Dict[str, Any]] = []

        # Match CDSL CAS rows against broker holdings
        for c in cas_rows:
            is_soa = (c.get("category") or "") == "Mutual Fund SoA"
            c_isin = (c.get("isin") or "").upper()
            c_qty = float(Decimal(str(c["quantity"])))
            c_val = float(Decimal(str(c["current_value"])))
            c_dp = c.get("folio_no") or "CDSL"

            match_b: Optional[Dict[str, Any]] = None
            if is_soa:
                c_folio = _norm_folio(c.get("folio_no"))
                c_toks = _scheme_tokens(c.get("instrument_name"))
                # Pass 1: exact ISIN + normalized folio
                for b in broker_rows:
                    if b["id"] in broker_used or b["asset_class"] != "Mutual Fund":
                        continue
                    if c_isin and (b.get("isin") or "").upper() == c_isin and _norm_folio(b.get("folio_no")) == c_folio:
                        match_b = b
                        break
                # Pass 2: normalized folio + scheme token overlap (handles broker rows without ISIN)
                if not match_b and c_folio:
                    best_score = 0.0
                    for b in broker_rows:
                        if b["id"] in broker_used or b["asset_class"] != "Mutual Fund":
                            continue
                        if _norm_folio(b.get("folio_no")) != c_folio:
                            continue
                        b_toks = _scheme_tokens(b.get("instrument_name"))
                        if not c_toks or not b_toks:
                            continue
                        overlap = len(c_toks & b_toks) / max(1, min(len(c_toks), len(b_toks)))
                        if overlap >= 0.5 and overlap > best_score:
                            best_score = overlap
                            match_b = b
                # Pass 3: exact ISIN (if folio format differed or missing in broker)
                if not match_b and c_isin:
                    for b in broker_rows:
                        if b["id"] in broker_used or b["asset_class"] != "Mutual Fund":
                            continue
                        if (b.get("isin") or "").upper() == c_isin:
                            match_b = b
                            break
                # Pass 4: scheme token overlap + close unit count (fallback when broker has no folio/ISIN)
                if not match_b and c_toks:
                    best_score = 0.0
                    for b in broker_rows:
                        if b["id"] in broker_used or b["asset_class"] != "Mutual Fund":
                            continue
                        b_toks = _scheme_tokens(b.get("instrument_name"))
                        if not b_toks:
                            continue
                        overlap = len(c_toks & b_toks) / max(1, min(len(c_toks), len(b_toks)))
                        if overlap >= 0.65 and overlap > best_score:
                            best_score = overlap
                            match_b = b
            else:
                # Demat holding: match by (DP/Broker, ISIN) first, then ISIN, then MF scheme token fallback
                for b in broker_rows:
                    if b["id"] in broker_used:
                        continue
                    if _broker_dp(b["source_system"]) == c_dp and (b.get("isin") or "").upper() == c_isin:
                        match_b = b
                        break
                if not match_b and c_isin:
                    for b in broker_rows:
                        if b["id"] in broker_used:
                            continue
                        if (b.get("isin") or "").upper() == c_isin and b["asset_class"] != "Mutual Fund":
                            match_b = b
                            break
                if not match_b and c["asset_class"] == "Mutual Fund":
                    c_toks = _scheme_tokens(c.get("instrument_name"))
                    best_score = 0.0
                    for b in broker_rows:
                        if b["id"] in broker_used or b["asset_class"] != "Mutual Fund":
                            continue
                        if _broker_dp(b["source_system"]) != c_dp:
                            continue
                        b_toks = _scheme_tokens(b.get("instrument_name"))
                        if not c_toks or not b_toks:
                            continue
                        overlap = len(c_toks & b_toks) / max(1, min(len(c_toks), len(b_toks)))
                        if overlap >= 0.55 and overlap > best_score:
                            best_score = overlap
                            match_b = b

            if match_b:
                broker_used.add(match_b["id"])
                b_qty = float(Decimal(str(match_b["quantity"])))
                b_val = float(Decimal(str(match_b["current_value"])))
                q_diff = round(b_qty - c_qty, 4)
                v_diff = round(b_val - c_val, 2)
                status = "MATCHED" if abs(q_diff) <= 0.01 else "QTY_DIFF"
                items.append(
                    {
                        "status": status,
                        "asset_class": c["asset_class"],
                        "dp_or_source": "MF SoA (CAMS/KFIN)" if is_soa else c_dp,
                        "broker_source": _broker_dp(match_b["source_system"]),
                        "isin": c_isin,
                        "folio_no": c.get("folio_no") or "",
                        "instrument_name": c["instrument_name"],
                        "broker_qty": round(b_qty, 3),
                        "cas_qty": round(c_qty, 3),
                        "qty_diff": round(q_diff, 3),
                        "broker_value": round(b_val, 2),
                        "cas_value": round(c_val, 2),
                        "value_diff": v_diff,
                    }
                )
            else:
                items.append(
                    {
                        "status": "ONLY_IN_CDSL_CAS",
                        "asset_class": c["asset_class"],
                        "dp_or_source": "MF SoA (CAMS/KFIN)" if is_soa else c_dp,
                        "broker_source": "—",
                        "isin": c_isin,
                        "folio_no": c.get("folio_no") or "",
                        "instrument_name": c["instrument_name"],
                        "broker_qty": 0.0,
                        "cas_qty": round(c_qty, 3),
                        "qty_diff": round(-c_qty, 3),
                        "broker_value": 0.0,
                        "cas_value": round(c_val, 2),
                        "value_diff": round(-c_val, 2),
                    }
                )

        # Also mark duplicate MF holdings across Groww & Paytm Money (where Groww tracks external Paytm/CAMS folios)
        # so they aren't falsely flagged as ONLY_IN_BROKER
        matched_mf_sigs = [
            (_scheme_tokens(it["instrument_name"]), round(it["cas_qty"], 2))
            for it in items
            if it["asset_class"] == "Mutual Fund" and it["cas_qty"] > 0
        ]

        # Remaining broker holdings not found in CDSL CAS snapshot
        for b in broker_rows:
            if b["id"] in broker_used:
                continue
            b_qty = float(Decimal(str(b["quantity"])))
            if b["asset_class"] == "Mutual Fund":
                b_toks = _scheme_tokens(b.get("instrument_name"))
                is_dup_tracked = any(
                    abs(b_qty - mq) <= 0.05
                    and b_toks
                    and mt
                    and (len(b_toks & mt) / max(1, min(len(b_toks), len(mt)))) >= 0.55
                    for mt, mq in matched_mf_sigs
                )
                if is_dup_tracked:
                    continue
            b_val = float(Decimal(str(b["current_value"])))
            b_dp = _broker_dp(b["source_system"])
            items.append(
                {
                    "status": "ONLY_IN_BROKER",
                    "asset_class": b["asset_class"],
                    "dp_or_source": b_dp,
                    "broker_source": b_dp,
                    "isin": (b.get("isin") or "").upper(),
                    "folio_no": b.get("folio_no") or "",
                    "instrument_name": b["instrument_name"],
                    "broker_qty": round(b_qty, 3),
                    "cas_qty": 0.0,
                    "qty_diff": round(b_qty, 3),
                    "broker_value": round(b_val, 2),
                    "cas_value": 0.0,
                    "value_diff": round(b_val, 2),
                }
            )

        status_counts: Dict[str, int] = {}
        by_cls: Dict[str, Dict[str, Any]] = {}
        for it in items:
            st = it["status"]
            status_counts[st] = status_counts.get(st, 0) + 1
            ac = it["asset_class"]
            bucket = by_cls.setdefault(
                ac,
                {"asset_class": ac, "cas_value": 0.0, "broker_value": 0.0, "matched": 0, "total": 0},
            )
            bucket["cas_value"] = round(bucket["cas_value"] + it["cas_value"], 2)
            bucket["broker_value"] = round(bucket["broker_value"] + it["broker_value"], 2)
            bucket["total"] += 1
            if st == "MATCHED":
                bucket["matched"] += 1

        dedup_broker_items = [it for it in items if it["status"] != "ONLY_IN_CDSL_CAS"]
        return {
            "has_cdsl_cas": True,
            "as_of_date": target_date,
            "available_snapshots": snaps,
            "summary": {
                "cas_count": len(cas_rows),
                "broker_count": len(dedup_broker_items),
                "cas_total_value": round(sum(float(Decimal(str(c["current_value"]))) for c in cas_rows), 2),
                "broker_total_value": round(sum(it["broker_value"] for it in dedup_broker_items), 2),
                "status_counts": status_counts,
                "by_asset_class": sorted(by_cls.values(), key=lambda x: x["cas_value"], reverse=True),
            },
            "items": items,
        }
    finally:
        conn.close()
