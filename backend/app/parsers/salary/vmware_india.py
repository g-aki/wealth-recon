from __future__ import annotations

from datetime import datetime
from decimal import Decimal
import logging
import re
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

from app.parsers.salary.base import (
    BaseSalaryParser,
    PageContent,
    ParsedSalarySlip,
    SalaryComponent,
    SalaryDocumentContext,
    SalaryMetadata,
    mask_identifier,
    mask_pan,
    to_decimal,
)
from app.parsers.salary.component_mapper import SalaryComponentMapper
from app.parsers.salary.microsoft_india import _extract_meta_from_text, _parse_msft_period


class VMware2023MultiPageParser(BaseSalaryParser):
    """Parser for VMware Software India 2023 multi-page or single-page payslip PDFs."""

    parser_name = "vmware_india_2023"
    parser_version = "1.0.0"
    format_id = "vmware_2023"
    employer_name = "VMware Software India Private Limited"
    min_score = 0.75

    def __init__(self, mapper: Optional[SalaryComponentMapper] = None) -> None:
        self._mapper = mapper or SalaryComponentMapper()

    def detect_score(self, ctx: SalaryDocumentContext) -> float:
        text = ctx.full_text_lower
        if "vmware software india private limited" not in text:
            return 0.0
        score = 0.45
        if "payslip for the month of" in text:
            score += 0.35
        if "pf contribution (in rs.)" in text:
            score += 0.20
        return min(1.0, score)

    def _parse_single_page(self, page: PageContent) -> ParsedSalarySlip:
        month, year, pay_period = _parse_msft_period(page.text)
        meta = SalaryMetadata(
            employer_name="VMware India",
            employer_legal_entity=self.employer_name,
            pay_period=pay_period,
            payslip_month=month,
            payslip_year=year,
        )
        _extract_meta_from_text(page.text, meta)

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
        in_ed = False
        expect_pf = False

        for row in main_tbl:
            non_empty = [c.strip() for c in row if c and c.strip()]
            if not non_empty:
                continue
            first = non_empty[0]
            first_low = first.lower()

            if first_low == "earnings" and any("deductions" in c.lower() for c in non_empty):
                in_ed = True
                continue

            if "net payable" in first_low:
                in_ed = False
                m_net = re.search(r"Net Payable\s+Rs\.?\s*([\d,]+(?:\.\d{2})?)", first, re.IGNORECASE)
                if m_net:
                    net_salary = to_decimal(m_net.group(1))
                m_words = re.search(r"Net Payable in Words\s*:\s*(.+)", first, re.IGNORECASE)
                if m_words:
                    net_pay_words = m_words.group(1).strip()
                continue

            if "employee contribution to pf" in first_low:
                expect_pf = True
                continue

            if expect_pf and len(non_empty) >= 2 and to_decimal(non_empty[0]) is not None:
                expect_pf = False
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

            if not in_ed:
                continue

            # 12-col layout:
            # Earnings: col 0=label, col 3=current, col 4=ytd
            # Deductions: col 7=label, col 10=current, col 11=ytd
            e_lbl = row[0].strip() if len(row) > 0 else ""
            d_lbl = row[7].strip() if len(row) > 7 else ""

            if e_lbl.lower() == "total earnings":
                total_earnings = to_decimal(row[3] if len(row) > 3 else None)
                ytd_earnings = to_decimal(row[4] if len(row) > 4 else None)
                if d_lbl.lower() == "total deductions":
                    total_deductions = to_decimal(row[10] if len(row) > 10 else None)
                    ytd_deductions = to_decimal(row[11] if len(row) > 11 else None)
                in_ed = False
                continue

            if e_lbl:
                amt = to_decimal(row[3] if len(row) > 3 else None, Decimal("0.00"))
                ytd = to_decimal(row[4] if len(row) > 4 else None)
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
                d_amt = to_decimal(row[10] if len(row) > 10 else None, Decimal("0.00"))
                d_ytd = to_decimal(row[11] if len(row) > 11 else None)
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
            warnings.append(f"Missing summary total_earnings or net_salary on page {page.page_number}")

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

    def parse(self, ctx: SalaryDocumentContext) -> ParsedSalarySlip:
        return self._parse_single_page(ctx.pages[0])

    def parse_all(self, ctx: SalaryDocumentContext) -> List[ParsedSalarySlip]:
        return [self._parse_single_page(page) for page in ctx.pages]


