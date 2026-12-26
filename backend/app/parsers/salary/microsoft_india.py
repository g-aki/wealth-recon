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


def _parse_msft_period(text: str) -> Tuple[Optional[int], Optional[int], Optional[str]]:
    m = re.search(
        r"payslip\s+for\s+the\s+month\s+of\s+([A-Za-z]+)\s+(\d{4})",
        text,
        flags=re.IGNORECASE,
    )
    if not m:
        return None, None, None
    mon_str, yr_str = m.group(1), m.group(2)
    for fmt in ("%B %Y", "%b %Y"):
        try:
            dt = datetime.strptime(f"{mon_str} {yr_str}", fmt)
            return dt.month, dt.year, f"{dt.year:04d}-{dt.month:02d}"
        except ValueError:
            continue
    return None, None, None


def _extract_meta_from_text(text: str, meta: SalaryMetadata) -> None:
    patterns = {
        "emp_code": r"Employee Code\s*:\s*([^\s\n]+)",
        "name": r"(?:^|\s)Name\s*:\s*([A-Za-z .]+?)\s+Bank A/c",
        "designation": r"Designation\s*:\s*(.+?)\s+PAN",
        "department": r"Department\s*:\s*([^\s\n]+)",
        "location": r"Location\s*:\s*([^\s\n]+)",
        "doj": r"Date of Joining\s*:\s*(\d{2}/\d{2}/\d{4})",
        "bank_name": r"Bank Name\s*:\s*(.+?)(?:\n|$)",
        "bank_ac": r"Bank A/c No\.?\s*:\s*([^\s\n]+)",
        "pan": r"PAN\^?\s*:\s*([A-Z0-9]{10})",
        "uan": r"UAN\s*:?\s*(\d{10,14})",
        "pf_no": r"(?:PF Number|PFNo)\s*:\s*([A-Z0-9/]+)",
        "worked_days": r"Worked Days\s*:\s*([\d.]+)",
        "lop": r"LOP\*?\*?\s*:\s*([\d.]+)",
    }
    for key, pat in patterns.items():
        m = re.search(pat, text, flags=re.IGNORECASE | re.MULTILINE)
        if not m:
            continue
        val = m.group(1).strip()
        if key == "emp_code":
            meta.employee_id_masked = mask_identifier(val)
        elif key == "name":
            meta.employee_name = val
        elif key == "designation":
            meta.designation = val
        elif key == "department":
            meta.department = val
        elif key == "location":
            meta.location = val
        elif key == "doj":
            meta.date_of_joining = val
        elif key == "bank_name":
            meta.bank_name = val
        elif key == "bank_ac":
            meta.bank_account_masked = mask_identifier(val)
        elif key == "pan":
            meta.pan_masked = mask_pan(val)
        elif key == "uan":
            meta.uan_masked = mask_identifier(val)
        elif key == "pf_no":
            meta.pf_number_masked = mask_identifier(val)
        elif key == "worked_days":
            meta.working_days = to_decimal(val)
            meta.paid_days = meta.working_days
        elif key == "lop":
            meta.lop_days = to_decimal(val)


