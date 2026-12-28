"""Hand-checked synthetic portfolio verification across all major pages (real PostgreSQL)."""

from __future__ import annotations

import os
from pathlib import Path
import sys

from fastapi.testclient import TestClient
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "").strip()
REQUIRE_PG_TESTS = os.getenv("REQUIRE_PG_TESTS", "").strip() == "1"

if not TEST_DATABASE_URL:
    if REQUIRE_PG_TESTS:
        raise RuntimeError("REQUIRE_PG_TESTS=1 is set but TEST_DATABASE_URL is missing.")
    pytest.skip("Set TEST_DATABASE_URL to run synthetic portfolio PostgreSQL tests", allow_module_level=True)

from urllib.parse import urlparse  # noqa: E402

if (urlparse(TEST_DATABASE_URL).path or "").lstrip("/") == "wealth_recon_db":
    raise RuntimeError("Refusing to run tests against 'wealth_recon_db'.")

from app import db as db_mod  # noqa: E402
from app import fx_rates as fx_mod  # noqa: E402
from app.main import app  # noqa: E402
from tests.fixtures.synthetic_portfolio import EXPECTED, seed_synthetic_portfolio  # noqa: E402


@pytest.fixture(scope="module")
def synthetic_user():
    prev_url = db_mod.DATABASE_URL
    prev_pool = db_mod._POOL
    prev_fx = fx_mod._FX_SEEDED

    db_mod.DATABASE_URL = TEST_DATABASE_URL
    db_mod._POOL = None
    fx_mod._FX_SEEDED = True  # Fixture seeds exact deterministic USD/INR = 84.00
    fx_mod._FX_SEEDED_MODES.add("primary")

    db_mod.init_db()
    conn = db_mod.get_connection()
    try:
        conn.executescript(
            """
            TRUNCATE TABLE
                balance_sheet_items,
                allocation_targets,
                epf_passbook_entries,
                us_stock_lots,
                broker_fund_ledger,
                consolidated_transactions,
                consolidated_holdings,
                source_files,
                fx_rates,
                users
            RESTART IDENTITY CASCADE;
            """
        )
        uid = conn.execute(
            "INSERT INTO users (name, slug, email) VALUES (?, ?, ?)",
            ("Golden Fixture", "golden-fixture", "golden@example.com"),
        ).lastrowid
        seed_synthetic_portfolio(conn, uid)
        conn.commit()
    finally:
        conn.close()

    yield uid

    try:
        conn = db_mod.get_connection()
        try:
            conn.execute("TRUNCATE TABLE fx_rates")
            conn.commit()
        finally:
            conn.close()
        fx_mod.ensure_fx_rates_seeded(force=True)
        if db_mod._POOL is not None and not db_mod._POOL.closed:
            db_mod._POOL.closeall()
    finally:
        db_mod.DATABASE_URL = prev_url
        db_mod._POOL = prev_pool
        fx_mod._FX_SEEDED = prev_fx


