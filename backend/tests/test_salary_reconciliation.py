"""Phase 9 tests: Salary vs bank credit reconciliation."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.salary.reconciliation import reconcile_salary_with_bank  # noqa: E402
from app.salary.rsu_reconciliation import reconcile_salary_rsu_with_us_stocks  # noqa: E402


def test_salary_bank_reconciliation_statuses():
    salary_records = [
        {"id": 1, "employer_name": "Sample Corp", "pay_period": "2025-01", "payslip_month": 1, "payslip_year": 2025, "net_salary": 95000.0},
        {"id": 2, "employer_name": "Sample Corp", "pay_period": "2025-02", "payslip_month": 2, "payslip_year": 2025, "net_salary": 95000.0},
        {"id": 3, "employer_name": "Sample Corp", "pay_period": "2025-03", "payslip_month": 3, "payslip_year": 2025, "net_salary": 98000.0},
        {"id": 4, "employer_name": "Sample Corp", "pay_period": "2025-04", "payslip_month": 4, "payslip_year": 2025, "net_salary": 98000.0},
    ]
    bank_tx = [
        # Exact match on month-end
        {"id": 101, "bank_name": "SAMPLE BANK", "transaction_date": "2025-01-31", "narration": "NEFT CR SAMPLE CORP SALARY", "credit": 95000.0},
        # Credited on 2nd of next month -> MATCHED_WITH_TIMING_DIFF
        {"id": 102, "bank_name": "SAMPLE BANK", "transaction_date": "2025-03-02", "narration": "NEFT CR SAMPLE CORP SALARY", "credit": 95000.0},
        # Amount mismatch
        {"id": 103, "bank_name": "SAMPLE BANK", "transaction_date": "2025-03-31", "narration": "SAMPLE CORP PAYROLL", "credit": 92000.0},
        # Unmatched salary credit (no May payslip)
        {"id": 104, "bank_name": "SAMPLE BANK", "transaction_date": "2025-05-31", "narration": "SALARY CREDIT SAMPLE CORP", "credit": 98000.0},
    ]

    res = reconcile_salary_with_bank(salary_records, bank_tx)
    by_id = {row["salary_record_id"]: row for row in res["items"]}

    assert by_id[1]["status"] == "MATCHED"
    assert by_id[2]["status"] == "MATCHED_WITH_TIMING_DIFF"
    assert by_id[3]["status"] == "AMOUNT_MISMATCH"
    assert by_id[3]["amount_diff"] == -6000.0
    assert by_id[4]["status"] == "MISSING_BANK_CREDIT"

    assert res["summary"]["unmatched_salary_credits"] == 1
    assert res["unmatched_credits"][0]["bank_tx_id"] == 104


def test_rsu_payslip_vs_us_stock_lots_reconciliation():
    records = [
        {"id": 1, "employer_name": "Emp", "pay_period": "2025-06", "payslip_month": 6, "payslip_year": 2025},
        {"id": 2, "employer_name": "Emp", "pay_period": "2025-09", "payslip_month": 9, "payslip_year": 2025},
        {"id": 3, "employer_name": "Emp", "pay_period": "2025-12", "payslip_month": 12, "payslip_year": 2025},
    ]
    components = [
        {"salary_record_id": 1, "component_type": "STATUTORY_SUMMARY", "category": "rsu_perquisite_value", "amount": 850000.0},
        {"salary_record_id": 2, "component_type": "STATUTORY_SUMMARY", "category": "rsu_perquisite_value", "amount": 1000000.0},
        {"salary_record_id": 2, "component_type": "STATUTORY_SUMMARY", "category": "rsu_withholding_tax", "amount": 350000.0},
        {"salary_record_id": 3, "component_type": "STATUTORY_SUMMARY", "category": "rsu_perquisite_value", "amount": 500000.0},
    ]
    us_lots = [
        # 2025-06: $10,000 * 85 = 850,000 -> MATCHED
        {"symbol": "AVGO", "share_source": "RSU", "acquired_date": "2025-06-15", "quantity": 50, "cost_basis": 10000.0},
        # 2025-09: net shares held after 350k sell-to-cover tax -> 650k -> SELL_TO_COVER_VARIANCE
        {"symbol": "AVGO", "share_source": "RSU", "acquired_date": "2025-09-15", "quantity": 35, "cost_basis": 7647.06},
    ]
    res = reconcile_salary_rsu_with_us_stocks(records, components, us_lots, fx_resolver=None, default_usd_inr=85.0)
    by_per = {r["pay_period"]: r for r in res["items"]}
    assert by_per["2025-06"]["status"] == "MATCHED"
    assert by_per["2025-09"]["status"] == "SELL_TO_COVER_VARIANCE"
    assert by_per["2025-12"]["status"] == "PAYSLIP_ONLY"