class Microsoft2020SalaryParser(BaseSalaryParser):
    """Parser for Microsoft India (R&D) 2020 packed-table payslip format."""

    parser_name = "microsoft_india_2020"
    parser_version = "1.0.0"
    format_id = "microsoft_2020"
    employer_name = "MICROSOFT INDIA (R&D) PRIVATE LIMITED"
    min_score = 0.75

    def __init__(self, mapper: Optional[SalaryComponentMapper] = None) -> None:
        self._mapper = mapper or SalaryComponentMapper()

    def detect_score(self, ctx: SalaryDocumentContext) -> float:
        text = ctx.full_text_lower
        if "microsoft india (r&d) private limited" not in text:
            return 0.0
        score = 0.45
        if "pf details" in text or "pfno:" in text:
            score += 0.30
        if len(ctx.pages[0].tables) == 1:
            score += 0.25
        return min(1.0, score)

    def parse(self, ctx: SalaryDocumentContext) -> ParsedSalarySlip:
        page = ctx.pages[0]
        month, year, pay_period = _parse_msft_period(ctx.full_text)
        meta = SalaryMetadata(
            employer_name="Microsoft India",
            employer_legal_entity=self.employer_name,
            pay_period=pay_period,
            payslip_month=month,
            payslip_year=year,
        )
        _extract_meta_from_text(ctx.full_text, meta)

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
        warnings: List[str] = []

        tbl = page.tables[0] if page.tables else []
        # Packed row 2 holds newline-aligned Earnings & Deductions columns
        if len(tbl) >= 4:
            data_row = tbl[2]
            e_labels = [x.strip() for x in (data_row[0] or "").splitlines() if x.strip()]
            e_cur = [x.strip() for x in (data_row[1] or "").splitlines() if x.strip()]
            e_ytd = [x.strip() for x in (data_row[3] or "").splitlines() if x.strip()]

            for idx, lbl in enumerate(e_labels):
                amt = to_decimal(e_cur[idx] if idx < len(e_cur) else None, Decimal("0.00"))
                ytd = to_decimal(e_ytd[idx] if idx < len(e_ytd) else None)
                norm, cat, non_cash, unknown = self._mapper.map_component(lbl, "EARNING")
                earnings.append(
                    SalaryComponent(
                        original_label=lbl,
                        normalized_name=norm,
                        category=cat,
                        component_type="EARNING",
                        amount=amt or Decimal("0.00"),
                        ytd_amount=ytd,
                        source_page=page.page_number,
                        extraction_method="pdfplumber_packed_cell",
                        is_non_cash_perq=non_cash,
                        is_unknown=unknown,
                    )
                )

            d_labels = [x.strip() for x in (data_row[4] or "").splitlines() if x.strip()]
            d_cur = [x.strip() for x in (data_row[6] or "").splitlines() if x.strip()]
            d_ytd = [x.strip() for x in (data_row[7] or "").splitlines() if x.strip()]
            for idx, lbl in enumerate(d_labels):
                amt = to_decimal(d_cur[idx] if idx < len(d_cur) else None, Decimal("0.00"))
                ytd = to_decimal(d_ytd[idx] if idx < len(d_ytd) else None)
                norm, cat, non_cash, unknown = self._mapper.map_component(lbl, "DEDUCTION")
                deductions.append(
                    SalaryComponent(
                        original_label=lbl,
                        normalized_name=norm,
                        category=cat,
                        component_type="DEDUCTION",
                        amount=amt or Decimal("0.00"),
                        ytd_amount=ytd,
                        source_page=page.page_number,
                        extraction_method="pdfplumber_packed_cell",
                        is_non_cash_perq=non_cash,
                        is_unknown=unknown,
                    )
                )

            totals_row = tbl[3]
            total_earnings = to_decimal(totals_row[1] if len(totals_row) > 1 else None)
            ytd_earnings = to_decimal(totals_row[3] if len(totals_row) > 3 else None)
            total_deductions = to_decimal(totals_row[6] if len(totals_row) > 6 else None)
            ytd_deductions = to_decimal(totals_row[7] if len(totals_row) > 7 else None)

            if len(tbl) >= 5:
                net_cell = tbl[4][0]
                m_net = re.search(r"Net Payable\s+Rs\.?\s*([\d,]+(?:\.\d{2})?)", net_cell, re.IGNORECASE)
                if m_net:
                    net_salary = to_decimal(m_net.group(1))
                m_words = re.search(r"Net Payable in Words\s*:\s*(.+)", net_cell, re.IGNORECASE)
                if m_words:
                    net_pay_words = m_words.group(1).strip()

            if len(tbl) >= 8:
                pf_row = tbl[7]
                ee_ytd = to_decimal(pf_row[0] if len(pf_row) > 0 else None)
                er_ytd = to_decimal(pf_row[2] if len(pf_row) > 2 else None)
                if ee_ytd is not None:
                    statutory_summaries.append(
                        SalaryComponent(
                            original_label="Employee Contribution to PF (YTD)",
                            normalized_name="Employee EPF YTD",
                            category="pf_detail",
                            component_type="STATUTORY_SUMMARY",
                            amount=Decimal("0.00"),
                            ytd_amount=ee_ytd,
                            source_page=page.page_number,
                            extraction_method="pdfplumber_packed_cell",
                        )
                    )
                if er_ytd is not None:
                    employer_contribs.append(
                        SalaryComponent(
                            original_label="Employer Contribution to PF (YTD)",
                            normalized_name="Employer EPF Contribution",
                            category="employer_epf",
                            component_type="EMPLOYER_CONTRIBUTION",
                            amount=Decimal("0.00"),
                            ytd_amount=er_ytd,
                            source_page=page.page_number,
                            extraction_method="pdfplumber_packed_cell",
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


class Microsoft2023SalaryParser(BaseSalaryParser):
    """Parser for Microsoft India (R&D) 2023 multi-row spaced table format."""

    parser_name = "microsoft_india_2023"
    parser_version = "1.0.0"
    format_id = "microsoft_2023"
    employer_name = "MICROSOFT INDIA (R&D) PRIVATE LIMITED"
    min_score = 0.75

    def __init__(self, mapper: Optional[SalaryComponentMapper] = None) -> None:
        self._mapper = mapper or SalaryComponentMapper()

    def detect_score(self, ctx: SalaryDocumentContext) -> float:
        text = ctx.full_text_lower
        if "microsoft india (r&d) private limited" not in text:
            return 0.0
        score = 0.45
        if "pf number" in text and "pfno:" not in text:
            score += 0.30
        if len(ctx.pages[0].tables) >= 2 and len(ctx.pages[0].tables[-1]) >= 15:
            score += 0.25
        return min(1.0, score)

    def parse(self, ctx: SalaryDocumentContext) -> ParsedSalarySlip:
        page = ctx.pages[0]
        month, year, pay_period = _parse_msft_period(ctx.full_text)
        meta = SalaryMetadata(
            employer_name="Microsoft India",
            employer_legal_entity=self.employer_name,
            pay_period=pay_period,
            payslip_month=month,
            payslip_year=year,
        )
        _extract_meta_from_text(ctx.full_text, meta)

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
        warnings: List[str] = []

        main_tbl = page.tables[-1] if page.tables else []
        in_ed_section = False
        expect_pf_values = False

        for row in main_tbl:
            non_empty = [c.strip() for c in row if c and c.strip()]
            if not non_empty:
                continue
            first = non_empty[0]
            first_low = first.lower()

            if first_low == "earnings" and any("deductions" in c.lower() for c in non_empty):
                in_ed_section = True
                continue

            if "net payable" in first_low:
                in_ed_section = False
                m_net = re.search(r"Net Payable\s+Rs\.?\s*([\d,]+(?:\.\d{2})?)", first, re.IGNORECASE)
                if m_net:
                    net_salary = to_decimal(m_net.group(1))
                m_words = re.search(r"Net Payable in Words\s*:\s*(.+)", first, re.IGNORECASE)
                if m_words:
                    net_pay_words = m_words.group(1).strip()
                continue

            if "employee contribution to pf" in first_low:
                expect_pf_values = True
                continue

            if expect_pf_values and len(non_empty) >= 2 and to_decimal(non_empty[0]) is not None:
                expect_pf_values = False
                ee_ytd = to_decimal(non_empty[0])
                er_ytd = to_decimal(non_empty[1])
                if ee_ytd is not None:
                    statutory_summaries.append(
                        SalaryComponent(
                            original_label="Employee Contribution to PF (YTD)",
                            normalized_name="Employee EPF YTD",
                            category="pf_detail",
                            component_type="STATUTORY_SUMMARY",
                            amount=Decimal("0.00"),
                            ytd_amount=ee_ytd,
                            source_page=page.page_number,
                            extraction_method="pdfplumber_table",
                        )
                    )
                if er_ytd is not None:
                    employer_contribs.append(
                        SalaryComponent(
                            original_label="Employer Contribution to PF (YTD)",
                            normalized_name="Employer EPF Contribution",
                            category="employer_epf",
                            component_type="EMPLOYER_CONTRIBUTION",
                            amount=Decimal("0.00"),
                            ytd_amount=er_ytd,
                            source_page=page.page_number,
                            extraction_method="pdfplumber_table",
                        )
                    )
                continue

            if not in_ed_section:
                continue

            # Spaced 16-col layout:
            # Left (Earnings): col 0=label, col 3=current, col 7=ytd
            # Right (Deductions): col 8=label, col 13=current, col 14=ytd
            e_lbl = row[0].strip() if len(row) > 0 else ""
            d_lbl = row[8].strip() if len(row) > 8 else ""

            if e_lbl.lower() == "total earnings":
                total_earnings = to_decimal(row[3] if len(row) > 3 else None)
                ytd_earnings = to_decimal(row[7] if len(row) > 7 else None)
                if d_lbl.lower() == "total deductions":
                    total_deductions = to_decimal(row[13] if len(row) > 13 else None)
                    ytd_deductions = to_decimal(row[14] if len(row) > 14 else None)
                in_ed_section = False
                continue

            if e_lbl:
                amt = to_decimal(row[3] if len(row) > 3 else None, Decimal("0.00"))
                ytd = to_decimal(row[7] if len(row) > 7 else None)
                norm, cat, non_cash, unknown = self._mapper.map_component(e_lbl, "EARNING")
                earnings.append(
                    SalaryComponent(
                        original_label=e_lbl,
                        normalized_name=norm,
                        category=cat,
                        component_type="EARNING",
                        amount=amt or Decimal("0.00"),
                        ytd_amount=ytd,
                        source_page=page.page_number,
                        extraction_method="pdfplumber_table",
                        is_non_cash_perq=non_cash,
                        is_unknown=unknown,
                    )
                )

            if d_lbl:
                d_amt = to_decimal(row[13] if len(row) > 13 else None, Decimal("0.00"))
                d_ytd = to_decimal(row[14] if len(row) > 14 else None)
                norm, cat, non_cash, unknown = self._mapper.map_component(d_lbl, "DEDUCTION")
                deductions.append(
                    SalaryComponent(
                        original_label=d_lbl,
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
