"""Phases 6-8 tests: Salary overview, earnings/deductions, and growth/CAGR analytics."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.salary.analytics import compute_salary_analytics  # noqa: E402


def test_salary_analytics_overview_fy_and_cagr():
    records = [
        {
            "id": 1,
            "employer_id": 10,
            "employer_name": "Employer A",
            "pay_period": "2020-01",
            "payslip_month": 1,
            "payslip_year": 2020,
            "designation": "SDE I",
            "total_earnings": 100000,
            "total_deductions": 20000,
            "net_salary": 80000,
            "employer_contributions_total": 5000,
        },
        {
            "id": 2,
            "employer_id": 20,
            "employer_name": "Employer B",
            "pay_period": "2022-01",
            "payslip_month": 1,
            "payslip_year": 2022,
            "designation": "SDE II",
            "total_earnings": 144000,
            "total_deductions": 34000,
            "net_salary": 110000,
            "employer_contributions_total": 7200,
        },
    ]
    components = [
        {"salary_record_id": 1, "component_type": "EARNING", "category": "basic_salary", "normalized_name": "Basic Salary", "amount": 60000, "is_non_cash_perq": False},
        {"salary_record_id": 1, "component_type": "EARNING", "category": "hra", "normalized_name": "House Rent Allowance", "amount": 40000, "is_non_cash_perq": False},
        {"salary_record_id": 1, "component_type": "DEDUCTION", "category": "income_tax", "normalized_name": "Income Tax / TDS", "amount": 15000, "is_non_cash_perq": False},
        {"salary_record_id": 1, "component_type": "DEDUCTION", "category": "employee_epf", "normalized_name": "Employee EPF", "amount": 5000, "is_non_cash_perq": False},
        {"salary_record_id": 2, "component_type": "EARNING", "category": "basic_salary", "normalized_name": "Basic Salary", "amount": 90000, "is_non_cash_perq": False},
        {"salary_record_id": 2, "component_type": "EARNING", "category": "performance_bonus", "normalized_name": "Performance Bonus", "amount": 54000, "is_non_cash_perq": False},
        {"salary_record_id": 2, "component_type": "DEDUCTION", "category": "income_tax", "normalized_name": "Income Tax / TDS", "amount": 24000, "is_non_cash_perq": False},
        {"salary_record_id": 2, "component_type": "DEDUCTION", "category": "espp_deduction", "normalized_name": "ESPP Contribution", "amount": 10000, "is_non_cash_perq": False},
    ]

    res = compute_salary_analytics(records, components)
    ov = res["overview"]
    assert ov["records_count"] == 2
    assert ov["total_earnings"] == 244000.0
    assert ov["total_net"] == 190000.0
    assert ov["total_tds"] == 39000.0
    assert ov["total_bonus"] == 54000.0
    assert ov["total_espp_deduction"] == 10000.0
    # 2020-01 -> 2022-01 is 2 years: (144000 / 100000)^0.5 - 1 = 20.0%
    assert res["overall_cagr_pct"] == 20.0
    assert len(res["employer_progression"]) == 2
    assert all(f["is_partial_year"] is True for f in res["fy_summary"])
    assert len(res["fy_summary"][0]["missing_months"]) == 11

    # Filter by employer_id
    filtered = compute_salary_analytics(records, components, employer_id=10)
    assert filtered["overview"]["records_count"] == 1
    assert filtered["overview"]["total_earnings"] == 100000.0
