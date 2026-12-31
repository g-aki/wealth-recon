from __future__ import annotations

from calendar import monthrange
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Set


def _parse_date(val: Any) -> Optional[date]:
    if isinstance(val, date):
        return val
    if not val:
        return None
    s = str(val).strip()[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _expected_pay_date(year: int, month: int) -> date:
    last_day = monthrange(year, month)[1]
    return date(year, month, last_day)


_GENERIC_EMPLOYER_WORDS = {
    "india", "private", "limited", "ltd", "pvt", "corp", "corporation",
    "company", "technologies", "technology", "solutions", "services", "software",
    "systems", "global", "holdings", "international", "group",
}


def _narration_matches_employer(narration: str, employer_name: str) -> bool:
    nar_low = narration.lower()
    tokens = [
        t for t in employer_name.lower().replace(".", " ").split()
        if len(t) >= 4 and t not in _GENERIC_EMPLOYER_WORDS
    ]
    if any(t in nar_low for t in tokens):
        return True
    return any(k in nar_low for k in ("salary", "payroll", "sal cr", "sal credit", "salary credit", "sal/", "pay cr"))


def reconcile_salary_with_bank(
    salary_records: List[Dict[str, Any]],
    bank_transactions: List[Dict[str, Any]],
    amount_tolerance: float = 5.0,
    window_before_days: int = 7,
    window_after_days: int = 12,
) -> Dict[str, Any]:
    """Reconcile payslip net_salary against bank_transactions credits (Phase 9)."""
    credits = [
        {
            "id": int(tx["id"]),
            "bank_name": str(tx.get("bank_name") or "Bank"),
            "date": _parse_date(tx.get("transaction_date")),
            "date_str": str(tx.get("transaction_date") or "")[:10],
            "narration": str(tx.get("narration") or ""),
            "credit": float(tx.get("credit") or 0),
        }
        for tx in bank_transactions
        if float(tx.get("credit") or 0) > 0 and _parse_date(tx.get("transaction_date")) is not None
    ]

    used_tx_ids: Set[int] = set()
    rows: List[Dict[str, Any]] = []
    counts = {
        "matched": 0,
        "matched_with_timing_diff": 0,
        "amount_mismatch": 0,
        "missing_bank_credit": 0,
    }

    sorted_records = sorted(
        salary_records,
        key=lambda r: (int(r.get("payslip_year") or 0), int(r.get("payslip_month") or 0), int(r.get("id") or 0)),
        reverse=True,
    )

    for r in sorted_records:
        rid = int(r["id"])
        yr = int(r.get("payslip_year") or 1970)
        mo = int(r.get("payslip_month") or 1)
        period = str(r.get("pay_period") or f"{yr:04d}-{mo:02d}")
        emp_name = str(r.get("employer_name") or "Unknown")
        net_sal = float(r.get("net_salary") or 0)
        exp_date = _parse_date(r.get("payment_date")) or _expected_pay_date(yr, mo)

        win_start = exp_date - timedelta(days=window_before_days)
        win_end = exp_date + timedelta(days=window_after_days)

        # Find best candidate credit in window
        candidates = [
            tx
            for tx in credits
            if tx["id"] not in used_tx_ids and win_start <= tx["date"] <= win_end
        ]

        exact_matches = [
            tx for tx in candidates if abs(tx["credit"] - net_sal) <= amount_tolerance
        ]
        # Prefer employer-narration match, then closest date
        exact_matches.sort(
            key=lambda tx: (
                0 if _narration_matches_employer(tx["narration"], emp_name) else 1,
                abs((tx["date"] - exp_date).days),
            )
        )

        if exact_matches:
            best = exact_matches[0]
            used_tx_ids.add(best["id"])
            diff_days = (best["date"] - exp_date).days
            is_next_month = (best["date"].year, best["date"].month) != (exp_date.year, exp_date.month)
            if is_next_month or abs(diff_days) > 3:
                status = "MATCHED_WITH_TIMING_DIFF"
                counts["matched_with_timing_diff"] += 1
            else:
                status = "MATCHED"
                counts["matched"] += 1

            rows.append(
                {
                    "salary_record_id": rid,
                    "pay_period": period,
                    "employer_name": emp_name,
                    "net_salary": round(net_sal, 2),
                    "expected_date": exp_date.isoformat(),
                    "status": status,
                    "bank_tx_id": best["id"],
                    "bank_name": best["bank_name"],
                    "bank_date": best["date_str"],
                    "bank_credit": round(best["credit"], 2),
                    "bank_narration": best["narration"],
                    "amount_diff": round(best["credit"] - net_sal, 2),
                    "timing_diff_days": diff_days,
                }
            )
            continue

        # Check for employer-tagged credit with amount mismatch
        nar_candidates = [
            tx for tx in candidates if _narration_matches_employer(tx["narration"], emp_name)
        ]
        if nar_candidates:
            nar_candidates.sort(key=lambda tx: abs(tx["credit"] - net_sal))
            best = nar_candidates[0]
            used_tx_ids.add(best["id"])
            counts["amount_mismatch"] += 1
            rows.append(
                {
                    "salary_record_id": rid,
                    "pay_period": period,
                    "employer_name": emp_name,
                    "net_salary": round(net_sal, 2),
                    "expected_date": exp_date.isoformat(),
                    "status": "AMOUNT_MISMATCH",
                    "bank_tx_id": best["id"],
                    "bank_name": best["bank_name"],
                    "bank_date": best["date_str"],
                    "bank_credit": round(best["credit"], 2),
                    "bank_narration": best["narration"],
                    "amount_diff": round(best["credit"] - net_sal, 2),
                    "timing_diff_days": (best["date"] - exp_date).days,
                }
            )
            continue

        counts["missing_bank_credit"] += 1
        rows.append(
            {
                "salary_record_id": rid,
                "pay_period": period,
                "employer_name": emp_name,
                "net_salary": round(net_sal, 2),
                "expected_date": exp_date.isoformat(),
                "status": "MISSING_BANK_CREDIT",
                "bank_tx_id": None,
                "bank_name": None,
                "bank_date": None,
                "bank_credit": None,
                "bank_narration": None,
                "amount_diff": None,
                "timing_diff_days": None,
            }
        )

    # Identify unmatched bank credits that look like salary credits
    known_employers = {str(r.get("employer_name") or "") for r in salary_records}
    unmatched_salary_credits = []
    for tx in credits:
        if tx["id"] in used_tx_ids or tx["credit"] < 10000:
            continue
        nar_low = tx["narration"].lower()
        looks_like_salary = "salary" in nar_low or "payroll" in nar_low or any(
            _narration_matches_employer(tx["narration"], emp) for emp in known_employers if emp
        )
        if looks_like_salary:
            unmatched_salary_credits.append(
                {
                    "bank_tx_id": tx["id"],
                    "bank_name": tx["bank_name"],
                    "bank_date": tx["date_str"],
                    "bank_credit": round(tx["credit"], 2),
                    "bank_narration": tx["narration"],
                    "status": "MISSING_PAYSLIP",
                }
            )

    return {
        "summary": {
            **counts,
            "total_payslips": len(salary_records),
            "unmatched_salary_credits": len(unmatched_salary_credits),
            "bank_transactions_loaded": len(credits),
        },
        "items": rows,
        "unmatched_credits": unmatched_salary_credits[:50],
    }


def get_salary_bank_reconciliation(
    conn,
    user_id: int,
    employer_id: Optional[int] = None,
    fy: Optional[str] = None,
    year: Optional[int] = None,
    start_period: Optional[str] = None,
    end_period: Optional[str] = None,
) -> Dict[str, Any]:
    from app.salary.analytics import indian_fy_label

    salary_rows = conn.execute(
        """
        SELECT r.id, r.employer_id, r.pay_period, r.payslip_month, r.payslip_year, r.payment_date, r.net_salary, e.employer_name
        FROM salary_records r
        JOIN salary_employers e ON e.id = r.employer_id
        WHERE r.user_id = ?
        ORDER BY r.payslip_year DESC, r.payslip_month DESC
        """,
        (user_id,),
    ).fetchall()
    filtered = []
    for r in salary_rows:
        if employer_id is not None and int(r.get("employer_id") or 0) != employer_id:
            continue
        yr, mo = int(r.get("payslip_year") or 0), int(r.get("payslip_month") or 0)
        if fy and indian_fy_label(yr, mo) != fy:
            continue
        if year is not None and yr != year:
            continue
        per = str(r.get("pay_period") or "")
        if start_period and per < start_period:
            continue
        if end_period and per > end_period:
            continue
        filtered.append(r)

    bank_rows = conn.execute(
        "SELECT id, bank_name, transaction_date, narration, credit FROM bank_transactions WHERE user_id = ? AND credit > 0 ORDER BY transaction_date DESC",
        (user_id,),
    ).fetchall()
    return reconcile_salary_with_bank(filtered, bank_rows)
