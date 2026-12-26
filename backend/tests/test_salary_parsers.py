"""Phase 2 tests: Employer-specific salary parsers with anonymized golden-file fixtures."""

from decimal import Decimal
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.parsers.salary import (  # noqa: E402
    DEFAULT_SALARY_REGISTRY,
    SalaryDocumentContext,
)

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "salary"


def _load_fixture(name: str) -> dict:
    return json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))


def test_flipkart_v1_golden_fixture():
    expected = _load_fixture("flipkart_v1_expected.json")
    tables = [
        [
            ["Employee Code", "999999", "Employee Name", "Test Employee"],
            ["Date Of Birth", "01/01/1990", "Designation", "SOFTWARE ENGINEER"],
            ["Original Hire Date", "", "Entity DOJ", "01/05/2017"],
            ["Bank Name", "SAMPLE BANK", "Bank A/C No", "999999999999"],
            ["PAN NO", "ABCDE1234F", "Universal Account Number", "100000000001"],
            ["PF No.", "PY/BOM/00000/00001", "No of Days / LOP/LOPR", "31.00 / 0.00 / 0.00"],
            ["Arrear Paid Days", "0.00", "", ""],
        ],
        [
            ["Earnings", "Reference Amount", "Amount", "Arrear Amount", "Year to Date", "Deductions", "Amount", "Year to Date"],
            ["Basic", "75,000.00", "75,000.00", "0.00", "750,000.00", "Profession Tax", "200.00", "2,000.00"],
            ["H.R.A", "30,000.00", "30,000.00", "0.00", "300,000.00", "Provident Fund (PF)", "9,000.00", "90,000.00"],
            ["Leave Travel Allowance", "5,000.00", "5,000.00", "0.00", "50,000.00", "Income Tax", "15,000.00", "150,000.00"],
            ["Special Allowance", "20,000.00", "20,000.00", "0.00", "200,000.00", "Loan", "1,000.00", "10,000.00"],
            ["Gross Earnings", "", "130,000.00", "", "1,300,000.00", "Gross Deductions", "25,200.00", "252,000.00"],
            ["Net Pay", "104,800.00", "", "", "", "", "", ""],
            ["Net Pay In Words", "Rupees One Lakh Four Thousand Eight Hundred Only", "", "", "", "", "", ""],
            ["Provident Fund(PF) Details", "Amount", "Year to Date", "", "", "", "", ""],
            ["Employee Contribution to PF", "9,000.00", "90,000.00", "", "", "", "", ""],
            ["Employer Contribution to EPS", "1,250.00", "12,500.00", "", "", "", "", ""],
            ["Employer Contribution to PF", "7,750.00", "77,500.00", "", "", "", "", ""],
        ],
    ]
    text = (
        "Flipkart Internet Private Limited\n"
        "Payslip for the month of Jan 2020\n"
        "Earnings Reference Amount Amount Arrear Amount Year to Date Deductions\n"
        "Gross Earnings 130,000.00 Gross Deductions 25,200.00\n"
        "Net Pay 104,800.00\n"
        "Provident Fund(PF) Details"
    )
    ctx = SalaryDocumentContext.from_text("payslip_1_2020.pdf", text, tables=tables)
    slip = DEFAULT_SALARY_REGISTRY.parse_context(ctx)

    assert slip.status == "PARSED"
    assert slip.format_id == expected["format_id"]
    assert slip.metadata.employer_name == expected["employer_name"]
    assert slip.metadata.pay_period == expected["pay_period"]
    assert slip.metadata.pan_masked == expected["pan_masked"]
    assert slip.total_earnings == Decimal(expected["total_earnings"])
    assert slip.total_deductions == Decimal(expected["total_deductions"])
    assert slip.net_salary == Decimal(expected["net_salary"])

    got_earnings = {c.category: str(c.amount) for c in slip.earnings}
    assert got_earnings == expected["earnings"]
    got_deductions = {c.category: str(c.amount) for c in slip.deductions}
    assert got_deductions == expected["deductions"]
    got_er = {c.category: str(c.amount) for c in slip.employer_contributions}
    assert got_er == expected["employer_contributions"]


