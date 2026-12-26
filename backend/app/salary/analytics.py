from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional


def indian_fy_label(year: int, month: int) -> str:
    start_year = year if month >= 4 else year - 1
    return f"FY {start_year}-{str(start_year + 1)[-2:]}"


def _fy_sort_key(fy_label: str) -> int:
    try:
        return int(fy_label.split()[1].split("-")[0])
    except Exception:
        return 0


def _months_between(start_period: str, end_period: str) -> int:
    try:
        s = datetime.strptime(start_period[:7], "%Y-%m")
        e = datetime.strptime(end_period[:7], "%Y-%m")
        return (e.year - s.year) * 12 + (e.month - s.month)
    except Exception:
        return 0


def compute_salary_analytics(
    records: List[Dict[str, Any]],
    components: List[Dict[str, Any]],
    employer_id: Optional[int] = None,
    fy: Optional[str] = None,
    year: Optional[int] = None,
    start_period: Optional[str] = None,
    end_period: Optional[str] = None,
) -> Dict[str, Any]:
    """Compute Phases 6-8 salary overview, earnings/deductions trends, and growth/CAGR."""
    all_employers = sorted(
        {
            (int(r["employer_id"]), str(r.get("employer_name") or "Unknown"))
            for r in records
            if r.get("employer_id") is not None
        },
        key=lambda x: x[1],
    )
    all_fys = sorted(
        {
            indian_fy_label(int(r["payslip_year"]), int(r["payslip_month"]))
            for r in records
            if r.get("payslip_year") and r.get("payslip_month")
        },
        key=_fy_sort_key,
        reverse=True,
    )
    all_years = sorted(
        {int(r["payslip_year"]) for r in records if r.get("payslip_year")},
        reverse=True,
    )

    filtered_records = []
    for r in records:
        if employer_id is not None and int(r.get("employer_id") or 0) != employer_id:
            continue
        r_yr = int(r.get("payslip_year") or 0)
        r_mo = int(r.get("payslip_month") or 0)
        r_fy = indian_fy_label(r_yr, r_mo) if r_yr and r_mo else ""
        if fy and r_fy != fy:
            continue
        if year is not None and r_yr != year:
            continue
        r_period = str(r.get("pay_period") or f"{r_yr:04d}-{r_mo:02d}")
        if start_period and r_period < start_period:
            continue
        if end_period and r_period > end_period:
            continue
        filtered_records.append(r)

    # Sort chronologically for trends
    filtered_records.sort(key=lambda r: (int(r.get("payslip_year") or 0), int(r.get("payslip_month") or 0), int(r.get("id") or 0)))

    rec_ids = {int(r["id"]) for r in filtered_records if r.get("id") is not None}
    comps_by_rec: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    for c in components:
        rid = int(c.get("salary_record_id") or 0)
        if rid in rec_ids:
            comps_by_rec[rid].append(c)

    if not filtered_records:
        return {
            "filters": {
                "employers": [{"id": eid, "name": ename} for eid, ename in all_employers],
                "financial_years": all_fys,
                "calendar_years": all_years,
            },
            "overview": {
                "records_count": 0,
                "months_covered": 0,
                "latest_period": None,
                "latest_gross": 0.0,
                "latest_net": 0.0,
                "total_earnings": 0.0,
                "total_deductions": 0.0,
                "total_net": 0.0,
                "total_employer_contributions": 0.0,
                "total_tds": 0.0,
                "total_employee_epf": 0.0,
                "total_vpf": 0.0,
                "total_professional_tax": 0.0,
                "total_bonus": 0.0,
                "total_arrears": 0.0,
                "total_espp_deduction": 0.0,
                "total_non_cash_perq": 0.0,
                "take_home_pct": 0.0,
                "effective_tds_pct": 0.0,
                "deduction_pct": 0.0,
                "annualized_estimate_gross": 0.0,
                "annualized_estimate_net": 0.0,
            },
            "monthly_series": [],
            "fy_summary": [],
            "calendar_year_summary": [],
            "component_breakdown": {"earnings": [], "deductions": []},
            "employer_progression": [],
            "overall_cagr_pct": None,
        }

    total_earnings = 0.0
    total_deductions = 0.0
    total_net = 0.0
    total_er_contrib = 0.0
    total_tds = 0.0
    total_epf = 0.0
    total_vpf = 0.0
    total_pt = 0.0
    total_bonus = 0.0
    total_arrears = 0.0
    total_espp = 0.0
    total_perq = 0.0

    earning_cats: Dict[str, Dict[str, Any]] = {}
    deduction_cats: Dict[str, Dict[str, Any]] = {}
    fy_buckets: Dict[str, Dict[str, Any]] = {}
    cy_buckets: Dict[int, Dict[str, Any]] = {}
    emp_buckets: Dict[int, Dict[str, Any]] = {}
    monthly_series: List[Dict[str, Any]] = []

    bonus_cats = {"performance_bonus", "annual_bonus", "joining_bonus", "retention_bonus", "referral_bonus"}

    prev_gross: Optional[float] = None
    for r in filtered_records:
        rid = int(r["id"])
        gross = float(r.get("total_earnings") or 0)
        ded = float(r.get("total_deductions") or 0)
        net = float(r.get("net_salary") or 0)
        er_c = float(r.get("employer_contributions_total") or 0)
        yr = int(r.get("payslip_year") or 0)
        mo = int(r.get("payslip_month") or 0)
        period = str(r.get("pay_period") or f"{yr:04d}-{mo:02d}")
        emp_id = int(r.get("employer_id") or 0)
        emp_name = str(r.get("employer_name") or "Unknown")

        total_earnings += gross
        total_deductions += ded
        total_net += net
        total_er_contrib += er_c

        m_basic = 0.0
        m_hra = 0.0
        m_special = 0.0
        m_bonus = 0.0
        m_arrears = 0.0
        m_other_e = 0.0
        m_tds = 0.0
        m_epf = 0.0
        m_vpf = 0.0
        m_pt = 0.0
        m_espp = 0.0
        m_other_d = 0.0

        for c in comps_by_rec.get(rid, []):
            ctype = str(c.get("component_type") or "").upper()
            cat = str(c.get("category") or "")
            norm = str(c.get("normalized_name") or c.get("original_label") or cat)
            amt = float(c.get("amount") or 0)
            is_perq = bool(c.get("is_non_cash_perq", False))

            if ctype == "EARNING":
                b = earning_cats.setdefault(cat, {"category": cat, "name": norm, "total_amount": 0.0})
                b["total_amount"] += amt
                if is_perq:
                    total_perq += amt
                if cat == "basic_salary":
                    m_basic += amt
                elif cat == "hra":
                    m_hra += amt
                elif cat == "special_allowance":
                    m_special += amt
                elif cat in bonus_cats:
                    m_bonus += amt
                    total_bonus += amt
                elif cat == "arrears":
                    m_arrears += amt
                    total_arrears += amt
                else:
                    m_other_e += amt
            elif ctype == "DEDUCTION":
                b = deduction_cats.setdefault(cat, {"category": cat, "name": norm, "total_amount": 0.0})
                b["total_amount"] += amt
                if cat == "income_tax":
                    m_tds += amt
                    total_tds += amt
                elif cat == "employee_epf":
                    m_epf += amt
                    total_epf += amt
                elif cat == "vpf":
                    m_vpf += amt
                    total_vpf += amt
                elif cat == "professional_tax":
                    m_pt += amt
                    total_pt += amt
                elif cat == "espp_deduction":
                    m_espp += amt
                    total_espp += amt
                else:
                    m_other_d += amt

        mom_pct = None
        if prev_gross and prev_gross > 0:
            mom_pct = round(((gross - prev_gross) / prev_gross) * 100.0, 2)
        prev_gross = gross

        monthly_series.append(
            {
                "record_id": rid,
                "pay_period": period,
                "employer_name": emp_name,
                "gross": round(gross, 2),
                "deductions": round(ded, 2),
                "net": round(net, 2),
                "take_home_pct": round((net / gross) * 100.0, 2) if gross > 0 else 0.0,
                "basic": round(m_basic, 2),
                "hra": round(m_hra, 2),
                "special_allowance": round(m_special, 2),
                "bonus": round(m_bonus, 2),
                "arrears": round(m_arrears, 2),
                "other_earnings": round(m_other_e, 2),
                "tds": round(m_tds, 2),
                "epf": round(m_epf + m_vpf, 2),
                "pt": round(m_pt, 2),
                "espp": round(m_espp, 2),
                "other_deductions": round(m_other_d, 2),
                "mom_gross_change_pct": mom_pct,
            }
        )

        # FY aggregation
        r_fy = indian_fy_label(yr, mo)
        fyb = fy_buckets.setdefault(
            r_fy,
            {"financial_year": r_fy, "months": set(), "total_gross": 0.0, "total_deductions": 0.0, "total_net": 0.0, "total_tds": 0.0, "total_epf": 0.0},
        )
        fyb["months"].add(period)
        fyb["total_gross"] += gross
        fyb["total_deductions"] += ded
        fyb["total_net"] += net
        fyb["total_tds"] += m_tds
        fyb["total_epf"] += m_epf + m_vpf

        # Calendar Year aggregation
        cyb = cy_buckets.setdefault(
            yr,
            {"year": yr, "months": set(), "total_gross": 0.0, "total_deductions": 0.0, "total_net": 0.0, "total_tds": 0.0},
        )
        cyb["months"].add(period)
        cyb["total_gross"] += gross
        cyb["total_deductions"] += ded
        cyb["total_net"] += net
        cyb["total_tds"] += m_tds

        # Employer progression
        eb = emp_buckets.setdefault(
            emp_id,
            {
                "employer_id": emp_id,
                "employer_name": emp_name,
                "periods": [],
                "gross_list": [],
                "net_list": [],
                "ded_list": [],
                "total_tds": 0.0,
                "total_epf": 0.0,
                "total_espp": 0.0,
                "total_bonus": 0.0,
                "designations": [],
            },
        )
        eb["periods"].append(period)
        eb["gross_list"].append(gross)
        eb["net_list"].append(net)
        eb["ded_list"].append(ded)
        eb["total_tds"] += m_tds
        eb["total_epf"] += m_epf + m_vpf
        eb["total_espp"] += m_espp
        eb["total_bonus"] += m_bonus
        desig = r.get("designation")
        if desig and desig not in eb["designations"]:
            eb["designations"].append(desig)

    # Build FY list with YoY change
    fy_sorted = sorted(fy_buckets.values(), key=lambda x: _fy_sort_key(x["financial_year"]))
    fy_summary: List[Dict[str, Any]] = []
    prev_fy_entry: Optional[Dict[str, Any]] = None
    for b in fy_sorted:
        mcnt = len(b["months"])
        tg = round(b["total_gross"], 2)
        yoy = None
        partial_warn = mcnt < 12
        # Compute missing months in Indian FY (Apr..Dec of start_year, Jan..Mar of start_year+1)
        start_yr = _fy_sort_key(b["financial_year"])
        expected_fy_months = (
            [f"{start_yr:04d}-{m:02d}" for m in range(4, 13)]
            + [f"{start_yr + 1:04d}-{m:02d}" for m in range(1, 4)]
        ) if start_yr > 0 else []
        missing_months = [pm for pm in expected_fy_months if pm not in b["months"]]
        if prev_fy_entry and prev_fy_entry["total_gross"] > 0:
            yoy = round(((tg - prev_fy_entry["total_gross"]) / prev_fy_entry["total_gross"]) * 100.0, 2)
        entry = {
            "financial_year": b["financial_year"],
            "months_count": mcnt,
            "is_partial_year": partial_warn,
            "missing_months": missing_months,
            "total_gross": tg,
            "total_deductions": round(b["total_deductions"], 2),
            "total_net": round(b["total_net"], 2),
            "total_tds": round(b["total_tds"], 2),
            "total_epf": round(b["total_epf"], 2),
            "effective_tds_pct": round((b["total_tds"] / tg) * 100.0, 2) if tg > 0 else 0.0,
            "yoy_gross_change_pct": yoy,
        }
        fy_summary.append(entry)
        prev_fy_entry = entry
    fy_summary.reverse()

    cy_summary = [
        {
            "year": b["year"],
            "months_count": len(b["months"]),
            "is_partial_year": len(b["months"]) < 12,
            "missing_months": [
                f"{b['year']:04d}-{m:02d}"
                for m in range(1, 13)
                if f"{b['year']:04d}-{m:02d}" not in b["months"]
            ],
            "total_gross": round(b["total_gross"], 2),
            "total_deductions": round(b["total_deductions"], 2),
            "total_net": round(b["total_net"], 2),
            "total_tds": round(b["total_tds"], 2),
        }
        for b in sorted(cy_buckets.values(), key=lambda x: x["year"], reverse=True)
    ]

    employer_progression = []
    for eb in emp_buckets.values():
        g_list = eb["gross_list"]
        n_list = eb["net_list"]
        d_list = eb["ded_list"]
        periods = sorted(eb["periods"])
        tg = sum(g_list)
        tn = sum(n_list)
        td = sum(d_list)
        first_g = g_list[0]
        last_g = g_list[-1]
        tenure_growth_pct = (
            round(((last_g - first_g) / first_g) * 100.0, 1) if first_g > 0 else None
        )
        span_m = _months_between(periods[0], periods[-1]) if len(periods) >= 2 else 0
        emp_cagr_pct = (
            round((((last_g / first_g) ** (12.0 / span_m)) - 1.0) * 100.0, 1)
            if first_g > 0 and last_g > 0 and span_m >= 12
            else None
        )
        employer_progression.append(
            {
                "employer_id": eb["employer_id"],
                "employer_name": eb["employer_name"],
                "first_period": periods[0],
                "last_period": periods[-1],
                "months_count": len(set(periods)),
                "avg_monthly_gross": round(tg / len(g_list), 2),
                "avg_monthly_net": round(tn / len(n_list), 2),
                "min_monthly_gross": round(min(g_list), 2),
                "max_monthly_gross": round(max(g_list), 2),
                "first_monthly_gross": round(first_g, 2),
                "last_monthly_gross": round(last_g, 2),
                "tenure_growth_pct": tenure_growth_pct,
                "cagr_pct": emp_cagr_pct,
                "total_gross": round(tg, 2),
                "total_deductions": round(td, 2),
                "total_net": round(tn, 2),
                "total_tds": round(eb["total_tds"], 2),
                "total_epf": round(eb["total_epf"], 2),
                "total_espp": round(eb["total_espp"], 2),
                "total_bonus": round(eb["total_bonus"], 2),
                "take_home_pct": round((tn / tg) * 100.0, 1) if tg > 0 else 0.0,
                "effective_tax_pct": round((eb["total_tds"] / tg) * 100.0, 1) if tg > 0 else 0.0,
                "designations": eb["designations"],
            }
        )
    employer_progression.sort(key=lambda x: x["first_period"])

    # Overall CAGR from earliest to latest monthly gross when span >= 12 months
    overall_cagr_pct: Optional[float] = None
    if len(monthly_series) >= 2:
        first_g = monthly_series[0]["gross"]
        last_g = monthly_series[-1]["gross"]
        months_span = _months_between(monthly_series[0]["pay_period"], monthly_series[-1]["pay_period"])
        if first_g > 0 and last_g > 0 and months_span >= 12:
            years_span = months_span / 12.0
            overall_cagr_pct = round((((last_g / first_g) ** (1.0 / years_span)) - 1.0) * 100.0, 2)

    latest = monthly_series[-1]
    e_breakdown = sorted(
        [
            {
                **v,
                "total_amount": round(v["total_amount"], 2),
                "share_pct": round((v["total_amount"] / total_earnings) * 100.0, 2) if total_earnings > 0 else 0.0,
            }
            for v in earning_cats.values()
        ],
        key=lambda x: x["total_amount"],
        reverse=True,
    )
    d_breakdown = sorted(
        [
            {
                **v,
                "total_amount": round(v["total_amount"], 2),
                "share_pct": round((v["total_amount"] / total_deductions) * 100.0, 2) if total_deductions > 0 else 0.0,
            }
            for v in deduction_cats.values()
        ],
        key=lambda x: x["total_amount"],
        reverse=True,
    )

    return {
        "filters": {
            "employers": [{"id": eid, "name": ename} for eid, ename in all_employers],
            "financial_years": all_fys,
            "calendar_years": all_years,
        },
        "overview": {
            "records_count": len(filtered_records),
            "months_covered": len({m["pay_period"] for m in monthly_series}),
            "latest_period": latest["pay_period"],
            "latest_gross": latest["gross"],
            "latest_net": latest["net"],
            "total_earnings": round(total_earnings, 2),
            "total_deductions": round(total_deductions, 2),
            "total_net": round(total_net, 2),
            "total_employer_contributions": round(total_er_contrib, 2),
            "total_tds": round(total_tds, 2),
            "total_employee_epf": round(total_epf, 2),
            "total_vpf": round(total_vpf, 2),
            "total_professional_tax": round(total_pt, 2),
            "total_bonus": round(total_bonus, 2),
            "total_arrears": round(total_arrears, 2),
            "total_espp_deduction": round(total_espp, 2),
            "total_non_cash_perq": round(total_perq, 2),
            "take_home_pct": round((total_net / total_earnings) * 100.0, 2) if total_earnings > 0 else 0.0,
            "effective_tds_pct": round((total_tds / total_earnings) * 100.0, 2) if total_earnings > 0 else 0.0,
            "deduction_pct": round((total_deductions / total_earnings) * 100.0, 2) if total_earnings > 0 else 0.0,
            "annualized_estimate_gross": round(latest["gross"] * 12.0, 2),
            "annualized_estimate_net": round(latest["net"] * 12.0, 2),
        },
        "monthly_series": monthly_series,
        "fy_summary": fy_summary,
        "calendar_year_summary": cy_summary,
        "component_breakdown": {"earnings": e_breakdown, "deductions": d_breakdown},
        "employer_progression": employer_progression,
        "overall_cagr_pct": overall_cagr_pct,
    }


def get_salary_analytics(
    conn,
    user_id: int,
    employer_id: Optional[int] = None,
    fy: Optional[str] = None,
    year: Optional[int] = None,
    start_period: Optional[str] = None,
    end_period: Optional[str] = None,
) -> Dict[str, Any]:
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
    components = conn.execute(
        "SELECT * FROM salary_components WHERE user_id = ? ORDER BY id ASC",
        (user_id,),
    ).fetchall()
    return compute_salary_analytics(
        records,
        components,
        employer_id=employer_id,
        fy=fy,
        year=year,
        start_period=start_period,
        end_period=end_period,
    )
