from __future__ import annotations

from datetime import datetime
from decimal import Decimal
import re
from typing import Dict, List, Optional, Tuple

from app.parsers.salary.base import (
    BaseSalaryParser,
    ParsedSalarySlip,
    SalaryComponent,
    SalaryDocumentContext,
    SalaryMetadata,
    mask_identifier,
    mask_pan,
    to_decimal,
)
from app.parsers.salary.component_mapper import SalaryComponentMapper


def _parse_month_year(text: str) -> Tuple[Optional[int], Optional[int], Optional[str]]:
    m = re.search(
        r"payslip\s+for\s+the\s+month\s+of\s+([A-Za-z]+)\s+(\d{4})",
        text,
        flags=re.IGNORECASE,
    )
    if not m:
        return None, None, None
    mon_str, yr_str = m.group(1), m.group(2)
    for fmt in ("%b %Y", "%B %Y"):
        try:
            dt = datetime.strptime(f"{mon_str} {yr_str}", fmt)
            return dt.month, dt.year, f"{dt.year:04d}-{dt.month:02d}"
        except ValueError:
            continue
    return None, None, None


class FlipkartV1SalaryParser(BaseSalaryParser):
    """Parser for Flipkart Internet Private Limited payslips (2017-2020+ corporate template)."""

    parser_name = "flipkart_v1"
    parser_version = "1.0.0"
    format_id = "flipkart_v1"
    employer_name = "Flipkart Internet Private Limited"
    min_score = 0.70

    def __init__(self, mapper: Optional[SalaryComponentMapper] = None) -> None:
        self._mapper = mapper or SalaryComponentMapper()

    def detect_score(self, ctx: SalaryDocumentContext) -> float:
        text = ctx.full_text_lower
        score = 0.0
        if "flipkart internet private limited" in text:
            score += 0.45
        if "reference amount" in text and "arrear amount" in text:
            score += 0.25
        if "gross earnings" in text and "gross deductions" in text:
            score += 0.15
        if "provident fund(pf) details" in text or "other statutory deductions" in text:
            score += 0.15
        return min(1.0, score)

    def parse(self, ctx: SalaryDocumentContext) -> ParsedSalarySlip:
        page = ctx.pages[0]
        tables = page.tables
        warnings: List[str] = []

        month, year, pay_period = _parse_month_year(ctx.full_text)
        meta = SalaryMetadata(
            employer_name="Flipkart",
            employer_legal_entity=self.employer_name,
            pay_period=pay_period,
            payslip_month=month,
            payslip_year=year,
        )

        # Table 1: Employee metadata (key-value pairs across 4 columns)
        if tables:
            kv: Dict[str, str] = {}
            for row in tables[0]:
                for i in range(0, len(row) - 1, 2):
                    k = row[i].strip()
                    v = row[i + 1].strip() if i + 1 < len(row) else ""
                    if k:
                        kv[k.lower()] = v

            meta.employee_id_masked = mask_identifier(kv.get("employee code"))
            meta.employee_name = kv.get("employee name") or None
            meta.designation = kv.get("designation") or None
            meta.date_of_joining = kv.get("entity doj") or kv.get("original hire date") or None
            meta.bank_name = kv.get("bank name") or None
            meta.bank_account_masked = mask_identifier(kv.get("bank a/c no"))
            meta.pan_masked = mask_pan(kv.get("pan no"))
            meta.uan_masked = mask_identifier(kv.get("universal account number"))
            meta.pf_number_masked = mask_identifier(kv.get("pf no."))
            meta.arrear_paid_days = to_decimal(kv.get("arrear paid days"))

            days_raw = kv.get("no of days / lop/lopr", "")
            parts = [p.strip() for p in days_raw.split("/")]
            if len(parts) >= 1:
                meta.paid_days = to_decimal(parts[0])
            if len(parts) >= 2:
                meta.lop_days = to_decimal(parts[1])

        earnings: List[SalaryComponent] = []
        deductions: List[SalaryComponent] = []
        employer_contribs: List[SalaryComponent] = []
        statutory_summaries: List[SalaryComponent] = []

        total_earnings: Optional[Decimal] = None
        total_deductions: Optional[Decimal] = None
        ytd_earnings: Optional[Decimal] = None
        ytd_deductions: Optional[Decimal] = None
        net_salary: Optional[Decimal] = None
        net_pay_words: Optional[str] = None

        main_table = tables[1] if len(tables) > 1 else []
        section = "MAIN"

        for row in main_table:
            c0 = row[0].strip() if len(row) > 0 else ""
            c0_low = c0.lower()

            if c0_low == "earnings":
                section = "MAIN"
                continue
            if c0_low == "other statutory deductions":
                section = "STATUTORY"
                continue
            if c0_low == "provident fund(pf) details":
                section = "PF_DETAILS"
                continue

            if section == "MAIN":
                if c0_low == "gross earnings":
                    total_earnings = to_decimal(row[2] if len(row) > 2 else None)
                    ytd_earnings = to_decimal(row[4] if len(row) > 4 else None)
                    if len(row) > 5 and row[5].strip().lower() == "gross deductions":
                        total_deductions = to_decimal(row[6] if len(row) > 6 else None)
                        ytd_deductions = to_decimal(row[7] if len(row) > 7 else None)
                    continue
                if c0_low == "net pay":
                    net_salary = to_decimal(row[1] if len(row) > 1 else None)
                    continue
                if c0_low == "net pay in words":
                    net_pay_words = row[1].strip() if len(row) > 1 and row[1].strip() else None
                    continue

                # Left side: Earnings
                if c0:
                    amt = to_decimal(row[2] if len(row) > 2 else None, Decimal("0.00"))
                    ref_amt = to_decimal(row[1] if len(row) > 1 else None)
                    arr_amt = to_decimal(row[3] if len(row) > 3 else None)
                    ytd_amt = to_decimal(row[4] if len(row) > 4 else None)
                    norm, cat, non_cash, unknown = self._mapper.map_component(c0, "EARNING")
                    earnings.append(
                        SalaryComponent(
                            original_label=c0,
                            normalized_name=norm,
                            category=cat,
                            component_type="EARNING",
                            amount=amt or Decimal("0.00"),
                            arrear_amount=arr_amt,
                            reference_amount=ref_amt,
                            ytd_amount=ytd_amt,
                            source_page=page.page_number,
                            extraction_method="pdfplumber_table",
                            is_non_cash_perq=non_cash,
                            is_unknown=unknown,
                        )
                    )

                # Right side: Deductions
                d_label = row[5].strip() if len(row) > 5 else ""
                if d_label:
                    d_amt = to_decimal(row[6] if len(row) > 6 else None, Decimal("0.00"))
                    d_ytd = to_decimal(row[7] if len(row) > 7 else None)
                    norm, cat, non_cash, unknown = self._mapper.map_component(d_label, "DEDUCTION")
                    deductions.append(
                        SalaryComponent(
                            original_label=d_label,
                            normalized_name=norm,
                            category=cat,
                            component_type="DEDUCTION",
                            amount=d_amt or Decimal("0.00"),
                            ytd_amount=d_ytd,
                            source_page=page.page_number,
                            extraction_method="pdfplumber_table",
                            is_non_cash_perq=non_cash,
                            is_unknown=unknown,
                        )
                    )

            elif section == "STATUTORY" and c0:
                ytd_val = to_decimal(row[2] if len(row) > 2 else None)
                proj_val = to_decimal(row[1] if len(row) > 1 else None, Decimal("0.00"))
                statutory_summaries.append(
                    SalaryComponent(
                        original_label=c0,
                        normalized_name=c0,
                        category="statutory_projection",
                        component_type="STATUTORY_SUMMARY",
                        amount=proj_val or Decimal("0.00"),
                        ytd_amount=ytd_val,
                        source_page=page.page_number,
                        extraction_method="pdfplumber_table",
                    )
                )

            elif section == "PF_DETAILS" and c0:
                amt = to_decimal(row[1] if len(row) > 1 else None, Decimal("0.00"))
                ytd_val = to_decimal(row[2] if len(row) > 2 else None)
                if "employer" in c0_low:
                    norm, cat, non_cash, unknown = self._mapper.map_component(c0, "EMPLOYER_CONTRIBUTION")
                    employer_contribs.append(
                        SalaryComponent(
                            original_label=c0,
                            normalized_name=norm,
                            category=cat,
                            component_type="EMPLOYER_CONTRIBUTION",
                            amount=amt or Decimal("0.00"),
                            ytd_amount=ytd_val,
                            source_page=page.page_number,
                            extraction_method="pdfplumber_table",
                            is_non_cash_perq=non_cash,
                            is_unknown=unknown,
                        )
                    )
                else:
                    statutory_summaries.append(
                        SalaryComponent(
                            original_label=c0,
                            normalized_name=c0,
                            category="pf_detail",
                            component_type="STATUTORY_SUMMARY",
                            amount=amt or Decimal("0.00"),
                            ytd_amount=ytd_val,
                            source_page=page.page_number,
                            extraction_method="pdfplumber_table",
                        )
                    )

        if total_earnings is None or net_salary is None:
            warnings.append("Missing summary total_earnings or net_salary")

        return ParsedSalarySlip(
            metadata=meta,
            earnings=earnings,
            deductions=deductions,
            employer_contributions=employer_contribs,
            statutory_summaries=statutory_summaries,
            total_earnings=total_earnings,
            total_deductions=total_deductions,
            net_salary=net_salary,
            net_pay_in_words=net_pay_words,
            ytd_earnings=ytd_earnings,
            ytd_deductions=ytd_deductions,
            status="PARSED" if not warnings else "NEEDS_REVIEW",
            warnings=warnings,
        )
