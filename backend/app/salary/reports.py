from __future__ import annotations

import csv
from io import BytesIO, StringIO
from typing import Any, Dict, List, Optional

import openpyxl

from app.salary.analytics import indian_fy_label


def _filter_records(
    records: List[Dict[str, Any]],
    employer_id: Optional[int] = None,
    fy: Optional[str] = None,
) -> List[Dict[str, Any]]:
    out = []
    for r in records:
        if employer_id is not None and int(r.get("employer_id") or 0) != employer_id:
            continue
        if fy:
            r_fy = indian_fy_label(int(r.get("payslip_year") or 0), int(r.get("payslip_month") or 0))
            if r_fy != fy:
                continue
        out.append(r)
    return out


def export_salary_csv(
    records: List[Dict[str, Any]],
    employer_id: Optional[int] = None,
    fy: Optional[str] = None,
) -> str:
    filtered = _filter_records(records, employer_id=employer_id, fy=fy)
    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Pay Period",
        "Financial Year",
        "Employer",
        "Designation",
        "Payslip Type",
        "Gross Earnings",
        "Total Deductions",
        "Net Salary",
        "Employer Contributions",
        "Parse Status",
    ])
    for r in filtered:
        r_fy = indian_fy_label(int(r.get("payslip_year") or 0), int(r.get("payslip_month") or 0))
        writer.writerow([
            r.get("pay_period"),
            r_fy,
            r.get("employer_name"),
            r.get("designation") or "",
            r.get("payslip_type") or "REGULAR",
            float(r.get("total_earnings") or 0),
            float(r.get("total_deductions") or 0),
            float(r.get("net_salary") or 0),
            float(r.get("employer_contributions_total") or 0),
            r.get("parse_status") or "",
        ])
    return buf.getvalue()


def export_salary_excel(
    records: List[Dict[str, Any]],
    components: List[Dict[str, Any]],
    employer_id: Optional[int] = None,
    fy: Optional[str] = None,
) -> bytes:
    filtered = _filter_records(records, employer_id=employer_id, fy=fy)
    rec_map = {int(r["id"]): r for r in filtered}

    wb = openpyxl.Workbook()
    ws_sum = wb.active
    ws_sum.title = "Salary Summary"
    ws_sum.append([
        "Pay Period",
        "Financial Year",
        "Employer",
        "Designation",
        "Gross Earnings",
        "Total Deductions",
        "Net Salary",
        "Employer Contributions",
    ])
    for r in filtered:
        r_fy = indian_fy_label(int(r.get("payslip_year") or 0), int(r.get("payslip_month") or 0))
        ws_sum.append([
            r.get("pay_period"),
            r_fy,
            r.get("employer_name"),
            r.get("designation") or "",
            float(r.get("total_earnings") or 0),
            float(r.get("total_deductions") or 0),
            float(r.get("net_salary") or 0),
            float(r.get("employer_contributions_total") or 0),
        ])

    ws_comp = wb.create_sheet("Components")
    ws_comp.append([
        "Pay Period",
        "Employer",
        "Component Type",
        "Category",
        "Normalized Name",
        "Original Label",
        "Amount",
        "YTD Amount",
        "Non-Cash Perq",
    ])
    for c in components:
        rid = int(c.get("salary_record_id") or 0)
        if rid not in rec_map:
            continue
        r = rec_map[rid]
        ws_comp.append([
            r.get("pay_period"),
            r.get("employer_name"),
            c.get("component_type"),
            c.get("category"),
            c.get("normalized_name"),
            c.get("original_label"),
            float(c.get("amount") or 0),
            float(c.get("ytd_amount") or 0) if c.get("ytd_amount") is not None else None,
            bool(c.get("is_non_cash_perq", False)),
        ])

    out = BytesIO()
    wb.save(out)
    return out.getvalue()
