from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.salary.analytics import indian_fy_label


def _fy_sort_key(fy: str) -> int:
    try:
        return int(fy.split()[1].split("-")[0])
    except Exception:
        return 0


def _epf_passbook_by_fy(epf_rows: Optional[List[Dict[str, Any]]]) -> Dict[str, Dict[str, float]]:
    """Aggregate Employee and Employer EPF+EPS deposits per Indian FY from epf_passbook_entries for cross-verification."""
    out: Dict[str, Dict[str, float]] = defaultdict(lambda: {"ee": 0.0, "er": 0.0})
    if not epf_rows:
        return out
    seen: set = set()
    for row in epf_rows:
        if str(row.get("tx_type") or "CONTRIBUTION").upper() != "CONTRIBUTION":
            continue
        ee = float(row.get("ee_deposit") or 0)
        er = float(row.get("er_deposit") or 0) + float(row.get("eps_contribution") or 0)
        if ee <= 0 and er <= 0:
            continue
        dedup_key = (
            str(row.get("member_id") or ""),
            str(row.get("wage_month") or ""),
            str(row.get("transaction_date") or "")[:10],
            round(ee, 2),
            round(er, 2),
        )
        if dedup_key in seen:
            continue
        seen.add(dedup_key)
        fy_raw = str(row.get("financial_year") or "").strip()
        if fy_raw.startswith("FY "):
            fy_key = fy_raw
        elif "-" in fy_raw and len(fy_raw) >= 7:
            parts = fy_raw.split("-")
            fy_key = f"FY {parts[0][:4]}-{parts[1][-2:]}"
        else:
            dt_str = str(row.get("transaction_date") or "")[:10]
            try:
                dt = datetime.strptime(dt_str, "%Y-%m-%d")
                fy_key = indian_fy_label(dt.year, dt.month)
            except Exception:
                continue
        out[fy_key]["ee"] += ee
        out[fy_key]["er"] += er
    return out


def _payslip_ytd_er_pf_by_fy(
    records: List[Dict[str, Any]],
    components: List[Dict[str, Any]],
) -> Dict[str, float]:
    """Fallback: max Employer PF YTD per (employer, FY) when monthly amount is 0."""
    rec_fy_emp: Dict[int, tuple] = {}
    for r in records:
        yr = int(r.get("payslip_year") or 0)
        mo = int(r.get("payslip_month") or 0)
        if yr and mo:
            rec_fy_emp[int(r["id"])] = (indian_fy_label(yr, mo), int(r.get("employer_id") or 0))

    max_by_fy_emp: Dict[tuple, float] = defaultdict(float)
    for c in components:
        if str(c.get("component_type") or "").upper() != "EMPLOYER_CONTRIBUTION":
            continue
        rid = int(c.get("salary_record_id") or 0)
        if rid not in rec_fy_emp:
            continue
        ytd = float(c.get("ytd_amount") or 0)
        if ytd > 0:
            key = rec_fy_emp[rid]
            if ytd > max_by_fy_emp[key]:
                max_by_fy_emp[key] = ytd

    out: Dict[str, float] = defaultdict(float)
    for (fy_key, _emp_id), val in max_by_fy_emp.items():
        out[fy_key] += val
    return out