def test_microsoft_2020_golden_fixture():
    expected = _load_fixture("microsoft_2020_expected.json")
    tables = [
        [
            ["Employee Code : 999999 Bank Name : SAMPLE BANK Name : Test Employee Bank A/c No. : 999999999999 PAN^ : ABCDE1234F PF Details : UAN:100000000001 PFNo:APHYD00000000000000001 Worked Days : 30.0 LOP** : 0.0", "", "", "", "", "", "", ""],
            ["Earnings", "Current Month", "", "YTD*", "Deductions", "", "Current Month", "YTD*"],
            [
                "Basic\nHouse Rent Allowance\nSpecial Allowance\nSigning Bonus",
                "80,000\n32,000\n28,000\n50,000",
                "",
                "80,000\n32,000\n28,000\n50,000",
                "Provident Fund Deduction\nIncome Tax Deduction\nProfession Tax",
                "",
                "9,600\n35,000\n200",
                "9,600\n35,000\n200",
            ],
            ["Total Earnings", "1,90,000", "", "1,90,000", "Total Deductions", "", "44,800", "44,800"],
            ["Net Payable Rs. 1,45,200\nNet Payable in Words : Rupees One Lakh Forty Five Thousand Two Hundred Only", "", "", "", "", "", "", ""],
            ["PF Contribution (in Rs.) YTD* 2020-2021", "", "", "", "", "", "", ""],
            ["Employee Contribution to PF", "", "Employer Contribution to PF", "", "", "Total", "", ""],
            ["9,600", "", "9,600", "", "", "19,200", "", ""],
        ]
    ]
    text = (
        "MICROSOFT INDIA (R&D) PRIVATE LIMITED\n"
        "Payslip for the month of September 2020\n"
        "Employee Code : 999999 Bank Name : SAMPLE BANK\n"
        "Name : Test Employee Bank A/c No. : 999999999999\n"
        "Designation : Software Engineer 2 PAN^ : ABCDE1234F\n"
        "PF Details : UAN:100000000001\nPFNo:APHYD00000000000000001\n"
        "Earnings Current Month YTD* Deductions Current Month YTD*\n"
        "Basic 80,000\nTotal Earnings 1,90,000 Total Deductions 44,800\nNet Payable Rs. 1,45,200"
    )
    ctx = SalaryDocumentContext.from_text("msft_2020.pdf", text, tables=tables)
    slip = DEFAULT_SALARY_REGISTRY.parse_context(ctx)

    assert slip.status == "PARSED"
    assert slip.format_id == expected["format_id"]
    assert slip.metadata.employer_name == expected["employer_name"]
    assert slip.metadata.pay_period == expected["pay_period"]
    assert slip.metadata.pan_masked == expected["pan_masked"]
    assert slip.total_earnings == Decimal(expected["total_earnings"])
    assert slip.total_deductions == Decimal(expected["total_deductions"])
    assert slip.net_salary == Decimal(expected["net_salary"])


