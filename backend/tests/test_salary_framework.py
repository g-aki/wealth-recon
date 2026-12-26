"""Phase 1 tests: Salary parser framework, detector, registry, mapper, and PII masking."""

from decimal import Decimal
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.parsers.salary import (  # noqa: E402
    BaseSalaryParser,
    ParsedSalarySlip,
    SalaryComponentMapper,
    SalaryDocumentContext,
    SalaryDocumentDetector,
    SalaryMetadata,
    SalaryParserRegistry,
    mask_identifier,
    mask_pan,
    to_decimal,
)


class _DummyVariantV1(BaseSalaryParser):
    parser_name = "sample_employer_v1"
    parser_version = "1.0.0"
    format_id = "sample_v1"
    employer_name = "Sample Employer"

    def detect_score(self, ctx: SalaryDocumentContext) -> float:
        text = ctx.full_text_lower
        if "sample employer" in text and "reference amount" in text:
            return 0.92
        return 0.0

    def parse(self, ctx: SalaryDocumentContext) -> ParsedSalarySlip:
        return ParsedSalarySlip(
            metadata=SalaryMetadata(employer_name=self.employer_name, pay_period="2025-04"),
            total_earnings=Decimal("100000.00"),
            total_deductions=Decimal("20000.00"),
            net_salary=Decimal("80000.00"),
        )


class _DummyVariantV2(BaseSalaryParser):
    parser_name = "sample_employer_v2"
    parser_version = "1.0.0"
    format_id = "sample_v2"
    employer_name = "Sample Employer"

    def detect_score(self, ctx: SalaryDocumentContext) -> float:
        text = ctx.full_text_lower
        if "sample employer" in text and "worked days" in text:
            return 0.95
        return 0.0

    def parse(self, ctx: SalaryDocumentContext) -> ParsedSalarySlip:
        return ParsedSalarySlip(
            metadata=SalaryMetadata(employer_name=self.employer_name, pay_period="2025-05"),
            total_earnings=Decimal("120000.00"),
            total_deductions=Decimal("25000.00"),
            net_salary=Decimal("95000.00"),
        )


def test_pii_masking_and_decimal_helpers():
    assert mask_pan("abcde1234f") == "XXXXXX234F"
    assert mask_identifier("123456789012") == "XXXXXXXX9012"
    assert mask_identifier("") is None
    assert to_decimal("₹ 1,54,840.00") == Decimal("154840.00")
    assert to_decimal("(2,500.50)") == Decimal("-2500.50")
    assert to_decimal("N/A") is None


def test_salary_document_detector_distinguishes_payslips_from_other_docs():
    detector = SalaryDocumentDetector()

    payslip_ctx = SalaryDocumentContext.from_text(
        "payslip_1_2025.pdf",
        "Sample Corp\nPayslip for the month of Jan 2025\nEarnings\nBasic 50000\nHRA 20000\nDeductions\nIncome Tax 5000\nNet Pay 65000",
    )
    res = detector.detect(payslip_ctx)
    assert res.is_salary_document is True
    assert res.confidence >= 0.55

    cas_ctx = SalaryDocumentContext.from_text(
        "NOV2024_TXN.pdf",
        "CDSL Consolidated Account Statement for Demat Account",
    )
    assert detector.detect(cas_ctx).is_salary_document is False

    epf_ctx = SalaryDocumentContext.from_text(
        "passbook.pdf",
        "EPFO Member Passbook UAN 100000000000 Basic Wages",
    )
    assert detector.detect(epf_ctx).is_salary_document is False

    scanned_ctx = SalaryDocumentContext.from_text("scanned.pdf", "")
    assert detector.detect(scanned_ctx).is_salary_document is False