class VMware2024Parser(BaseSalaryParser):
    """Parser for VMware / Broadcom 2024-2026 payslips ('Payslip For : MMM-YYYY')."""

    parser_name = "vmware_india_2024"
    parser_version = "1.0.0"
    format_id = "vmware_2024"
    employer_name = "VMware Software India Private Limited"
    min_score = 0.75

    def __init__(self, mapper: Optional[SalaryComponentMapper] = None) -> None:
        self._mapper = mapper or SalaryComponentMapper()

    def detect_score(self, ctx: SalaryDocumentContext) -> float:
        text = ctx.full_text_lower
        if "vmware software india private limited" not in text:
            return 0.0
        score = 0.45
        if re.search(r"payslip\s+for\s*:\s*[a-z]{3}-\d{4}", text):
            score += 0.35
        if "gross earning" in text and "gross deductions" in text:
            score += 0.20
        return min(1.0, score)

    def parse(self, ctx: SalaryDocumentContext) -> ParsedSalarySlip:
        page = ctx.pages[0]
        text = page.text
        warnings: List[str] = []

        month, year, pay_period = None, None, None
        m_per = re.search(r"Payslip For\s*:\s*([A-Za-z]{3}-\d{4})", text, re.IGNORECASE)
        if m_per:
            try:
                dt = datetime.strptime(m_per.group(1), "%b-%Y")
                month, year, pay_period = dt.month, dt.year, f"{dt.year:04d}-{dt.month:02d}"
            except ValueError as exc:
                msg = f"Could not parse VMware payslip period {m_per.group(1)!r}: {exc}"
                logger.warning(msg)
                warnings.append(msg)

        meta = SalaryMetadata(
            employer_name="VMware India",
            employer_legal_entity=self.employer_name,
            pay_period=pay_period,
            payslip_month=month,
            payslip_year=year,
        )

        # Table 1 (8x4) metadata
        if page.tables:
            kv: Dict[str, str] = {}
            for row in page.tables[0]:
                for i in range(0, len(row) - 1, 2):
                    k = row[i].strip().lower()
                    v = row[i + 1].strip() if i + 1 < len(row) else ""
                    if k:
                        kv[k] = v.replace("\n", " ").strip()
            meta.employee_id_masked = mask_identifier(kv.get("employee code"))
            meta.employee_name = kv.get("employee name") or None
            meta.bank_name = kv.get("bank") or None
            meta.bank_account_masked = mask_identifier(kv.get("bank a/c no."))
            meta.date_of_joining = kv.get("doj") or None
            meta.lop_days = to_decimal(kv.get("lop days"))
            meta.working_days = to_decimal(kv.get("work days"))
            meta.paid_days = meta.working_days
            meta.pan_masked = mask_pan(kv.get("pan"))
            meta.pf_number_masked = mask_identifier(kv.get("pf no."))
            meta.department = kv.get("department") or None
            meta.designation = kv.get("designation") or None
            meta.location = kv.get("location") or None
            meta.uan_masked = mask_identifier(kv.get("pf uan"))

        earnings: List[SalaryComponent] = []
        deductions: List[SalaryComponent] = []
        statutory_summaries: List[SalaryComponent] = []
        total_earnings: Optional[Decimal] = None
        total_deductions: Optional[Decimal] = None
        net_pay_raw: Optional[Decimal] = None
        rsu_tax_adj: Optional[Decimal] = None
        final_net_pay: Optional[Decimal] = None

        # Parse Earnings/Deductions lines using layout_text so right-only deductions are distinguished by indentation
        in_ed = False
        ded_col_threshold = 30
        amt_pat = r"(-?[\d,]+(?:\.\d{2})?)"
        lines = (page.layout_text or text).splitlines()
        for raw_line in lines:
            s = raw_line.strip()
            if not s:
                continue
            low = s.lower()
            if re.match(r"^earnings\s+earned\s+deductions", low):
                in_ed = True
                idx_ded = raw_line.lower().find("deductions")
                if idx_ded > 15:
                    ded_col_threshold = max(20, idx_ded - 16)
                continue
            if low.startswith("gross earning "):
                in_ed = False
                m_ge = re.search(rf"GROSS EARNING\s+{amt_pat}", s, re.IGNORECASE)
                m_gd = re.search(rf"GROSS DEDUCTIONS\s+{amt_pat}", s, re.IGNORECASE)
                if m_ge:
                    total_earnings = to_decimal(m_ge.group(1))
                if m_gd:
                    total_deductions = to_decimal(m_gd.group(1))
                continue
            if low.startswith("net pay "):
                m_np = re.search(rf"NET PAY\s+{amt_pat}", s, re.IGNORECASE)
                if m_np:
                    net_pay_raw = to_decimal(m_np.group(1))
                continue
            if low.startswith("rsu withholding tax adjustment"):
                m_adj = re.search(rf"RSU WITHHOLDING TAX ADJUSTMENT\s+{amt_pat}", s, re.IGNORECASE)
                if m_adj:
                    rsu_tax_adj = to_decimal(m_adj.group(1))
                continue
            if low.startswith("final net pay"):
                m_fn = re.search(rf"FINAL NET PAY\s+{amt_pat}", s, re.IGNORECASE)
                if m_fn:
                    final_net_pay = to_decimal(m_fn.group(1))
                continue

            if in_ed:
                # Format: "<Earning Label> <Amt> <Deduction Label> <Amt>" OR single side
                m_both = re.match(
                    rf"^([A-Za-z &/().-]+?)\s+{amt_pat}\s+([A-Za-z &/().-]+?)\s+{amt_pat}$",
                    s,
                )
                if m_both:
                    e_lbl, e_val, d_lbl, d_val = m_both.group(1).strip(), m_both.group(2), m_both.group(3).strip(), m_both.group(4)
                    norm, cat, non_cash, unknown = self._mapper.map_component(e_lbl, "EARNING")
                    earnings.append(
                        SalaryComponent(
                            original_label=e_lbl,
                            normalized_name=norm,
                            category=cat,
                            component_type="EARNING",
                            amount=to_decimal(e_val, Decimal("0.00")) or Decimal("0.00"),
                            source_page=page.page_number,
                            extraction_method="pdfplumber_text",
                            is_non_cash_perq=non_cash,
                            is_unknown=unknown,
                        )
                    )
                    norm_d, cat_d, non_cash_d, unknown_d = self._mapper.map_component(d_lbl, "DEDUCTION")
                    deductions.append(
                        SalaryComponent(
                            original_label=d_lbl,
                            normalized_name=norm_d,
                            category=cat_d,
                            component_type="DEDUCTION",
                            amount=to_decimal(d_val, Decimal("0.00")) or Decimal("0.00"),
                            source_page=page.page_number,
                            extraction_method="pdfplumber_text",
                            is_non_cash_perq=non_cash_d,
                            is_unknown=unknown_d,
                        )
                    )
                else:
                    m_one = re.match(rf"^([A-Za-z &/().-]+?)\s+{amt_pat}$", s)
                    if m_one:
                        lbl, val = m_one.group(1).strip(), m_one.group(2)
                        leading_spaces = len(raw_line) - len(raw_line.lstrip(" "))
                        ctype = "DEDUCTION" if leading_spaces >= ded_col_threshold else "EARNING"
                        norm, cat, non_cash, unknown = self._mapper.map_component(lbl, ctype)
                        target_list = deductions if ctype == "DEDUCTION" else earnings
                        target_list.append(
                            SalaryComponent(
                                original_label=lbl,
                                normalized_name=norm,
                                category=cat,
                                component_type=ctype,
                                amount=to_decimal(val, Decimal("0.00")) or Decimal("0.00"),
                                source_page=page.page_number,
                                extraction_method="pdfplumber_layout_text",
                                is_non_cash_perq=non_cash,
                                is_unknown=unknown,
                            )
                        )

        if rsu_tax_adj is not None:
            statutory_summaries.append(
                SalaryComponent(
                    original_label="RSU WITHHOLDING TAX ADJUSTMENT",
                    normalized_name="RSU Withholding Tax Adjustment",
                    category="rsu_withholding_adjustment",
                    component_type="STATUTORY_SUMMARY",
                    amount=rsu_tax_adj,
                    source_page=page.page_number,
                    extraction_method="pdfplumber_text",
                )
            )

        # Extract Table 3 Perquisites Value & RSU Withholding Tax (if present)
        m_rsu_val = re.search(rf"Restriction Stock Value\s+{amt_pat}", text, re.IGNORECASE)
        if m_rsu_val:
            statutory_summaries.append(
                SalaryComponent(
                    original_label="Restriction Stock Value",
                    normalized_name="RSU Vesting Perquisite",
                    category="rsu_perquisite_value",
                    component_type="STATUTORY_SUMMARY",
                    amount=to_decimal(m_rsu_val.group(1), Decimal("0.00")) or Decimal("0.00"),
                    source_page=page.page_number,
                    extraction_method="pdfplumber_text",
                    is_non_cash_perq=True,
                )
            )
        m_espp_tax = re.search(rf"Employee Stock Purchase Taxable\s+{amt_pat}", text, re.IGNORECASE)
        if m_espp_tax:
            statutory_summaries.append(
                SalaryComponent(
                    original_label="Employee Stock Purchase Taxable",
                    normalized_name="ESPP Taxable Perquisite",
                    category="espp_perquisite_value",
                    component_type="STATUTORY_SUMMARY",
                    amount=to_decimal(m_espp_tax.group(1), Decimal("0.00")) or Decimal("0.00"),
                    source_page=page.page_number,
                    extraction_method="pdfplumber_text",
                    is_non_cash_perq=True,
                )
            )
        m_rsu_tax = re.search(rf"Restriction Stock Tax\s+{amt_pat}", text, re.IGNORECASE)
        if m_rsu_tax:
            statutory_summaries.append(
                SalaryComponent(
                    original_label="Restriction Stock Tax",
                    normalized_name="RSU Withholding Tax",
                    category="rsu_withholding_tax",
                    component_type="STATUTORY_SUMMARY",
                    amount=to_decimal(m_rsu_tax.group(1), Decimal("0.00")) or Decimal("0.00"),
                    source_page=page.page_number,
                    extraction_method="pdfplumber_text",
                )
            )

        effective_net = final_net_pay if final_net_pay is not None else net_pay_raw
        if total_earnings is None or effective_net is None:
            warnings.append("Missing summary total_earnings or net_salary")

        return ParsedSalarySlip(
            metadata=meta,
            earnings=earnings,
            deductions=deductions,
            statutory_summaries=statutory_summaries,
            total_earnings=total_earnings,
            total_deductions=total_deductions,
            net_salary=effective_net,
            status="PARSED" if not warnings else "NEEDS_REVIEW",
            warnings=warnings,
        )
