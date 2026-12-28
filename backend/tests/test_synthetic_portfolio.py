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

    # 1. Overview (unified via load_current_holdings — includes Paytm MF)
    ov = client.get(f"/api/dashboard/summary?user_id={synthetic_user}")
    assert ov.status_code == 200
    kpis = ov.json()["kpis"]
    assert kpis["total_invested"] == EXPECTED["overview_invested_inr"]
    assert kpis["current_value"] == EXPECTED["overview_current_inr"]
    assert kpis["unrealized_pnl"] == EXPECTED["overview_pnl_inr"]
    assert kpis["groww_cash_balance"] == EXPECTED["groww_idle_cash_inr"]
    assert kpis["paytm_cash_balance"] == EXPECTED["paytm_idle_cash_inr"]
    assert kpis["paytm_external_count"] == 1
    assert kpis["paytm_external_invested"] == 40000.0
    assert kpis["paytm_stocks_count"] == 1
    assert kpis["paytm_stocks_invested"] == 50000.0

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


def test_cross_page_c9_gap_is_resolved(synthetic_user):
    totals = _fetch_cross_page_gross_assets(synthetic_user)
    assert totals["overview_composed"] == totals["balance_sheet"]
    assert totals["rebalance"] == totals["stress_test"]
    assert round(totals["rebalance"] - totals["balance_sheet"], 2) == 0.0
    assert round(totals["stress_test"] - totals["overview_composed"], 2) == 0.0


def test_all_pages_report_identical_gross_assets(synthetic_user):
    totals = _fetch_cross_page_gross_assets(synthetic_user)
    assert len(set(totals.values())) == 1, f"Cross-page gross asset mismatch: {totals}"
    assert totals["balance_sheet"] == EXPECTED["bs_gross_assets_inr"]


