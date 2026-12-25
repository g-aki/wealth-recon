"""Unit tests for Composable Forecasting, Retirement/FIRE Simulation & Stress Testing."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.forecasting import simulate_stress_test, simulate_wealth_forecast  # noqa: E402


def test_simulate_wealth_forecast_fire_and_inflation():
    res = simulate_wealth_forecast(
        starting_corpus_inr=5000000.0,
        monthly_contribution_inr=100000.0,
        annual_step_up_pct=5.0,
        expected_return_pct=12.0,
        inflation_pct=6.0,
        current_age=35,
        retirement_age=50,
        life_expectancy=80,
        current_annual_expenses_inr=1200000.0,
        safe_withdrawal_rate_pct=4.0,
    )
    assert res["summary"]["fire_target_today_inr"] == 30000000.0
    assert res["summary"]["projected_fire_age"] is not None
    assert res["summary"]["corpus_at_retirement_real_inr"] < res["summary"]["corpus_at_retirement_nominal_inr"]
    assert res["series"][0]["age"] == 35
    assert res["series"][-1]["age"] == 80


def test_simulate_stress_test_equity_and_fx():
    buckets = {
        "Indian Equity": 1000000.0,
        "US Equity": 1000000.0,
        "Debt & Retirement": 500000.0,
        "Gold": 100000.0,
    }
    res = simulate_stress_test(
        buckets,
        equity_shock_pct=-20.0,
        us_fx_shock_pct=-10.0,
        debt_shock_pct=0.0,
        gold_shock_pct=10.0,
    )
    assert res["summary"]["pre_shock_total_inr"] == 2600000.0
    # Indian Equity: -200k; US Equity: (0.8 * 0.9 - 1) = -280k; Debt: 0; Gold: +10k => net -470k
    assert res["summary"]["total_impact_inr"] == -470000.0
    assert res["summary"]["post_shock_total_inr"] == 2130000.0


def test_simulate_stress_test_concentrated_stock():
    buckets = {"US Equity": 1000000.0}
    res = simulate_stress_test(
        buckets,
        equity_shock_pct=0.0,
        us_fx_shock_pct=0.0,
        concentrated_symbol_value_inr=500000.0,
        concentrated_symbol_shock_pct=-40.0,
        concentrated_symbol_name="AVGO",
    )
    assert res["summary"]["total_impact_inr"] == -200000.0
    assert res["summary"]["post_shock_total_inr"] == 800000.0