def test_registry_selects_variant_and_handles_unsupported_safely():
    registry = SalaryParserRegistry()
    registry.register(_DummyVariantV1())
    registry.register(_DummyVariantV2())

    ctx_v1 = SalaryDocumentContext.from_text(
        "slip_v1.pdf",
        "Sample Employer\nPayslip for Apr 2025\nEarnings Reference Amount\nBasic 50000\nHRA 20000\nDeductions\nIncome Tax 5000\nNet Pay 65000",
    )
    slip_v1 = registry.parse_context(ctx_v1)
    assert slip_v1.status == "PARSED"
    assert slip_v1.format_id == "sample_v1"
    assert slip_v1.net_salary == Decimal("80000.00")

    ctx_v2 = SalaryDocumentContext.from_text(
        "slip_v2.pdf",
        "Sample Employer\nPayslip for May 2025\nWorked Days 31\nEarnings\nBasic 60000\nHRA 24000\nDeductions\nIncome Tax 6000\nNet Pay 78000",
    )
    slip_v2 = registry.parse_context(ctx_v2)
    assert slip_v2.status == "PARSED"
    assert slip_v2.format_id == "sample_v2"
    assert slip_v2.net_salary == Decimal("95000.00")

    unknown_ctx = SalaryDocumentContext.from_text(
        "unknown_co.pdf",
        "Another Employer Ltd\nPayslip for Jun 2025\nEarnings\nBasic 50000\nHRA 20000\nDeductions\nIncome Tax 5000\nNet Pay 65000",
    )
    slip_unknown = registry.parse_context(unknown_ctx)
    assert slip_unknown.status == "UNSUPPORTED_FORMAT"
    assert slip_unknown.net_salary is None


def test_component_mapper_normalizes_variants_and_preserves_unknowns():
    mapper = SalaryComponentMapper()

    assert mapper.map_component("H.R.A", "EARNING") == ("House Rent Allowance", "hra", False, False)
    assert mapper.map_component("Meal Gross Up", "EARNING") == ("Meal Perquisite Gross-Up", "employer_perquisites", True, False)
    assert mapper.map_component("Profession Tax", "DEDUCTION") == ("Professional Tax", "professional_tax", False, False)
    assert mapper.map_component("Labor Welfare Fund", "DEDUCTION") == ("Labour Welfare Fund", "other_recoveries", False, False)
    assert mapper.map_component("ESPP", "DEDUCTION") == ("ESPP Contribution", "espp_deduction", False, False)
    assert mapper.map_component("Unclaimed Meal coupon", "EARNING") == ("Unclaimed Meal Coupon", "food_allowance", False, False)
    assert mapper.map_component("Salary Advance", "DEDUCTION") == ("Salary Advance Recovery", "salary_advance_recovery", False, False)
    assert mapper.map_component("PF Benefit Allowance", "EARNING") == ("PF Benefit Allowance", "other_earnings", False, False)
    assert mapper.map_component("Special Bonus", "EARNING") == ("Special Bonus", "performance_bonus", False, False)
    assert mapper.map_component("Flex Point Income", "EARNING") == ("Flexible Benefit Allowance", "flexible_benefit_allowance", False, False)
    assert mapper.map_component("Gross Up Catch Up", "EARNING") == ("Tax Gross-Up Catch Up", "employer_perquisites", True, False)
    assert mapper.map_component("SPOT BONUS", "EARNING") == ("Spot Bonus", "performance_bonus", False, False)
    assert mapper.map_component("Medical Insurance", "DEDUCTION") == ("Insurance Premium Deduction", "insurance_deduction", False, False)
    assert mapper.map_component("Exgratia", "EARNING") == ("Ex-Gratia", "other_earnings", False, False)
    assert mapper.map_component("Salary Hold", "DEDUCTION") == ("Salary Hold / Release", "other_recoveries", False, False)

    # Unknown components must be preserved, not discarded
    assert mapper.map_component("Custom Wellness Allowance", "EARNING") == (
        "Custom Wellness Allowance",
        "unknown_earning",
        False,
        True,
    )
    assert mapper.map_component("Bike Lease Recovery", "DEDUCTION") == (
        "Bike Lease Recovery",
        "unknown_deduction",
        False,
        True,
    )