def test_b1_to_b6_and_demo_seed_consistency(synthetic_user):
    from datetime import date, timedelta

    client = TestClient(app, base_url="http://127.0.0.1")
    expected_lt_buy = (date.today() - timedelta(days=500)).isoformat()

    # B1 & B5: /api/holdings?source_system=All preserves raw per-source rows for broker/RTA/CAS tabs
    # while marking canonical deduplicated rows with is_current_holding=True.
    hl_all_raw = client.get(f"/api/holdings?user_id={synthetic_user}&source_system=All")
    assert hl_all_raw.status_code == 200
    raw_items = hl_all_raw.json()["items"]
    assert {r["source_system"] for r in raw_items} == {"Groww", "Zerodha", "Paytm_PDF", "CAMS_PDF", "CDSL_CAS"}
    canonical_from_raw = [r for r in raw_items if r["is_current_holding"]]
    assert len(canonical_from_raw) == 4
    assert sum(float(r["current_value"]) for r in canonical_from_raw) == EXPECTED["india_all_current_inr"]
    assert {r["source_system"] for r in canonical_from_raw} == {"Groww", "Zerodha", "Paytm_PDF"}
    # Explicit deduplicated=true returns only canonical rows
    hl_dedup = client.get(f"/api/holdings?user_id={synthetic_user}&source_system=All&deduplicated=true")
    assert hl_dedup.status_code == 200
    items = hl_dedup.json()["items"]
    assert len(items) == 4
    assert sum(float(r["current_value"]) for r in items) == EXPECTED["india_all_current_inr"]
    assert {r["source_system"] for r in items} == {"Groww", "Zerodha", "Paytm_PDF"}
    # Explicit source_system filters still return raw per-source rows (incl. Paytm MF, CAMS, CDSL CAS)
    hl_paytm = client.get(f"/api/holdings?user_id={synthetic_user}&source_system=Paytm_PDF").json()["items"]
    assert {r["asset_class"] for r in hl_paytm} == {"Equity", "Mutual Fund"}
    hl_cas = client.get(f"/api/holdings?user_id={synthetic_user}&source_system=CDSL_CAS").json()["items"]
    assert len(hl_cas) == 2
    assert all(r["is_current_holding"] is False for r in hl_cas)

    # B2: Tax simulation is internally consistent (classified + unclassified + US losses == total)
    ts = client.get(f"/api/intelligence/tax-simulation?user_id={synthetic_user}").json()["summary"]
    parts = (
        ts["india_lt_unrealized_gain_inr"]
        + ts["india_st_unrealized_gain_inr"]
        + ts["india_unclassified_unrealized_pnl_inr"]
        + ts["us_lt_unrealized_gain_inr"]
        + ts["us_st_unrealized_gain_inr"]
        + ts["us_unrealized_loss_inr"]
    )
    assert round(parts, 2) == ts["total_unrealized_pnl_inr"]

    # B3: Wealth attribution components reconcile exactly to gross_assets_inr (dividends in memo_items)
    attr = client.get(f"/api/analytics/attribution?user_id={synthetic_user}").json()
    assert attr["gross_assets_inr"] == EXPECTED["bs_gross_assets_inr"]
    assert attr["components_total_inr"] == attr["gross_assets_inr"]
    assert round(sum(c["amount_inr"] for c in attr["components"]), 2) == attr["gross_assets_inr"]
    assert attr["net_dividends_inr"] == EXPECTED["div_total_net_inr"]
    assert attr["memo_items"][0]["amount_inr"] == EXPECTED["div_total_net_inr"]

    # B1, B4, B6 & D1: XIRR includes Paytm MF, skips DIVIDEND for first_buy_date, realistic ledger XIRR
    xirr = client.get(f"/api/analytics/xirr?user_id={synthetic_user}").json()
    assert xirr["portfolio_in"]["current_value"] == EXPECTED["india_all_current_inr"]
    assert xirr["portfolio_in"]["invested"] == EXPECTED["overview_invested_inr"]
    groww_row = next(h for h in xirr["holdings"] if h["instrument_name"] == "SYNTH GROWW CO")
    assert groww_row["first_buy_date"] == expected_lt_buy
    assert groww_row["days_held"] == 500
    paytm_mf_row = next(h for h in xirr["holdings"] if h["instrument_name"] == "SYNTH PAYTM MF")
    assert paytm_mf_row["first_buy_date"] == expected_lt_buy
    assert xirr["by_platform_in"]["Groww"]["ledger_xirr_pct"] < 100.0
    assert xirr["by_platform_in"]["Paytm Money"]["ledger_xirr_pct"] < 100.0

    # B1: Cashflow Leg 3 & Holding Horizon include Paytm MF
    cf = client.get(f"/api/audit/cashflow-reconciliation?user_id={synthetic_user}").json()
    assert cf["leg3_holdings"]["total_current_value"] == EXPECTED["india_all_current_inr"]
    assert cf["leg3_holdings"]["total_invested"] == EXPECTED["overview_invested_inr"]
    assert cf["leg3_holdings"]["portfolio_plus_cash"] == EXPECTED["india_all_current_inr"] + 15000.0

    hz = client.get(f"/api/analytics/holding-horizon?user_id={synthetic_user}").json()["summary"]["All"]
    assert round(hz["lt_current"] + hz["st_current"] + hz["unclassified_current"], 2) == EXPECTED["india_all_current_inr"]
    assert hz["unclassified_current"] == 0.0

    # D2: Salary -> RSU reconciliation aligns with US_RSU lot
    rsu = client.get(f"/api/users/{synthetic_user}/salary/rsu-reconciliation")
    assert rsu.status_code == 200
    assert rsu.json()["summary"]["matched"] == 1
    assert rsu.json()["summary"]["payslip_only"] == 0

    # D3: Paytm MF Audit matches CAMS_PDF mirror
    pmf = client.get(f"/api/audit/paytm-mf?user_id={synthetic_user}")
    assert pmf.status_code == 200
    assert pmf.json()["summary"]["status_counts"]["MATCHED"] == 1
    assert pmf.json()["summary"]["paytm_confirmed_in_cams"] == 1


