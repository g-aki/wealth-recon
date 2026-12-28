"""Phase 3 unit tests: Balance Sheet Net Worth, Insurance Separation, Dividends & Stock Comp."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.balance_sheet import compute_balance_sheet_totals, get_registry_metadata  # noqa: E402
from app.fx_rates import FxRateResolver  # noqa: E402
from app.income_analytics import compute_dividend_summary, compute_stock_comp_summary  # noqa: E402


def test_balance_sheet_registry_covers_required_categories():
    cats = {item["category"] for item in get_registry_metadata()}
    assert {"FIXED_INCOME", "RETIREMENT", "LIABILITY", "INSURANCE", "REAL_ESTATE", "GOLD"}.issubset(cats)


def test_net_worth_and_insurance_separation():
    items = [
        {"category": "FIXED_INCOME", "sub_type": "BANK_FD", "current_value": 500000, "ownership_pct": 100},
        {"category": "REAL_ESTATE", "sub_type": "REAL_ESTATE", "current_value": 10000000, "ownership_pct": 50},
        {"category": "LIABILITY", "sub_type": "HOME_LOAN", "outstanding_balance": 4000000, "ownership_pct": 50},
        {"category": "INSURANCE", "sub_type": "TERM_INSURANCE", "coverage_amount": 20000000, "current_value": 0},
        {"category": "INSURANCE", "sub_type": "ULIP", "coverage_amount": 1000000, "current_value": 250000, "ownership_pct": 100},
    ]
    totals = compute_balance_sheet_totals(items, market_gross_assets_inr=1000000)
    # Balance sheet assets = 500k (FD) + 5M (50% RE) + 250k (ULIP surrender) = 5,750,000
    assert totals["balance_sheet_assets_inr"] == 5750000.0
    assert totals["gross_assets_inr"] == 6750000.0
    # Liabilities = 50% of 4M = 2,000,000
    assert totals["total_liabilities_inr"] == 2000000.0
    assert totals["net_worth_inr"] == 4750000.0
    # Protection coverage tracked separately
    assert totals["insurance_coverage_inr"] == 21000000.0


def test_compute_dividend_summary_india_and_us():
    txs = [
        {
            "market": "IN",
            "currency": "INR",
            "instrument_name": "ITC",
            "transaction_type": "DIVIDEND",
            "gross_amount": 1500.0,
            "execution_date": "2025-07-10",
            "source_system": "Bank",
        },
        {
            "market": "US",
            "currency": "USD",
            "instrument_name": "AVGO",
            "transaction_type": "DIVIDEND",
            "gross_amount": 100.0,
            "execution_date": "2025-06-15",
            "source_system": "US_Fidelity",
        },
        {
            "market": "US",
            "currency": "USD",
            "instrument_name": "AVGO",
            "transaction_type": "TAX_WITHHOLDING",
            "gross_amount": 25.0,
            "execution_date": "2025-06-15",
            "source_system": "US_Fidelity",
        },
    ]
    res = compute_dividend_summary(txs, fx_resolver=None)
    assert res["summary"]["india_gross_inr"] == 1500.0
    assert res["summary"]["us_gross_usd"] == 100.0
    assert res["summary"]["us_withholding_tax_usd"] == 25.0
    assert res["summary"]["us_net_usd"] == 75.0
    # 1500 + 75 * 85 = 7875.0
    assert res["summary"]["total_net_inr"] == 7875.0


def test_compute_dividend_summary_real_fx_resolver_and_refund_sign():
    resolver = FxRateResolver(
        [
            {"rate_date": "2025-06-15", "tt_buy": 83.50, "tt_sell": 84.50},
            {"rate_date": "2025-06-20", "tt_buy": 86.25, "tt_sell": 87.25},
        ]
    )
    txs = [
        {
            "market": "US",
            "currency": "USD",
            "instrument_name": "ACME",
            "transaction_type": "DIVIDEND",
            "gross_amount": "100.00",
            "execution_date": "2025-06-15",
            "source_system": "US_Fidelity",
        },
        {
            "market": "US",
            "currency": "USD",
            "instrument_name": "ACME",
            "transaction_type": "TAX_WITHHOLDING",
            "gross_amount": "25.00",
            "execution_date": "2025-06-15",
            "source_system": "US_Fidelity",
        },
        {
            # Negative TAX_WITHHOLDING represents a refund/adjustment
            "market": "US",
            "currency": "USD",
            "instrument_name": "ACME",
            "transaction_type": "TAX_WITHHOLDING",
            "gross_amount": "-5.00",
            "execution_date": "2025-06-20",
            "source_system": "US_Fidelity",
        },
    ]
    res = compute_dividend_summary(txs, fx_resolver=resolver)
    assert res["summary"]["us_gross_usd"] == 100.0
    assert res["summary"]["us_withholding_tax_usd"] == 20.0
    assert res["summary"]["us_net_usd"] == 80.0
    # 100 * 83.50 - 25 * 83.50 + 5 * 86.25 = 8350 - 2087.50 + 431.25 = 6693.75
    assert res["summary"]["total_net_inr"] == 6693.75
    assert res["events"][0]["fx_rate"] == 83.5
    assert res["events"][2]["amount_native"] == -5.0
    assert res["events"][2]["fx_rate"] == 86.25
    assert res["events"][2]["amount_inr"] == -431.25
    assert res["by_financial_year"][0]["tax_withheld_inr"] == 1656.25
    assert res["by_financial_year"][0]["net_inr"] == 6693.75


def test_compute_dividend_summary_preserves_negative_dividend_reversal():
    resolver = FxRateResolver([{"rate_date": "2025-06-15", "tt_buy": 84.00, "tt_sell": 85.00}])
    txs = [
        {
            "market": "US",
            "currency": "USD",
            "instrument_name": "ACME",
            "transaction_type": "DIVIDEND",
            "gross_amount": 50.0,
            "execution_date": "2025-06-15",
            "source_system": "US_Fidelity",
        },
        {
            "market": "US",
            "currency": "USD",
            "instrument_name": "ACME",
            "transaction_type": "DIVIDEND",
            "gross_amount": -10.0,
            "execution_date": "2025-06-15",
            "source_system": "US_Fidelity",
        },
    ]
    res = compute_dividend_summary(txs, fx_resolver=resolver)
    assert res["summary"]["us_gross_usd"] == 40.0
    assert res["summary"]["us_net_usd"] == 40.0
    assert res["summary"]["total_net_inr"] == 3360.0


def test_compute_stock_comp_summary():
    lots = [
        {
            "symbol": "AVGO",
            "share_source": "RS",
            "acquired_date": "2025-06-15",
            "quantity": 10,
            "cost_basis": 1500.0,
            "market_value": 2200.0,
            "gain_loss": 700.0,
        },
        {
            "symbol": "MSFT",
            "share_source": "DO",
            "acquired_date": "2025-08-15",
            "quantity": 2,
            "cost_basis": 500.0,
            "market_value": 700.0,
            "gain_loss": 200.0,
        },
        {
            "symbol": "AVGO",
            "share_source": "ESPP",
            "acquired_date": "2025-11-30",
            "quantity": 5,
            "cost_basis": 800.0,
            "market_value": 1100.0,
            "gain_loss": 300.0,
        },
    ]
    res = compute_stock_comp_summary(lots)
    assert res["summary"]["rsu_lots_count"] == 2
    assert res["summary"]["espp_lots_count"] == 1
    assert res["summary"]["total_comp_market_value_usd"] == 4000.0
    assert res["summary"]["total_comp_unrealized_gain_usd"] == 1200.0