def test_synthetic_portfolio_matches_hand_checked_page_totals(synthetic_user):
    client = TestClient(app, base_url="http://127.0.0.1")

    # 1. Overview (excludes Paytm MF)
    ov = client.get(f"/api/dashboard/summary?user_id={synthetic_user}")
    assert ov.status_code == 200
    kpis = ov.json()["kpis"]
    assert kpis["total_invested"] == EXPECTED["overview_invested_inr"]
    assert kpis["current_value"] == EXPECTED["overview_current_inr"]
    assert kpis["unrealized_pnl"] == EXPECTED["overview_pnl_inr"]
    assert kpis["groww_cash_balance"] == EXPECTED["groww_idle_cash_inr"]
    assert kpis["paytm_cash_balance"] == EXPECTED["paytm_idle_cash_inr"]

    # 2. Dividends (India + US + WHT refund)
    div = client.get(f"/api/analytics/dividends?user_id={synthetic_user}")
    assert div.status_code == 200
    ds = div.json()["summary"]
    assert ds["india_gross_inr"] == EXPECTED["div_india_gross_inr"]
    assert ds["us_gross_usd"] == EXPECTED["div_us_gross_usd"]
    assert ds["us_withholding_tax_usd"] == EXPECTED["div_us_wht_usd"]
    assert ds["us_net_usd"] == EXPECTED["div_us_net_usd"]
    assert ds["total_net_inr"] == EXPECTED["div_total_net_inr"]

    # 3. EPF
    epf = client.get(f"/api/epf/summary?user_id={synthetic_user}")
    assert epf.status_code == 200
    es = epf.json()["summary"]
    assert es["net_epf_balance"] == EXPECTED["epf_net_balance_inr"]
    assert es["total_eps_pension"] == EXPECTED["epf_eps_pension_inr"]

    # 4. US Stocks
    us = client.get(f"/api/us/portfolio?user_id={synthetic_user}")
    assert us.status_code == 200
    uss = us.json()["summary"]
    assert uss["total_invested_usd"] == EXPECTED["us_cost_usd"]
    assert uss["current_value_usd"] == EXPECTED["us_market_usd"]
    assert uss["unrealized_pnl_usd"] == EXPECTED["us_gain_usd"]
    assert uss["current_value_inr"] == EXPECTED["us_market_inr"]

    # 5. Tax simulation
    tax = client.get(f"/api/intelligence/tax-simulation?user_id={synthetic_user}")
    assert tax.status_code == 200
    ts = tax.json()["summary"]
    assert ts["india_lt_unrealized_gain_inr"] == EXPECTED["tax_india_lt_gain_inr"]
    assert ts["india_st_unrealized_gain_inr"] == EXPECTED["tax_india_st_gain_inr"]
    assert ts["estimated_tax_on_india_gains_inr"] == EXPECTED["tax_india_est_inr"]
    assert ts["us_lt_unrealized_gain_inr"] == EXPECTED["tax_us_lt_gain_inr"]
    assert ts["us_st_unrealized_gain_inr"] == EXPECTED["tax_us_st_gain_inr"]
    assert ts["estimated_tax_on_us_gains_inr"] == EXPECTED["tax_us_est_inr"]

    # 6. Balance Sheet
    bs = client.get(f"/api/balance-sheet/summary?user_id={synthetic_user}")
    assert bs.status_code == 200
    bt = bs.json()["totals"]
    assert bt["balance_sheet_assets_inr"] == EXPECTED["bs_non_market_assets_inr"]
    assert bt["total_liabilities_inr"] == EXPECTED["bs_liabilities_inr"]
    assert bt["insurance_coverage_inr"] == EXPECTED["bs_insurance_coverage_inr"]
    assert bt["gross_assets_inr"] == EXPECTED["bs_gross_assets_inr"]
    assert bt["net_worth_inr"] == EXPECTED["bs_net_worth_inr"]

    # 7. Rebalancing (includes Paytm MF)
    reb = client.get(f"/api/intelligence/rebalance?user_id={synthetic_user}")
    assert reb.status_code == 200
    buckets = {row["bucket"]: row["current_value_inr"] for row in reb.json()["allocations"]}
    assert buckets["Indian Equity"] == EXPECTED["rebalance_indian_equity_inr"]
    assert buckets["US Equity"] == EXPECTED["rebalance_us_equity_inr"]
    assert buckets["Debt & Retirement"] == EXPECTED["rebalance_debt_retirement_inr"]
    assert buckets["Gold"] == EXPECTED["rebalance_gold_inr"]
    assert buckets["Real Estate & Other"] == EXPECTED["rebalance_real_estate_other_inr"]


def _fetch_cross_page_gross_assets(user_id: int) -> dict[str, float]:
    client = TestClient(app, base_url="http://127.0.0.1")
    ov = client.get(f"/api/dashboard/summary?user_id={user_id}").json()["kpis"]
    us = client.get(f"/api/us/portfolio?user_id={user_id}").json()["summary"]
    epf = client.get(f"/api/epf/summary?user_id={user_id}").json()["summary"]
    bs = client.get(f"/api/balance-sheet/summary?user_id={user_id}").json()["totals"]
    reb = client.get(f"/api/intelligence/rebalance?user_id={user_id}").json()
    stress = client.post(
        f"/api/forecasting/stress-test?user_id={user_id}",
        json={
            "equity_shock_pct": 0.0,
            "us_fx_shock_pct": 0.0,
            "debt_shock_pct": 0.0,
            "gold_shock_pct": 0.0,
            "concentrated_shock_pct": 0.0,
        },
    ).json()["summary"]

    overview_composed_gross = (
        ov["current_value"]
        + us["current_value_inr"]
        + epf["net_epf_balance"]
        + bs["balance_sheet_assets_inr"]
    )
    rebalance_gross = round(sum(r["current_value_inr"] for r in reb["allocations"]), 2)
    return {
        "overview_composed": round(overview_composed_gross, 2),
        "balance_sheet": round(bs["gross_assets_inr"], 2),
        "rebalance": rebalance_gross,
        "stress_test": round(stress["pre_shock_total_inr"], 2),
    }


def test_cross_page_c9_gap_is_exact_paytm_mf_amount(synthetic_user):
    totals = _fetch_cross_page_gross_assets(synthetic_user)
    assert totals["overview_composed"] == totals["balance_sheet"]
    assert totals["rebalance"] == totals["stress_test"]
    assert round(totals["rebalance"] - totals["balance_sheet"], 2) == EXPECTED["paytm_mf_gap_inr"]
    assert round(totals["stress_test"] - totals["overview_composed"], 2) == EXPECTED["paytm_mf_gap_inr"]


@pytest.mark.xfail(
    strict=True,
    reason="Known C9 / 5.1 #15 gap: Overview and Balance Sheet omit Paytm_PDF Mutual Fund (60,000 INR)",
)
def test_all_pages_report_identical_gross_assets(synthetic_user):
    totals = _fetch_cross_page_gross_assets(synthetic_user)
    assert len(set(totals.values())) == 1, f"Cross-page gross asset mismatch: {totals}"
