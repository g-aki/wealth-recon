"""Phases 10-13 tests: Tax summary, total compensation, anomaly detection, and exports."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.salary.insights import (  # noqa: E402
    compute_salary_tax_summary,
    compute_total_compensation,
    cross_verify_salary_with_epf,
    detect_salary_anomalies,
)
from app.salary.reports import export_salary_csv, export_salary_excel  # noqa: E402


def test_tax_total_comp_anomalies_and_exports():
    records = [
        {
            "id": 1,
            "employer_id": 1,
            "employer_name": "Sample Corp",
            "pay_period": "2024-04",
            "payslip_month": 4,
            "payslip_year": 2024,
            "designation": "SDE II",
            "total_earnings": 150000,
            "total_deductions": 40000,
            "net_salary": 110000,
            "employer_contributions_total": 9000,
        },
        # Gap in 2024-05 -> 2024-06 has >25% drop and >40% TDS
        {
            "id": 2,
            "employer_id": 1,
            "employer_name": "Sample Corp",
            "pay_period": "2024-06",
            "payslip_month": 6,
            "payslip_year": 2024,
            "designation": "SDE II",
            "total_earnings": 100000,
            "total_deductions": 55000,
            "net_salary": 45000,
            "employer_contributions_total": 9000,
        },
    ]
    components = [
        {"salary_record_id": 1, "component_type": "EARNING", "category": "basic_salary", "normalized_name": "Basic Salary", "original_label": "Basic", "amount": 100000, "is_non_cash_perq": False},
        {"salary_record_id": 1, "component_type": "EARNING", "category": "performance_bonus", "normalized_name": "Performance Bonus", "original_label": "Bonus", "amount": 50000, "is_non_cash_perq": False},
        {"salary_record_id": 1, "component_type": "DEDUCTION", "category": "income_tax", "normalized_name": "Income Tax / TDS", "original_label": "TDS", "amount": 30000, "is_non_cash_perq": False},
        {"salary_record_id": 1, "component_type": "DEDUCTION", "category": "espp_deduction", "normalized_name": "ESPP Contribution", "original_label": "ESPP", "amount": 10000, "is_non_cash_perq": False},
        {"salary_record_id": 2, "component_type": "EARNING", "category": "basic_salary", "normalized_name": "Basic Salary", "original_label": "Basic", "amount": 100000, "is_non_cash_perq": False},
        {"salary_record_id": 2, "component_type": "DEDUCTION", "category": "income_tax", "normalized_name": "Income Tax / TDS", "original_label": "TDS", "amount": 45000, "is_non_cash_perq": False},
    ]
    us_lots = [
        {"acquired_date": "2024-05-15", "cost_basis": 1000.0, "share_source": "RSU", "source_system": "Fidelity"},
        {"acquired_date": "2024-05-15", "cost_basis": 500.0, "share_source": "ESPP", "source_system": "Fidelity"},
    ]

    tax = compute_salary_tax_summary(records, components)
    assert tax["by_financial_year"][0]["financial_year"] == "FY 2024-25"
    assert tax["by_financial_year"][0]["tds_deducted"] == 75000.0

    tc = compute_total_compensation(records, components, us_lots, default_usd_inr=85.0)
    fy_tc = tc["by_financial_year"][0]
    assert fy_tc["rsu_vested_cost_basis_inr"] == 85000.0
    assert fy_tc["espp_payroll_deductions"] == 10000.0
    # Total comp = 200k basic + 50k bonus + 18k er_pf + 85k RSU = 353k (ESPP not double-counted)
    assert fy_tc["total_compensation_inr"] == 353000.0

    anomalies = detect_salary_anomalies(records, components)
    rule_ids = {a["rule_id"] for a in anomalies}
    assert {"ANOM_MISSING_MONTH", "ANOM_HIGH_TDS", "ANOM_SALARY_DROP"}.issubset(rule_ids)

    csv_text = export_salary_csv(records)
    assert "2024-04" in csv_text and "Sample Corp" in csv_text
    xlsx_bytes = export_salary_excel(records, components)
    assert xlsx_bytes[:2] == b"PK"  # valid zip/xlsx header


def test_employer_pf_from_payslip_ytd_and_epf_cross_verification():
    records = [
        {"id": 1, "employer_id": 1, "employer_name": "Emp A", "pay_period": "2023-03", "payslip_month": 3, "payslip_year": 2023, "total_earnings": 100000, "total_deductions": 20000, "net_salary": 80000, "employer_contributions_total": 0},
        {"id": 2, "employer_id": 2, "employer_name": "Emp B", "pay_period": "2025-03", "payslip_month": 3, "payslip_year": 2025, "total_earnings": 100000, "total_deductions": 20000, "net_salary": 80000, "employer_contributions_total": 0},
    ]
    components = [
        {"salary_record_id": 1, "component_type": "EMPLOYER_CONTRIBUTION", "category": "employer_epf", "amount": 0, "ytd_amount": 144000},
        {"salary_record_id": 2, "component_type": "DEDUCTION", "category": "employee_epf", "amount": 15000, "ytd_amount": None},
    ]
    epf_rows = [
        {"financial_year": "2024-2025", "tx_type": "CONTRIBUTION", "ee_deposit": 15000, "er_deposit": 13750, "eps_contribution": 1250},
    ]
    # Total Comp uses ONLY payslip values (never fills from EPF passbook)
    tc = compute_total_compensation(records, components, [])
    by_fy = {r["financial_year"]: r for r in tc["by_financial_year"]}
    assert by_fy["FY 2022-23"]["employer_contributions"] == 144000.0
    assert by_fy["FY 2024-25"]["employer_contributions"] == 0.0

    # Cross-verification compares payslip EE/ER EPF against EPF passbook
    cv = {r["financial_year"]: r for r in cross_verify_salary_with_epf(records, components, epf_rows)}
    assert cv["FY 2024-25"]["status"] == "EE_MATCHED_ER_NOT_ON_PAYSLIP"
    assert cv["FY 2024-25"]["passbook_er_epf"] == 15000.0


def test_normalize_wage_month_for_epf_backfill():
    from app.salary.service import _normalize_wage_month
    from app.salary.insights import _epf_passbook_by_fy

    assert _normalize_wage_month("Apr-2024", None) == "2024-04"
    assert _normalize_wage_month("03-2025", None) == "2025-03"
    assert _normalize_wage_month(None, "2024-08-15") == "2024-08"

    # Duplicate EPF passbook entries must be deduplicated
    dup_rows = [
        {"member_id": "M1", "wage_month": "Mar-2026", "financial_year": "FY 2025-26", "transaction_date": "2026-04-01", "tx_type": "CONTRIBUTION", "ee_deposit": 28500, "er_deposit": 28500, "eps_contribution": 0},
        {"member_id": "M1", "wage_month": "Mar-2026", "financial_year": "FY 2025-26", "transaction_date": "2026-04-01", "tx_type": "CONTRIBUTION", "ee_deposit": 28500, "er_deposit": 28500, "eps_contribution": 0},
    ]
    agg = _epf_passbook_by_fy(dup_rows)
    assert agg["FY 2025-26"]["er"] == 28500.0
