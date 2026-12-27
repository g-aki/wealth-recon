"""Phase 4 unit tests: Historical Net Worth series reconstruction & ACTUAL snapshot precedence."""

from datetime import date
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.wealth_history import build_monthly_net_worth_series  # noqa: E402


def test_build_monthly_net_worth_series_actual_vs_reconstructed():
    res = build_monthly_net_worth_series(
        actual_snapshots=[
            {
                "snapshot_date": "2026-11-30",
                "gross_assets": 5000000.0,
                "total_liabilities": 1000000.0,
                "net_worth": 4000000.0,
            }
        ],
        in_txs=[
            {"execution_date": "2026-10-05", "transaction_type": "BUY", "gross_amount": 100000.0},
        ],
        us_lots=[],
        epf_entries=[],
        bs_items=[],
        current_totals={
            "gross_assets_inr": 5200000.0,
            "total_liabilities_inr": 900000.0,
            "net_worth_inr": 4300000.0,
        },
        usd_inr_rate=85.0,
        months=3,
        as_of=date(2026, 12, 15),
    )

    series = res["series"]
    assert len(series) == 3
    # 2026-10 reconstructed from BUY 100,000
    assert series[0]["month"] == "2026-10"
    assert series[0]["provenance"] == "RECONSTRUCTED"
    assert series[0]["net_worth_inr"] == 100000.0
    assert series[0]["india_investments_inr"] == 100000.0
    assert series[0]["mom_change_inr"] is None

    # 2026-11 uses ACTUAL snapshot
    assert series[1]["month"] == "2026-11"
    assert series[1]["provenance"] == "ACTUAL"
    assert series[1]["net_worth_inr"] == 4000000.0
    assert series[1]["mom_change_inr"] == 3900000.0

    # 2026-12 uses current ACTUAL totals
    assert series[2]["month"] == "2026-12"
    assert series[2]["provenance"] == "ACTUAL"
    assert series[2]["net_worth_inr"] == 4300000.0
    assert res["summary"]["mom_change_inr"] == 300000.0
    assert res["summary"]["peak_month"] == "2026-12"
    assert res["summary"]["peak_net_worth_inr"] == 4300000.0


def test_build_monthly_net_worth_custom_fy_range():
    res = build_monthly_net_worth_series(
        actual_snapshots=[],
        in_txs=[],
        us_lots=[],
        epf_entries=[],
        bs_items=[],
        current_totals={"gross_assets_inr": 100.0, "total_liabilities_inr": 0.0, "net_worth_inr": 100.0},
        as_of=date(2026, 12, 15),
        start_date="2025-04-01",
        end_date="2026-03-31",
    )
    assert len(res["series"]) == 12
    assert res["series"][0]["month"] == "2025-04"
    assert res["series"][-1]["month"] == "2026-03"