def compute_salary_tax_summary(
    records: List[Dict[str, Any]],
    components: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Phase 10: Financial-year and employer-wise salary TDS & perquisite summary."""
    comps_by_rec: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    for c in components:
        comps_by_rec[int(c.get("salary_record_id") or 0)].append(c)

    by_fy: Dict[str, Dict[str, Any]] = {}
    for r in records:
        rid = int(r["id"])
        yr = int(r.get("payslip_year") or 0)
        mo = int(r.get("payslip_month") or 0)
        fy = indian_fy_label(yr, mo) if yr and mo else "Unknown"
        gross = float(r.get("total_earnings") or 0)
        er_pf = float(r.get("employer_contributions_total") or 0)
        emp_name = str(r.get("employer_name") or "Unknown")

        b = by_fy.setdefault(
            fy,
            {
                "financial_year": fy,
                "months_count": 0,
                "gross_earnings": 0.0,
                "tds_deducted": 0.0,
                "professional_tax": 0.0,
                "non_cash_perquisites": 0.0,
                "rsu_perquisite_value": 0.0,
                "espp_perquisite_value": 0.0,
                "rsu_withholding_adjustment": 0.0,
                "arrears": 0.0,
                "employer_contributions": 0.0,
                "by_employer": defaultdict(lambda: {"gross": 0.0, "tds": 0.0}),
            },
        )
        b["months_count"] += 1
        b["gross_earnings"] += gross
        b["employer_contributions"] += er_pf
        b["by_employer"][emp_name]["gross"] += gross

        for c in comps_by_rec.get(rid, []):
            ctype = str(c.get("component_type") or "").upper()
            cat = str(c.get("category") or "")
            amt = float(c.get("amount") or 0)
            if ctype == "DEDUCTION":
                if cat == "income_tax":
                    b["tds_deducted"] += amt
                    b["by_employer"][emp_name]["tds"] += amt
                elif cat == "professional_tax":
                    b["professional_tax"] += amt
            elif ctype == "EARNING":
                if c.get("is_non_cash_perq"):
                    b["non_cash_perquisites"] += amt
                if cat == "arrears":
                    b["arrears"] += amt
            elif ctype == "STATUTORY_SUMMARY":
                if cat == "rsu_perquisite_value":
                    b["rsu_perquisite_value"] += amt
                    b["non_cash_perquisites"] += amt
                elif cat == "espp_perquisite_value":
                    b["espp_perquisite_value"] += amt
                    b["non_cash_perquisites"] += amt
                elif cat == "rsu_withholding_adjustment":
                    b["rsu_withholding_adjustment"] += amt

    ytd_pf_by_fy = _payslip_ytd_er_pf_by_fy(records, components)

    items = []
    for fy_key in sorted(by_fy.keys(), key=_fy_sort_key, reverse=True):
        b = by_fy[fy_key]
        g = round(b["gross_earnings"], 2)
        tds = round(b["tds_deducted"], 2)
        rsu_adj = round(b["rsu_withholding_adjustment"], 2)
        total_taxable_base = g + b["rsu_perquisite_value"] + b["espp_perquisite_value"]
        er_pf = b["employer_contributions"]
        if er_pf <= 0:
            er_pf = ytd_pf_by_fy.get(fy_key, 0.0)
        items.append(
            {
                "financial_year": fy_key,
                "months_count": b["months_count"],
                "gross_earnings": g,
                "tds_deducted": tds,
                "rsu_withholding_adjustment": rsu_adj,
                "cash_tds_paid": round(tds - rsu_adj, 2),
                "effective_tds_pct": round((tds / total_taxable_base) * 100.0, 2) if total_taxable_base > 0 else 0.0,
                "professional_tax": round(b["professional_tax"], 2),
                "non_cash_perquisites": round(b["non_cash_perquisites"], 2),
                "rsu_perquisite_value": round(b["rsu_perquisite_value"], 2),
                "espp_perquisite_value": round(b["espp_perquisite_value"], 2),
                "arrears": round(b["arrears"], 2),
                "employer_contributions": round(er_pf, 2),
                "employers": [
                    {"employer_name": k, "gross": round(v["gross"], 2), "tds": round(v["tds"], 2)}
                    for k, v in sorted(b["by_employer"].items())
                ],
            }
        )

    return {
        "disclaimer": "Payslip TDS reflects employer withholdings only and is not final income tax liability (use Form 16 / AIS / 26AS for final filing).",
        "by_financial_year": items,
    }


def compute_total_compensation(
    records: List[Dict[str, Any]],
    components: List[Dict[str, Any]],
    us_lots: List[Dict[str, Any]],
    default_usd_inr: float = 85.0,
) -> Dict[str, Any]:
    """Phase 11: Cash salary + Employer PF + RSU/ESPP without double-counting."""
    comps_by_rec: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    for c in components:
        comps_by_rec[int(c.get("salary_record_id") or 0)].append(c)

    bonus_cats = {"performance_bonus", "annual_bonus", "joining_bonus", "retention_bonus", "referral_bonus"}
    fy_comp: Dict[str, Dict[str, float]] = {}

    for r in records:
        rid = int(r["id"])
        yr = int(r.get("payslip_year") or 0)
        mo = int(r.get("payslip_month") or 0)
        fy = indian_fy_label(yr, mo) if yr and mo else "Unknown"
        b = fy_comp.setdefault(
            fy,
            {
                "fixed_and_other_cash": 0.0,
                "cash_bonus": 0.0,
                "employer_contributions": 0.0,
                "non_cash_perquisites": 0.0,
                "payslip_rsu_perq_inr": 0.0,
                "payslip_espp_perq_inr": 0.0,
                "espp_payroll_deductions": 0.0,
                "rsu_vested_cost_basis_inr": 0.0,
                "espp_acquired_cost_basis_inr": 0.0,
            },
        )
        b["employer_contributions"] += float(r.get("employer_contributions_total") or 0)

        for c in comps_by_rec.get(rid, []):
            ctype = str(c.get("component_type") or "").upper()
            cat = str(c.get("category") or "")
            amt = float(c.get("amount") or 0)
            if ctype == "EARNING":
                if c.get("is_non_cash_perq"):
                    b["non_cash_perquisites"] += amt
                elif cat in bonus_cats:
                    b["cash_bonus"] += amt
                else:
                    b["fixed_and_other_cash"] += amt
            elif ctype == "DEDUCTION" and cat == "espp_deduction":
                # Tracked as investment contribution, NOT subtracted or double-counted as expense
                b["espp_payroll_deductions"] += amt
            elif ctype == "STATUTORY_SUMMARY":
                if cat == "rsu_perquisite_value":
                    b["payslip_rsu_perq_inr"] += amt
                elif cat == "espp_perquisite_value":
                    b["payslip_espp_perq_inr"] += amt

    # Integrate US Stock RSU/ESPP cost basis at acquisition/vesting (excluding capital appreciation)
    for lot in us_lots:
        acq = str(lot.get("acquired_date") or "")[:10]
        try:
            dt = datetime.strptime(acq, "%Y-%m-%d")
            fy = indian_fy_label(dt.year, dt.month)
        except Exception:
            continue
        b = fy_comp.setdefault(
            fy,
            {
                "fixed_and_other_cash": 0.0,
                "cash_bonus": 0.0,
                "employer_contributions": 0.0,
                "non_cash_perquisites": 0.0,
                "payslip_rsu_perq_inr": 0.0,
                "payslip_espp_perq_inr": 0.0,
                "espp_payroll_deductions": 0.0,
                "rsu_vested_cost_basis_inr": 0.0,
                "espp_acquired_cost_basis_inr": 0.0,
            },
        )
        cost_usd = float(lot.get("cost_basis") or 0)
        cost_inr = cost_usd * default_usd_inr
        src = str(lot.get("share_source") or lot.get("source_system") or "").upper()
        if "ESPP" in src:
            b["espp_acquired_cost_basis_inr"] += cost_inr
        else:
            b["rsu_vested_cost_basis_inr"] += cost_inr

    ytd_pf_by_fy = _payslip_ytd_er_pf_by_fy(records, components)

    rows = []
    for fy_key in sorted(fy_comp.keys(), key=_fy_sort_key, reverse=True):
        b = fy_comp[fy_key]
        er_pf = b["employer_contributions"]
        if er_pf <= 0:
            er_pf = ytd_pf_by_fy.get(fy_key, 0.0)
        # Prefer exact INR payslip RSU perquisite value when reported, else fall back to US lot cost basis
        rsu_val_inr = b["payslip_rsu_perq_inr"] if b["payslip_rsu_perq_inr"] > 0 else b["rsu_vested_cost_basis_inr"]
        espp_disc_inr = b["payslip_espp_perq_inr"]
        total_comp = (
            b["fixed_and_other_cash"]
            + b["cash_bonus"]
            + er_pf
            + b["non_cash_perquisites"]
            + rsu_val_inr
            + espp_disc_inr
        )
        rows.append(
            {
                "financial_year": fy_key,
                "fixed_and_other_cash": round(b["fixed_and_other_cash"], 2),
                "cash_bonus": round(b["cash_bonus"], 2),
                "employer_contributions": round(er_pf, 2),
                "non_cash_perquisites": round(b["non_cash_perquisites"], 2),
                "espp_payroll_deductions": round(b["espp_payroll_deductions"], 2),
                "espp_perquisite_value": round(espp_disc_inr, 2),
                "rsu_vested_cost_basis_inr": round(rsu_val_inr, 2),
                "espp_acquired_cost_basis_inr": round(b["espp_acquired_cost_basis_inr"], 2),
                "total_compensation_inr": round(total_comp, 2),
            }
        )

    return {
        "rules_note": "ESPP payroll deductions are treated as investment contributions (not double-counted). RSU value reflects vesting cost basis, excluding post-vesting capital appreciation.",
        "by_financial_year": rows,
    }


def detect_salary_anomalies(
    records: List[Dict[str, Any]],
    components: List[Dict[str, Any]],
    recon_items: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """Phase 12: Identify unusual salary patterns as review signals."""
    anomalies: List[Dict[str, Any]] = []
    if not records:
        return anomalies

    comps_by_rec: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    for c in components:
        comps_by_rec[int(c.get("salary_record_id") or 0)].append(c)

    # 1. Duplicate (employer_id, pay_period, payslip_type)
    seen_keys: Dict[tuple, int] = {}
    for r in records:
        key = (int(r.get("employer_id") or 0), str(r.get("pay_period") or ""), str(r.get("payslip_type") or "REGULAR"))
        if key in seen_keys:
            anomalies.append(
                {
                    "rule_id": "ANOM_DUPLICATE_PERIOD",
                    "severity": "MEDIUM",
                    "pay_period": key[1],
                    "employer_name": r.get("employer_name"),
                    "title": f"Multiple {key[2]} payslips for {key[1]}",
                    "description": "Verify whether this is a legitimate supplementary/correction payslip or a duplicate.",
                }
            )
        seen_keys[key] = int(r["id"])

    # 2. Missing monthly gaps per employer
    by_emp: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    for r in records:
        by_emp[int(r.get("employer_id") or 0)].append(r)

    for emp_id, emp_recs in by_emp.items():
        emp_recs.sort(key=lambda x: (int(x.get("payslip_year") or 0), int(x.get("payslip_month") or 0)))
        ym_set = {(int(x["payslip_year"]), int(x["payslip_month"])) for x in emp_recs if x.get("payslip_year") and x.get("payslip_month")}
        if len(ym_set) >= 2:
            y0, m0 = min(ym_set)
            y1, m1 = max(ym_set)
            cur_y, cur_m = y0, m0
            while (cur_y, cur_m) < (y1, m1):
                if (cur_y, cur_m) not in ym_set:
                    anomalies.append(
                        {
                            "rule_id": "ANOM_MISSING_MONTH",
                            "severity": "LOW",
                            "pay_period": f"{cur_y:04d}-{cur_m:02d}",
                            "employer_name": emp_recs[0].get("employer_name"),
                            "title": f"Missing monthly payslip ({cur_y:04d}-{cur_m:02d})",
                            "description": "Gap detected between earliest and latest uploaded payslips for this employer.",
                        }
                    )
                cur_m += 1
                if cur_m > 12:
                    cur_m = 1
                    cur_y += 1

        # 3. Unexpected MoM gross drop/spike (> 25%) & unusual TDS (> 40%)
        prev_gross: Optional[float] = None
        for r in emp_recs:
            gross = float(r.get("total_earnings") or 0)
            net = float(r.get("net_salary") or 0)
            period = str(r.get("pay_period") or "")
            if net < 0:
                anomalies.append(
                    {
                        "rule_id": "ANOM_NEGATIVE_NET",
                        "severity": "HIGH",
                        "pay_period": period,
                        "employer_name": r.get("employer_name"),
                        "title": f"Negative net salary in {period}",
                        "description": f"Net salary is {net}.",
                    }
                )
            tds_amt = sum(
                float(c.get("amount") or 0)
                for c in comps_by_rec.get(int(r["id"]), [])
                if str(c.get("component_type") or "").upper() == "DEDUCTION" and c.get("category") == "income_tax"
            )
            if gross > 0 and (tds_amt / gross) > 0.40:
                anomalies.append(
                    {
                        "rule_id": "ANOM_HIGH_TDS",
                        "severity": "MEDIUM",
                        "pay_period": period,
                        "employer_name": r.get("employer_name"),
                        "title": f"Unusually high TDS ({round((tds_amt / gross) * 100, 1)}%) in {period}",
                        "description": "TDS exceeds 40% of gross earnings for this payslip.",
                    }
                )
            if prev_gross and prev_gross > 0:
                chg = (gross - prev_gross) / prev_gross
                if chg <= -0.25:
                    anomalies.append(
                        {
                            "rule_id": "ANOM_SALARY_DROP",
                            "severity": "MEDIUM",
                            "pay_period": period,
                            "employer_name": r.get("employer_name"),
                            "title": f"Gross salary dropped {abs(round(chg * 100, 1))}% in {period}",
                            "description": "Check for LOP days or prior-month one-time bonus.",
                        }
                    )
            prev_gross = gross

    # 4. Missing bank credits from Phase 9
    if recon_items:
        for item in recon_items:
            if item.get("status") == "MISSING_BANK_CREDIT":
                anomalies.append(
                    {
                        "rule_id": "ANOM_MISSING_BANK_CREDIT",
                        "severity": "LOW",
                        "pay_period": item.get("pay_period"),
                        "employer_name": item.get("employer_name"),
                        "title": f"No matching bank credit for {item.get('pay_period')}",
                        "description": "Net salary was not matched to any bank statement credit in the expected window.",
                    }
                )

    return anomalies


def cross_verify_salary_with_epf(
    records: List[Dict[str, Any]],
    components: List[Dict[str, Any]],
    epf_rows: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Cross-verify payslip-derived EE & ER EPF against EPF passbook entries without mutating salary data."""
    comps_by_rec: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    for c in components:
        comps_by_rec[int(c.get("salary_record_id") or 0)].append(c)

    ytd_er_by_fy = _payslip_ytd_er_pf_by_fy(records, components)
    sal_by_fy: Dict[str, Dict[str, float]] = defaultdict(lambda: {"ee": 0.0, "er": 0.0})
    for r in records:
        yr = int(r.get("payslip_year") or 0)
        mo = int(r.get("payslip_month") or 0)
        if not yr or not mo:
            continue
        fy = indian_fy_label(yr, mo)
        sal_by_fy[fy]["er"] += float(r.get("employer_contributions_total") or 0)
        for c in comps_by_rec.get(int(r["id"]), []):
            if str(c.get("component_type") or "").upper() == "DEDUCTION" and c.get("category") in ("employee_epf", "vpf"):
                sal_by_fy[fy]["ee"] += float(c.get("amount") or 0)

    for fy, vals in sal_by_fy.items():
        if vals["er"] <= 0:
            vals["er"] = ytd_er_by_fy.get(fy, 0.0)

    pb_by_fy = _epf_passbook_by_fy(epf_rows)
    all_fys = sorted(set(sal_by_fy.keys()) | set(pb_by_fy.keys()), key=_fy_sort_key, reverse=True)
    out: List[Dict[str, Any]] = []
    for fy in all_fys:
        s_ee = round(sal_by_fy.get(fy, {}).get("ee", 0.0), 2)
        s_er = round(sal_by_fy.get(fy, {}).get("er", 0.0), 2)
        p_ee = round(pb_by_fy.get(fy, {}).get("ee", 0.0), 2)
        p_er = round(pb_by_fy.get(fy, {}).get("er", 0.0), 2)
        if s_ee == 0 and s_er == 0:
            status = "EPF_PASSBOOK_ONLY"
        elif p_ee == 0 and p_er == 0:
            status = "NO_PASSBOOK_DATA"
        elif abs(s_ee - p_ee) <= 50.0 and (s_er == 0 or abs(s_er - p_er) <= 50.0):
            status = "MATCHED" if s_er > 0 else "EE_MATCHED_ER_NOT_ON_PAYSLIP"
        else:
            status = "VARIANCE"
        out.append(
            {
                "financial_year": fy,
                "payslip_ee_epf": s_ee,
                "passbook_ee_epf": p_ee,
                "ee_diff": round(s_ee - p_ee, 2),
                "payslip_er_epf": s_er,
                "passbook_er_epf": p_er,
                "er_diff": round(s_er - p_er, 2),
                "status": status,
            }
        )
    return out


def get_salary_insights(
    conn,
    user_id: int,
    employer_id: Optional[int] = None,
    fy: Optional[str] = None,
    year: Optional[int] = None,
    start_period: Optional[str] = None,
    end_period: Optional[str] = None,
) -> Dict[str, Any]:
    from app.salary.reconciliation import get_salary_bank_reconciliation

    all_records = conn.execute(
        """
        SELECT r.*, e.employer_name
        FROM salary_records r
        JOIN salary_employers e ON e.id = r.employer_id
        WHERE r.user_id = ?
        ORDER BY r.payslip_year ASC, r.payslip_month ASC, r.id ASC
        """,
        (user_id,),
    ).fetchall()
    records = []
    for r in all_records:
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
        records.append(r)

    components = conn.execute(
        "SELECT * FROM salary_components WHERE user_id = ? ORDER BY id ASC",
        (user_id,),
    ).fetchall()
    us_lots = conn.execute(
        "SELECT acquired_date, cost_basis, share_source, source_system FROM us_stock_lots WHERE user_id = ?",
        (user_id,),
    ).fetchall()
    epf_rows = conn.execute(
        "SELECT member_id, wage_month, financial_year, transaction_date, tx_type, ee_deposit, er_deposit, eps_contribution FROM epf_passbook_entries WHERE user_id = ?",
        (user_id,),
    ).fetchall()
    recon = get_salary_bank_reconciliation(
        conn,
        user_id=user_id,
        employer_id=employer_id,
        fy=fy,
        year=year,
        start_period=start_period,
        end_period=end_period,
    )

    raw_anomalies = detect_salary_anomalies(records, components, recon_items=recon.get("items"))
    # Merge user-persisted status & notes from data_quality_issues (category='SALARY')
    dq_rows = conn.execute(
        "SELECT issue_key, status, resolution_notes FROM data_quality_issues WHERE user_id = ? AND category = 'SALARY'",
        (user_id,),
    ).fetchall()
    dq_map = {r["issue_key"]: r for r in dq_rows}
    for a in raw_anomalies:
        ikey = f"SAL:{a['rule_id']}:{a.get('employer_name') or ''}:{a.get('pay_period') or ''}"
        a["issue_key"] = ikey
        saved = dq_map.get(ikey)
        a["status"] = saved["status"] if saved else "OPEN"
        a["resolution_notes"] = saved["resolution_notes"] if saved else None

    return {
        "tax": compute_salary_tax_summary(records, components),
        "total_compensation": compute_total_compensation(records, components, us_lots),
        "epf_cross_verification": cross_verify_salary_with_epf(records, components, epf_rows),
        "anomalies": raw_anomalies,
    }


def update_salary_anomaly_status(
    conn,
    user_id: int,
    issue_key: str,
    rule_id: str,
    severity: str,
    title: str,
    description: str,
    status: str,
    resolution_notes: Optional[str] = None,
) -> Dict[str, Any]:
    """Persist user Acknowledge / Resolve status for a salary anomaly in data_quality_issues."""
    valid_status = status.upper()
    if valid_status not in ("OPEN", "ACKNOWLEDGED", "RESOLVED"):
        valid_status = "ACKNOWLEDGED"
    existing = conn.execute(
        "SELECT id FROM data_quality_issues WHERE user_id = ? AND issue_key = ?",
        (user_id, issue_key),
    ).fetchone()
    if existing:
        conn.execute(
            """
            UPDATE data_quality_issues
            SET status = ?, resolution_notes = ?, updated_at = NOW()
            WHERE id = ?
            """,
            (valid_status, resolution_notes, existing["id"]),
        )
    else:
        conn.execute(
            """
            INSERT INTO data_quality_issues (
                user_id, issue_key, rule_id, severity, category, title, description, status, resolution_notes
            )
            VALUES (?, ?, ?, ?, 'SALARY', ?, ?, ?, ?)
            """,
            (user_id, issue_key, rule_id, severity, title, description, valid_status, resolution_notes),
        )
    return {"issue_key": issue_key, "status": valid_status, "resolution_notes": resolution_notes}
