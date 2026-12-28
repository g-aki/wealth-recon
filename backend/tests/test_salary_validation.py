"""Phase 3 tests: Salary validation & data-quality engine."""

from decimal import Decimal
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.parsers.salary import (  # noqa: E402
    ParsedSalarySlip,
    SalaryComponent,
    SalaryMetadata,
)
from app.parsers.salary.validator import SalaryValidator  # noqa: E402


def _make_valid_slip(period: str = "2025-04", month: int = 4, year: int = 2025) -> ParsedSalarySlip:
    return ParsedSalarySlip(
        metadata=SalaryMetadata(
            employer_name="Sample Corp",
            pay_period=period,
            payslip_month=month,
            payslip_year=year,
        ),
        earnings=[
            SalaryComponent("Basic", "Basic Salary", "basic_salary", "EARNING", Decimal("60000.00")),
            SalaryComponent("HRA", "House Rent Allowance", "hra", "EARNING", Decimal("24000.00")),
        ],
        deductions=[
            SalaryComponent("PF", "Employee EPF", "employee_epf", "DEDUCTION", Decimal("7200.00")),
            SalaryComponent("TDS", "Income Tax / TDS", "income_tax", "DEDUCTION", Decimal("8000.00")),
        ],
        total_earnings=Decimal("84000.00"),
        total_deductions=Decimal("15200.00"),
        net_salary=Decimal("68800.00"),
        ytd_earnings=Decimal("84000.00"),
    )


def test_validator_passes_valid_slip():
    v = SalaryValidator()
    res = v.validate(_make_valid_slip())
    assert res.status == "PARSED_OK"
    assert res.issues == []


def test_validator_catches_arithmetic_mismatch_without_mutating():
    v = SalaryValidator()
    slip = _make_valid_slip()
    slip.net_salary = Decimal("60000.00")  # mismatch: 84000 - 15200 = 68800
    res = v.validate(slip)
    assert res.status == "REQUIRES_REVIEW"
    assert any(i.rule_id == "SAL_NET_MISMATCH" for i in res.issues)
    assert slip.net_salary == Decimal("60000.00")  # never auto-corrected


def test_validator_warns_on_unknown_component_and_ytd_decrease():
    v = SalaryValidator()
    prev = _make_valid_slip("2025-04", 4, 2025)
    prev.ytd_earnings = Decimal("200000.00")

    cur = _make_valid_slip("2025-05", 5, 2025)
    cur.ytd_earnings = Decimal("150000.00")
    cur.earnings[0].is_unknown = True

    res = v.validate(cur, previous_slip=prev)
    assert res.status == "PARSED_WITH_WARNINGS"
    rule_ids = {i.rule_id for i in res.issues}
    assert "SAL_UNKNOWN_COMPONENT" in rule_ids
    assert "SAL_YTD_DECREASE" in rule_ids


def test_validate_pay_period_strict_yyyy_mm():
    import pytest
    from app.salary.service import validate_pay_period

    assert validate_pay_period("2025-04") == ("2025-04", 4, 2025)
    assert validate_pay_period("2025-04", month=4, year=2025) == ("2025-04", 4, 2025)

    for bad in (None, "", "1970-01", "2025-00", "2025-13", "25-04", "Apr-2025", "2025/04"):
        with pytest.raises(ValueError):
            validate_pay_period(bad)

    with pytest.raises(ValueError):
        validate_pay_period("2025-04", month=5, year=2025)
    with pytest.raises(ValueError):
        validate_pay_period("2025-04", month=4, year=2024)
