"""Unit tests for Tier 2 P0 fixes: FX warnings, shared corporate-action FIFO, fund classifier, and dated tax rules."""

from datetime import date
from decimal import Decimal
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.fifo_engine import run_fifo_with_corporate_actions  # noqa: E402
from app.fund_classifier import (  # noqa: E402
    classify_indian_instrument,
    classify_tax_asset_type,
    rebalance_bucket_allocations,
)
from app.fx_rates import FxRateResolver, FxWarningCollector  # noqa: E402
from app.tax_rules import (  # noqa: E402
    apply_s112a_grandfathering,
    classify_term_and_rate,
    compute_espp_tax_cost_basis,
    rule115_fx_date,
)


def test_fx_warning_collector_and_rule115():
    col = FxWarningCollector()
    col.record("US lot", date(2025, 1, 10), Decimal("85.50"), "2025-01-10", "EXACT")
    col.record("US lot", date(2025, 1, 12), Decimal("85.50"), "2025-01-10", "NEAREST_PRIOR")
    assert col.to_dict()["has_warnings"] is False

    col.record("US lot A", date(2020, 1, 1), Decimal("72.00"), "2020-01-10", "NEAREST_FUTURE")
    # Duplicate status/target/matched key is deduplicated
    col.record("US lot B", date(2020, 1, 1), Decimal("72.00"), "2020-01-10", "NEAREST_FUTURE")
    col.record("Dividend", date(2025, 2, 1), Decimal("85.00"), None, "DEFAULT_FALLBACK")
    out = col.to_dict()
    assert out["has_warnings"] is True
    assert out["count"] == 2
    assert out["nearest_future_count"] == 1
    assert out["default_fallback_count"] == 1

    resolver = FxRateResolver(
        [
            {"rate_date": "2026-06-28", "tt_buy": "83.40", "tt_sell": "84.00"},
            {"rate_date": "2026-07-15", "tt_buy": "83.90", "tt_sell": "84.50"},
        ]
    )
    rate, matched_dt, status, r115_dt = resolver.resolve_rule115(date(2026, 7, 15))
    assert r115_dt == "2026-06-30"
    assert matched_dt == "2026-06-28"
    assert status == "NEAREST_PRIOR"
    assert rate == Decimal("83.40")


def test_shared_fifo_split_and_bonus_preserves_cost_and_dates():
    txs = [
        {
            "id": 1,
            "isin": "INE000000001",
            "symbol": "SPLITCO",
            "instrument_name": "Split Co",
            "execution_date": "2023-01-10",
            "transaction_type": "BUY",
            "quantity": "10",
            "unit_price": "1000",
            "gross_amount": "10000",
            "order_status": "Executed",
            "fmv_2018_01_31": "500",
        },
        {
            "id": 2,
            "isin": "INE000000001",
            "symbol": "SPLITCO",
            "instrument_name": "Split Co",
            "execution_date": "2024-06-01",
            "transaction_type": "SELL",
            "quantity": "25",
            "unit_price": "250",
            "gross_amount": "6250",
            "order_status": "Executed",
        },
    ]
    actions = [
        # Approved 5:1 split on 2024-01-15 -> 10 shares @ 1000 become 50 shares @ 200 (fmv 500 -> 100)
        {
            "isin": "INE000000001",
            "action_type": "SPLIT",
            "ex_date": "2024-01-15",
            "ratio_numerator": 5,
            "ratio_denominator": 1,
            "status": "APPROVED",
        },
        # Pending action must be ignored
        {
            "isin": "INE000000001",
            "action_type": "SPLIT",
            "ex_date": "2024-02-01",
            "ratio_numerator": 10,
            "ratio_denominator": 1,
            "status": "PENDING_APPROVAL",
        },
        # Approved 1:1 bonus on 2024-03-01 -> adds 50 bonus shares @ 0 cost dated 2024-03-01
        {
            "isin": "INE000000001",
            "action_type": "BONUS",
            "ex_date": "2024-03-01",
            "ratio_numerator": 1,
            "ratio_denominator": 1,
            "status": "APPROVED",
        },
    ]

    rem, realized, unmatched = run_fifo_with_corporate_actions(
        txs, actions, key_fn=lambda t: t["isin"]
    )
    assert len(unmatched) == 0
    assert len(realized) == 1
    ev = realized[0]
    assert ev.qty == Decimal("25")
    assert ev.buy_unit_cost == Decimal("200")
    assert ev.buy_date == "2023-01-10"
    assert ev.fmv_2018_01_31 == Decimal("100")

    leftover = list(rem["INE000000001"])
    assert len(leftover) == 2
    assert leftover[0].qty == Decimal("25")
    assert leftover[0].buy_date == "2023-01-10"
    assert leftover[1].qty == Decimal("50")
    assert leftover[1].unit_cost == Decimal("0")
    assert leftover[1].buy_date == "2024-03-01"
    assert leftover[1].is_bonus is True