def test_microsoft_2023_golden_fixture():
    expected = _load_fixture("microsoft_2023_expected.json")
    # 16-col spaced table matching Microsoft 2023 layout
    def r16(**cols):
        row = [""] * 16
        for k, v in cols.items():
            row[int(k[1:])] = v
        return row

    main_table = [
        r16(c0="Payslip for the month of March 2023"),
        r16(c0="Employee Code", c2="999999", c8="Bank Name", c12="SAMPLE BANK"),
        r16(c0="Name", c2="Test Employee", c8="Bank A/c No.", c12="999999999999"),
        r16(c0="Designation", c2="Software Engineer 2", c8="PAN^", c12="ABCDE1234F"),
        r16(c0="PF Number", c2="APHYD00000000000000001", c8="UAN", c12="100000000001"),
        r16(c0="Worked Days", c2="31.0", c8="LOP**", c12="0.0"),
        r16(c0="Earnings", c3="Current Month", c7="YTD*", c8="Deductions", c13="Current Month", c14="YTD*"),
        r16(c0="Basic", c3="90,000", c7="10,80,000", c8="Provident Fund Deduction", c13="10,800", c14="1,29,600"),
        r16(c0="House Rent Allowance", c3="36,000", c7="4,32,000", c8="Voluntary Provident Fund", c13="5,000", c14="60,000"),
        r16(c0="Special Allowance", c3="34,000", c7="4,08,000", c8="Income Tax Deduction", c13="30,000", c14="3,60,000"),
        r16(c0="Meal Gross Up", c3="168", c7="168", c8="ESPP", c13="15,000", c14="1,80,000"),
        r16(c0="", c8="Profession Tax", c13="200", c14="2,400"),
        r16(c0="Total Earnings", c3="1,60,168", c7="19,20,168", c8="Total Deductions", c13="61,000", c14="7,32,000"),
        r16(c0="Net Payable Rs. 99,168\nNet Payable in Words : Rupees Ninety Nine Thousand One Hundred and Sixty Eight Only"),
        r16(c0="Employee Contribution to PF\n(including VPF^^ if any)", c6="Employer Contribution to PF", c12="Total"),
        r16(c0="1,89,600", c6="1,29,600", c12="3,19,200"),
    ]
    text = (
        "MICROSOFT INDIA (R&D) PRIVATE LIMITED\n"
        "Payslip for the month of March 2023\n"
        "Employee Code : 999999 Bank Name : SAMPLE BANK\n"
        "Name : Test Employee Bank A/c No. : 999999999999\n"
        "Designation : Software Engineer 2 PAN^ : ABCDE1234F\n"
        "PF Number : APHYD00000000000000001 UAN : 100000000001\n"
        "Earnings Current Month YTD* Deductions Current Month YTD*\n"
        "Basic 90,000\nNet Payable Rs. 99,168"
    )
    ctx = SalaryDocumentContext.from_text("msft_2023.pdf", text, tables=[[["MICROSOFT INDIA (R&D) PRIVATE LIMITED"]], main_table])
    slip = DEFAULT_SALARY_REGISTRY.parse_context(ctx)

    assert slip.status == "PARSED"
    assert slip.format_id == expected["format_id"]
    assert slip.metadata.employer_name == expected["employer_name"]
    assert slip.metadata.pay_period == expected["pay_period"]
    assert slip.metadata.pan_masked == expected["pan_masked"]
    assert slip.total_earnings == Decimal(expected["total_earnings"])
    assert slip.total_deductions == Decimal(expected["total_deductions"])
    assert slip.net_salary == Decimal(expected["net_salary"])

    # Verify non-cash perquisite and ESPP categorization
    perqs = [c for c in slip.earnings if c.is_non_cash_perq]
    assert len(perqs) == 1 and perqs[0].category == "employer_perquisites"
    espp = [c for c in slip.deductions if c.category == "espp_deduction"]
    assert len(espp) == 1 and espp[0].amount == Decimal("15000")


def test_vmware_2024_rsu_adjustment_and_espp_refund():
    tables = [
        [
            ["Employee Code", "999999", "Employee Name", "Test Employee"],
            ["Bank", "SAMPLE BANK", "Bank A/c No.", "999999999999"],
            ["DOJ", "01/01/2024", "LOP Days", "0"],
            ["PAN", "ABCDE1234F", "Work Days", "31"],
            ["Location", "Bengaluru", "PF No.", "PYBOM00000000000000001"],
            ["Department", "R&D", "Designation", "Staff Engineer"],
            ["CostCenter", "1000", "PF UAN", "100000000001"],
            ["Gratuity Start Date", "01-Jan-2024", "", ""],
        ]
    ]
    text = (
        "Payslip For : MAR-2026\n"
        "VMware Software India Private Limited\n"
        "Earnings Earned Deductions Amount\n"
        "Basic 100,000 Provident Fund 12,000\n"
        "House Rent Allowance 40,000 Professional Tax 200\n"
        "Special Allowance 60,000 Income Tax 250,000\n"
        "Stock Purchase Plan Refund -5,000\n"
        "GROSS EARNING 200,000 GROSS DEDUCTIONS 257,200\n"
        "NET PAY -57,200\n"
        "RSU WITHHOLDING TAX ADJUSTMENT 180,000\n"
        "FINAL NET PAY 122,800\n"
        "PERQUISITES VALUE Amount in Rs RSU WITHHOLDING TAX Amount in Rs\n"
        "Restriction Stock Value 500,000 Restriction Stock Tax 180,000\n"
        "Employee Stock Purchase Taxable 25,000\n"
    )
    ctx = SalaryDocumentContext.from_text("01010294_MAR_2026.pdf", text, tables=tables)
    slips = DEFAULT_SALARY_REGISTRY.parse_context_multi(ctx)
    assert len(slips) == 1
    slip = slips[0]
    assert slip.status == "PARSED"
    assert slip.format_id == "vmware_2024"
    assert slip.metadata.pay_period == "2026-03"
    assert slip.total_earnings == Decimal("200000")
    assert slip.total_deductions == Decimal("257200")
    assert slip.net_salary == Decimal("122800")
    stat_cats = {c.category: c.amount for c in slip.statutory_summaries}
    assert stat_cats["rsu_perquisite_value"] == Decimal("500000")
    assert stat_cats["espp_perquisite_value"] == Decimal("25000")
    assert stat_cats["rsu_withholding_tax"] == Decimal("180000")

