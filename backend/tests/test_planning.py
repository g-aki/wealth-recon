"""Phase 6 unit tests: Goal projections (Conservative/Base/Optimistic) & inflation adjustment."""

from datetime import date
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.planning import compute_goal_projection  # noqa: E402


def test_compute_goal_projection_scenarios_and_shortfall():
    goal = {
        "id": 1,
        "name": "Child Education",
        "target_amount": 1000000.0,
        "target_date": "2030-12-25",
        "allocated_corpus": 200000.0,
        "monthly_contribution": 10000.0,
        "annual_step_up_pct": 0.0,
        "expected_return_pct": 12.0,
        "inflation_pct": 6.0,
    }
    res = compute_goal_projection(goal, ref=date(2026, 12, 25))
    assert res["months_remaining"] == 48
    # Inflation-adjusted target = 10L * (1.06^4) ≈ 1,262,476.96
    assert 1262000 <= res["inflation_adjusted_target"] <= 1263000
    assert res["projected_conservative"] < res["projected_base"] < res["projected_optimistic"]
    assert res["shortfall_base"] > 0
    assert res["additional_monthly_sip_needed"] > 0