def test_non_executed_orders_excluded_across_fifo_horizon_and_xirr(synthetic_user):
    from datetime import date, timedelta
    from app.foundation import is_executed_order_status

    # Unit check on status classifier
    for ok in ("Executed", "EXECUTED", "Confirmed", "Allotted", "Completed", "Processed", "Settled", "", None):
        assert is_executed_order_status(ok) is True, f"Expected executed for {ok!r}"
    for bad in ("Cancelled", "Canceled", "Order Cancelled", "Rejected", "Pending", "Payment Pending", "Failed", "Expired", "Void", "Reversed", "Not Executed"):
        assert is_executed_order_status(bad) is False, f"Expected non-executed for {bad!r}"

    client = TestClient(app, base_url="http://127.0.0.1")
    before_xirr = client.get(f"/api/analytics/xirr?user_id={synthetic_user}").json()["portfolio_in"]["xirr_pct"]
    before_hz = client.get(f"/api/analytics/holding-horizon?user_id={synthetic_user}").json()["summary"]["All"]
    before_cg = client.get(f"/api/analytics/indian-capital-gains?user_id={synthetic_user}").json()

    conn = db_mod.get_connection()
    sf_id = None
    try:
        sf_id = conn.execute(
            """
            INSERT INTO source_files (user_id, filename, file_path, statement_type, file_hash, rows_parsed)
            VALUES (?, 'non_exec.csv', '/tmp/non_exec.csv', 'groww_stocks_orders', 'hash_non_exec_test', 4)
            """,
            (synthetic_user,),
        ).lastrowid
        old_dt = (date.today() - timedelta(days=800)).isoformat()
        sell_dt = (date.today() - timedelta(days=30)).isoformat()
        for src, isin, sym, tt, qty, up, gross, dt_s, status in (
            # Cancelled/rejected SELLs must NOT consume SYNTH GROWW CO FIFO lots or create realized gains
            ("Groww", "INE000000001", "SGRW", "SELL", 50, 1800, 90000, sell_dt, "Cancelled"),
            ("Groww", "INE000000001", "SGRW", "SELL", 50, 1900, 95000, sell_dt, "Rejected"),
            # Pending/failed old BUY must NOT shift first_buy_date or LT/ST horizon or XIRR
            ("Groww", "INE000000001", "SGRW", "BUY", 100, 500, 50000, old_dt, "Pending"),
            ("Zerodha", "INE000000002", "SZRD", "BUY", 200, 500, 100000, old_dt, "Failed"),
        ):
            conn.execute(
                """
                INSERT INTO consolidated_transactions (
                    user_id, source_file_id, source_system, asset_class, instrument_name, isin, symbol,
                    transaction_type, quantity, unit_price, gross_amount, execution_date, order_status, market, currency
                ) VALUES (?, ?, ?, 'Equity', 'NON EXEC TEST', ?, ?, ?, ?, ?, ?, ?, ?, 'IN', 'INR')
                """,
                (synthetic_user, sf_id, src, isin, sym, tt, qty, up, gross, dt_s, status),
            )
        conn.commit()

        after_xirr = client.get(f"/api/analytics/xirr?user_id={synthetic_user}").json()
        after_hz = client.get(f"/api/analytics/holding-horizon?user_id={synthetic_user}").json()["summary"]["All"]
        after_cg = client.get(f"/api/analytics/indian-capital-gains?user_id={synthetic_user}").json()

        assert after_xirr["portfolio_in"]["xirr_pct"] == before_xirr
        groww_row = next(h for h in after_xirr["holdings"] if h["instrument_name"] == "SYNTH GROWW CO")
        assert groww_row["days_held"] == 500
        assert after_hz == before_hz
        assert after_cg == before_cg
    finally:
        if sf_id is not None:
            conn.execute("DELETE FROM source_files WHERE id = ?", (sf_id,))
            conn.commit()
        conn.close()