def test_fund_classifier_and_rebalance_buckets():
    assert classify_indian_instrument("Mutual Fund", "Parag Parikh Flexi Cap Direct Growth") == "EQUITY"
    assert classify_indian_instrument("Mutual Fund", "HDFC Corporate Bond Fund Direct Growth") == "DEBT"
    assert classify_indian_instrument("Mutual Fund", "ICICI Prudential Liquid Fund") == "DEBT"
    assert classify_indian_instrument("ETF", "Nippon India ETF Gold BeES") == "GOLD"
    assert classify_indian_instrument("Mutual Fund", "HDFC Balanced Advantage Fund") == "HYBRID"
    assert classify_indian_instrument("Bond", "7.18% GOI 2033") == "DEBT"

    assert classify_tax_asset_type("Mutual Fund", "HDFC Liquid Fund") == "IN_DEBT_MF"
    assert classify_tax_asset_type("Mutual Fund", "SBI Conservative Hybrid Fund") == "IN_DEBT_MF"
    assert classify_tax_asset_type("Mutual Fund", "Kotak Arbitrage Fund") == "IN_EQUITY_MF"
    assert classify_tax_asset_type("ETF", "Nippon India ETF Gold BeES") == "IN_GOLD_ETF"
    assert classify_tax_asset_type("Bond", "NCD Series A", is_listed=False) == "IN_UNLISTED_BOND"

    for h in (
        {"asset_class": "Equity", "instrument_name": "INFY"},
        {"asset_class": "Mutual Fund", "instrument_name": "HDFC Corporate Bond Fund"},
        {"asset_class": "ETF", "instrument_name": "Gold BeES"},
        {"asset_class": "Mutual Fund", "instrument_name": "HDFC Balanced Advantage Fund"},
        {"asset_class": "Mutual Fund", "instrument_name": "SBI Conservative Hybrid Fund"},
    ):
        allocs = rebalance_bucket_allocations(h)
        assert abs(sum(w for _, w in allocs) - 1.0) < 1e-9


def test_dated_capital_gains_rules_c8():
    # Debt MF bought >= 1 Apr 2023 is ALWAYS STCG (s.50AA) even held > 3 years
    r_s50 = classify_term_and_rate("IN_DEBT_MF", date(2023, 4, 1), date(2026, 12, 1))
    assert r_s50["term"] == "STCG"
    assert r_s50["rule_id"] == "IN_DEBT_MF_S50AA"

    # Legacy debt MF bought < 1 Apr 2023 sold post 23 Jul 2024: > 24m LTCG @ 12.5%
    r_leg = classify_term_and_rate("IN_DEBT_MF", date(2022, 1, 1), date(2025, 6, 1))
    assert r_leg["term"] == "LTCG"
    assert r_leg["rate_pct"] == 12.5

    # Listed bond > 12 months: LTCG @ 10% pre-Jul 2024, 12.5% post-Jul 2024
    assert classify_term_and_rate("IN_LISTED_BOND", date(2023, 1, 1), date(2024, 6, 1))["term"] == "LTCG"
    assert classify_term_and_rate("IN_LISTED_BOND", date(2023, 1, 1), date(2024, 6, 1))["rate_pct"] == 10.0
    assert classify_term_and_rate("IN_LISTED_BOND", date(2023, 1, 1), date(2024, 8, 1))["rate_pct"] == 12.5

    # Unlisted bond sold >= 23 Jul 2024: ALWAYS STCG (s.50AA)
    assert classify_term_and_rate("IN_UNLISTED_BOND", date(2020, 1, 1), date(2024, 7, 23))["term"] == "STCG"
    assert classify_term_and_rate("IN_UNLISTED_BOND", date(2020, 1, 1), date(2024, 7, 22))["term"] == "LTCG"

    # Equity 23 Jul 2024 split
    eq_pre = classify_term_and_rate("IN_LISTED_EQUITY", date(2024, 1, 1), date(2024, 7, 22))
    eq_post = classify_term_and_rate("IN_LISTED_EQUITY", date(2024, 1, 1), date(2024, 7, 23))
    assert (eq_pre["rate_pct"], eq_pre["s112a_exemption_inr"]) == (15.0, 100000.0)
    assert (eq_post["rate_pct"], eq_post["s112a_exemption_inr"]) == (20.0, 125000.0)
    eq_lt_post = classify_term_and_rate("IN_LISTED_EQUITY", date(2022, 1, 1), date(2024, 7, 23))
    assert eq_lt_post["term"] == "LTCG"
    assert eq_lt_post["rate_pct"] == 12.5

    # Gold ETF post 1 Apr 2025 vs transitional s.50AA
    assert classify_term_and_rate("IN_GOLD_ETF", date(2024, 1, 1), date(2024, 12, 1))["term"] == "STCG"
    assert classify_term_and_rate("IN_GOLD_ETF", date(2024, 1, 1), date(2025, 5, 1))["term"] == "LTCG"
    assert classify_term_and_rate("IN_GOLD_ETF", date(2024, 1, 1), date(2025, 5, 1))["rate_pct"] == 12.5

    # s.112A grandfathering
    cost, applied, missing = apply_s112a_grandfathering(
        Decimal("100"), Decimal("250"), Decimal("300"), date(2017, 6, 1), "IN_LISTED_EQUITY"
    )
    assert (cost, applied, missing) == (Decimal("250"), True, False)
    # Capped at sale price if sale < FMV
    cost2, applied2, _ = apply_s112a_grandfathering(
        Decimal("100"), Decimal("250"), Decimal("200"), date(2017, 6, 1), "IN_LISTED_EQUITY"
    )
    assert (cost2, applied2) == (Decimal("200"), True)
    # Missing FMV flagged
    cost3, applied3, missing3 = apply_s112a_grandfathering(
        Decimal("100"), None, Decimal("300"), date(2017, 6, 1), "IN_LISTED_EQUITY"
    )
    assert (cost3, applied3, missing3) == (Decimal("100"), False, True)

    # Rule 115 FX date
    assert rule115_fx_date(date(2026, 7, 15)) == date(2026, 6, 30)
    assert rule115_fx_date(date(2026, 1, 10)) == date(2025, 12, 31)

    # ESPP cost basis step-up to FMV taxed as perquisite
    assert compute_espp_tax_cost_basis(Decimal("85"), Decimal("100"), True) == Decimal("100")
    assert compute_espp_tax_cost_basis(Decimal("85"), Decimal("100"), False) == Decimal("85")
