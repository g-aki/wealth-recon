"""Phase 4: Historical Net Worth Tracker & Investment Performance Attribution."""

from __future__ import annotations

from calendar import monthrange
from datetime import date, datetime
from decimal import Decimal
import json
from typing import Any, Dict, List, Optional

from app.analytics import compute_xirr, get_epf_summary
from app.balance_sheet import get_balance_sheet_summary
from app.foundation import get_consolidated_summary, load_current_holdings
from app.fx_rates import FxWarningCollector, get_fx_resolver
from app.income_analytics import get_dividend_analytics


def _month_end(year: int, month: int) -> date:
    return date(year, month, monthrange(year, month)[1])


def _shift_month(d: date, delta: int) -> date:
    total_m = (d.year * 12 + (d.month - 1)) + delta
    y, m_zero = divmod(total_m, 12)
    return _month_end(y, m_zero + 1)


def capture_portfolio_snapshot(
    conn,
    user_id: int,
    granularity: str = "MONTHLY",
    snapshot_date: Optional[str] = None,
) -> Dict[str, Any]:
    """Persist an ACTUAL point-in-time net worth snapshot into portfolio_snapshots."""
    gran = granularity.upper()
    if gran not in ("DAILY", "MONTHLY", "YEARLY"):
        raise ValueError(f"Invalid granularity: {granularity}")

    snap_dt = snapshot_date or date.today().isoformat()
    bs = get_balance_sheet_summary(conn, user_id=user_id)
    totals = bs["totals"]

    conn._conn.cursor().execute(
        """
        INSERT INTO portfolio_snapshots (
            user_id, snapshot_date, granularity, provenance, currency,
            gross_assets, total_liabilities, net_worth, breakdown_json
        ) VALUES (%s, %s, %s, 'ACTUAL', 'INR', %s, %s, %s, %s::jsonb)
        ON CONFLICT (user_id, snapshot_date, granularity, currency) DO UPDATE SET
            provenance = 'ACTUAL',
            gross_assets = EXCLUDED.gross_assets,
            total_liabilities = EXCLUDED.total_liabilities,
            net_worth = EXCLUDED.net_worth,
            breakdown_json = EXCLUDED.breakdown_json
        """,
        (
            user_id,
            snap_dt,
            gran,
            totals["gross_assets_inr"],
            totals["total_liabilities_inr"],
            totals["net_worth_inr"],
            json.dumps(totals, default=str),
        ),
    )
    row = conn.execute(
        """
        SELECT * FROM portfolio_snapshots
        WHERE user_id = ? AND snapshot_date = ? AND granularity = ? AND currency = 'INR'
        """,
        (user_id, snap_dt, gran),
    ).fetchone()
    return dict(row) if row else {}


def build_monthly_net_worth_series(
    actual_snapshots: List[Dict[str, Any]],
    in_txs: List[Dict[str, Any]],
    us_lots: List[Dict[str, Any]],
    epf_entries: List[Dict[str, Any]],
    bs_items: List[Dict[str, Any]],
    current_totals: Dict[str, Any],
    usd_inr_rate: float = 85.0,
    months: int = 12,
    as_of: Optional[date] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    """Build monthly historical net worth combining ACTUAL snapshots and RECONSTRUCTED cost-basis history."""
    ref = as_of or date.today()
    actual_by_ym: Dict[str, Dict[str, Any]] = {}
    for s in actual_snapshots:
        ym = str(s.get("snapshot_date") or "")[:7]
        if ym:
            actual_by_ym[ym] = s

    month_ends: List[date] = []
    if start_date and end_date:
        s_dt = date.fromisoformat(start_date[:10])
        e_dt = min(ref, date.fromisoformat(end_date[:10]))
        cur_m = _month_end(s_dt.year, s_dt.month)
        end_m = _month_end(e_dt.year, e_dt.month)
        while cur_m <= end_m and len(month_ends) < 240:
            month_ends.append(cur_m)
            cur_m = _shift_month(cur_m, 1)
    if not month_ends:
        for offset in range(-(months - 1), 1):
            month_ends.append(_shift_month(ref, offset))

    today_ym = ref.isoformat()[:7]
    series: List[Dict[str, Any]] = []
    for m_end in month_ends:
        m_str = m_end.isoformat()
        ym = m_str[:7]
        is_current_month = ym == today_ym

        if ym in actual_by_ym:
            snap = actual_by_ym[ym]
            gross_inr = float(snap["gross_assets"])
            liab_inr = float(snap["total_liabilities"])
            net_inr = float(snap["net_worth"])
            prov = "ACTUAL"
            b_raw = snap.get("breakdown_json")
            b_dict = json.loads(b_raw) if isinstance(b_raw, str) else (b_raw if isinstance(b_raw, dict) else {})
            india_inr = float(b_dict.get("india_investments_inr") or b_dict.get("market_and_epf_assets_inr") or 0.0)
            us_inr_val = float(b_dict.get("us_stocks_inr") or 0.0)
            epf_inr_val = float(b_dict.get("epf_inr") or 0.0)
            other_inr_val = float(b_dict.get("other_assets_inr") or max(0.0, gross_inr - india_inr - us_inr_val - epf_inr_val))
        elif is_current_month:
            gross_inr = float(current_totals.get("gross_assets_inr") or 0.0)
            liab_inr = float(current_totals.get("total_liabilities_inr") or 0.0)
            net_inr = float(current_totals.get("net_worth_inr") or 0.0)
            prov = "ACTUAL"
            india_inr = float(current_totals.get("india_investments_inr") or 0.0)
            us_inr_val = float(current_totals.get("us_stocks_inr") or 0.0)
            epf_inr_val = float(current_totals.get("epf_inr") or 0.0)
            if india_inr == 0.0 and us_inr_val == 0.0 and epf_inr_val == 0.0:
                india_inr = float(current_totals.get("market_and_epf_assets_inr") or 0.0)
            other_inr_val = float(
                current_totals.get("other_assets_inr")
                or max(0.0, gross_inr - india_inr - us_inr_val - epf_inr_val)
            )
        else:
            # Reconstruct from cumulative historical inflows/balances up to month_end
            in_net_invested = 0.0
            for tx in in_txs:
                if str(tx.get("execution_date") or "")[:10] <= m_str:
                    amt = float(tx.get("gross_amount") or 0)
                    tt = str(tx.get("transaction_type") or "").upper()
                    if tt == "BUY":
                        in_net_invested += amt
                    elif tt == "SELL":
                        in_net_invested = max(0.0, in_net_invested - amt)

            us_cost_usd = sum(
                float(l.get("cost_basis") or 0)
                for l in us_lots
                if str(l.get("acquired_date") or "")[:10] <= m_str
            )
            us_inr = us_cost_usd * usd_inr_rate

            epf_cum = 0.0
            for e in epf_entries:
                if str(e.get("transaction_date") or "")[:10] <= m_str:
                    epf_cum += float(e.get("ee_deposit") or 0) + float(e.get("er_deposit") or 0)
                    epf_cum -= float(e.get("ee_withdrawal") or 0) + float(e.get("er_withdrawal") or 0)

            bs_assets = 0.0
            liab_inr = 0.0
            for it in bs_items:
                sd = str(it.get("start_date") or "")[:10]
                if sd and sd > m_str:
                    continue
                cat = str(it.get("category") or "").upper()
                own = float(it.get("ownership_pct") if it.get("ownership_pct") is not None else 100.0) / 100.0
                if cat == "LIABILITY":
                    liab_inr += float(it.get("outstanding_balance") or 0) * own
                elif cat != "INSURANCE":
                    bs_assets += float(it.get("current_value") or it.get("principal_or_cost") or 0) * own

            india_inr = max(0.0, in_net_invested)
            us_inr_val = us_inr
            epf_inr_val = max(0.0, epf_cum)
            other_inr_val = bs_assets
            gross_inr = india_inr + us_inr_val + epf_inr_val + other_inr_val
            net_inr = gross_inr - liab_inr
            prov = "RECONSTRUCTED"

        prev_net = series[-1]["net_worth_inr"] if series else None
        mom_delta = round(net_inr - prev_net, 2) if prev_net is not None else None
        mom_pct = (
            round(((net_inr - prev_net) / abs(prev_net)) * 100.0, 2)
            if prev_net is not None and abs(prev_net) > 0
            else None
        )
        valuation_basis = "MARKET_SNAPSHOT" if prov == "ACTUAL" else "COST_BASIS_RECONSTRUCTED"
        contributions_inr: Optional[float] = None
        market_growth_inr: Optional[float] = None
        if prov == "RECONSTRUCTED":
            contributions_inr = round(net_inr, 2)
            market_growth_inr = None
        else:
            # For actual market snapshots, compute cumulative contributions/cost basis to separate growth
            in_cost_m = 0.0
            for tx in in_txs:
                if str(tx.get("execution_date") or "")[:10] <= m_str:
                    amt = float(tx.get("gross_amount") or 0)
                    tt = str(tx.get("transaction_type") or "").upper()
                    if tt == "BUY":
                        in_cost_m += amt
                    elif tt == "SELL":
                        in_cost_m = max(0.0, in_cost_m - amt)
            us_cost_m = sum(
                float(l.get("cost_basis") or 0)
                for l in us_lots
                if str(l.get("acquired_date") or "")[:10] <= m_str
            ) * usd_inr_rate
            epf_cost_m = 0.0
            for e in epf_entries:
                if str(e.get("transaction_date") or "")[:10] <= m_str:
                    epf_cost_m += float(e.get("ee_deposit") or 0) + float(e.get("er_deposit") or 0)
                    epf_cost_m -= float(e.get("ee_withdrawal") or 0) + float(e.get("er_withdrawal") or 0)
            bs_cost_m = 0.0
            for it in bs_items:
                sd = str(it.get("start_date") or "")[:10]
                if sd and sd > m_str:
                    continue
                cat = str(it.get("category") or "").upper()
                own = float(it.get("ownership_pct") if it.get("ownership_pct") is not None else 100.0) / 100.0
                if cat != "LIABILITY" and cat != "INSURANCE":
                    bs_cost_m += float(it.get("principal_or_cost") or it.get("current_value") or 0) * own
            contributions_inr = round(in_cost_m + us_cost_m + max(0.0, epf_cost_m) + bs_cost_m - liab_inr, 2)
            market_growth_inr = round(net_inr - contributions_inr, 2)

        series.append(
            {
                "month": ym,
                "snapshot_date": m_str,
                "provenance": prov,
                "valuation_basis": valuation_basis,
                "gross_assets_inr": round(gross_inr, 2),
                "total_liabilities_inr": round(liab_inr, 2),
                "net_worth_inr": round(net_inr, 2),
                "contributions_inr": contributions_inr,
                "market_growth_inr": market_growth_inr,
                "net_worth_usd": round(net_inr / usd_inr_rate, 2) if usd_inr_rate > 0 else 0.0,
                "india_investments_inr": round(india_inr, 2),
                "us_stocks_inr": round(us_inr_val, 2),
                "epf_inr": round(epf_inr_val, 2),
                "other_assets_inr": round(other_inr_val, 2),
                "mom_change_inr": mom_delta,
                "mom_change_pct": mom_pct,
            }
        )

    current_nw = series[-1]["net_worth_inr"] if series else 0.0
    prev_month_nw = series[-2]["net_worth_inr"] if len(series) >= 2 else 0.0
    prev_year_nw = series[0]["net_worth_inr"] if len(series) >= 12 else 0.0
    start_nw = series[0]["net_worth_inr"] if series else 0.0
    period_change = round(current_nw - start_nw, 2) if len(series) >= 2 else 0.0
    period_change_pct = (
        round((period_change / abs(start_nw)) * 100.0, 2)
        if len(series) >= 2 and abs(start_nw) > 0
        else None
    )
    peak_pt = max(series, key=lambda p: p["net_worth_inr"]) if series else None
    low_pt = min(series, key=lambda p: p["net_worth_inr"]) if series else None
    years_span = (len(series) - 1) / 12.0 if len(series) >= 13 else 0.0
    cagr_pct = (
        round((((current_nw / start_nw) ** (1.0 / years_span)) - 1.0) * 100.0, 2)
        if years_span >= 1.0 and start_nw > 0 and current_nw > 0
        else None
    )

    return {
        "summary": {
            "current_net_worth_inr": round(current_nw, 2),
            "previous_month_net_worth_inr": round(prev_month_nw, 2),
            "mom_change_inr": round(current_nw - prev_month_nw, 2),
            "yoy_change_inr": round(current_nw - prev_year_nw, 2) if len(series) >= 12 else None,
            "period_change_inr": period_change,
            "period_change_pct": period_change_pct,
            "peak_net_worth_inr": peak_pt["net_worth_inr"] if peak_pt else 0.0,
            "peak_month": peak_pt["month"] if peak_pt else None,
            "low_net_worth_inr": low_pt["net_worth_inr"] if low_pt else 0.0,
            "low_month": low_pt["month"] if low_pt else None,
            "cagr_pct": cagr_pct,
            "usd_inr_rate": usd_inr_rate,
            "actual_snapshots_count": len(actual_snapshots),
        },
        "warnings": [
            "Reconstructed historical months use cumulative invested cost basis where point-in-time market prices or snapshots are unavailable. Capture monthly snapshots for exact market-value history."
        ],
        "series": series,
    }


def get_wealth_history(
    conn,
    user_id: int,
    months: int = 12,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    actual_snapshots = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM portfolio_snapshots WHERE user_id = ? AND currency = 'INR' ORDER BY snapshot_date ASC",
            (user_id,),
        ).fetchall()
    ]
    in_txs = [
        dict(r)
        for r in conn.execute(
            """
            SELECT execution_date, transaction_type, gross_amount
            FROM consolidated_transactions
            WHERE user_id = ? AND market = 'IN' AND source_system IN ('Groww', 'Paytm_EQ', 'Paytm_PDF', 'Zerodha')
            """,
            (user_id,),
        ).fetchall()
    ]
    us_lots = [
        dict(r)
        for r in conn.execute(
            "SELECT acquired_date, cost_basis, market_value FROM us_stock_lots WHERE user_id = ?",
            (user_id,),
        ).fetchall()
    ]
    epf_entries = [
        dict(r)
        for r in conn.execute(
            "SELECT transaction_date, ee_deposit, er_deposit, ee_withdrawal, er_withdrawal FROM epf_passbook_entries WHERE user_id = ?",
            (user_id,),
        ).fetchall()
    ]
    bs = get_balance_sheet_summary(conn, user_id=user_id)
    fx = get_fx_resolver("USD")
    usd_rate, _, _ = fx.resolve(date.today(), "tt_buy", 85.0)
    cons_totals = (get_consolidated_summary(conn, [user_id]).get("totals") or {})
    enriched_totals = {
        **(bs.get("totals") or {}),
        "india_investments_inr": float(cons_totals.get("india_current_inr") or 0.0),
        "us_stocks_inr": float(cons_totals.get("us_value_inr") or 0.0),
        "epf_inr": float(cons_totals.get("epf_corpus_inr") or 0.0),
    }

    return build_monthly_net_worth_series(
        actual_snapshots=actual_snapshots,
        in_txs=in_txs,
        us_lots=us_lots,
        epf_entries=epf_entries,
        bs_items=bs.get("items", []),
        current_totals=enriched_totals,
        usd_inr_rate=float(usd_rate),
        months=months,
        start_date=start_date,
        end_date=end_date,
    )


def get_performance_attribution(conn, user_id: int) -> Dict[str, Any]:
    """Attribute total wealth to fresh investments, market appreciation, dividends, EPF, RSU/ESPP, and FX."""
    bs = get_balance_sheet_summary(conn, user_id=user_id)
    totals = bs["totals"]
    dividends = get_dividend_analytics(conn, user_id=user_id)
    epf = get_epf_summary(user_id=user_id).get("summary") or {}

    # India holdings invested vs current (unified via load_current_holdings)
    in_holdings, _, _ = load_current_holdings(conn, user_id)
    in_inv = float(sum((Decimal(str(h.get("invested_value") or 0)) for h in in_holdings), Decimal("0")))
    in_cur = float(sum((Decimal(str(h.get("current_value") or 0)) for h in in_holdings), Decimal("0")))
    in_gain = in_cur - in_inv

    # US lots: separate brokerage cost vs RSU/ESPP cost + FX impact
    fx = get_fx_resolver("USD")
    fx_warnings = FxWarningCollector()
    cur_rate, cur_fx_dt, cur_fx_status = fx.resolve(date.today(), "tt_buy", 85.0)
    fx_warnings.record("Attribution current USD/INR", date.today(), cur_rate, cur_fx_dt, cur_fx_status)
    cur_rate_f = float(cur_rate)

    us_rows = conn.execute(
        "SELECT acquired_date, cost_basis, market_value, share_source, asset_class FROM us_stock_lots WHERE user_id = ?",
        (user_id,),
    ).fetchall()

    us_cost_inr_at_acq = 0.0
    us_cost_inr_at_cur_fx = 0.0
    us_mkt_inr = 0.0
    rsu_espp_cost_inr = 0.0
    us_brokerage_cost_inr = 0.0

    cashflows: List[tuple[date, float]] = []
    for r in us_rows:
        cost_usd = float(r["cost_basis"] or 0)
        mkt_usd = float(r["market_value"] or 0)
        acq_raw = r["acquired_date"]
        acq_dt = acq_raw if isinstance(acq_raw, date) else date.fromisoformat(str(acq_raw)[:10])
        acq_rate, acq_fx_dt, acq_fx_status = fx.resolve(acq_dt, "tt_buy", 85.0)
        fx_warnings.record("Attribution US lot acquisition", acq_dt, acq_rate, acq_fx_dt, acq_fx_status)
        acq_rate_f = float(acq_rate)

        c_acq = cost_usd * acq_rate_f
        c_cur = cost_usd * cur_rate_f
        m_cur = mkt_usd * cur_rate_f

        us_cost_inr_at_acq += c_acq
        us_cost_inr_at_cur_fx += c_cur
        us_mkt_inr += m_cur

        src = str(r.get("share_source") or "").upper()
        if src in ("RS", "DO", "RSU", "ESPP", "SP"):
            rsu_espp_cost_inr += c_acq
        else:
            us_brokerage_cost_inr += c_acq

        if c_acq > 0:
            cashflows.append((acq_dt, -c_acq))

    if us_mkt_inr > 0:
        cashflows.append((date.today(), us_mkt_inr))
    us_xirr = compute_xirr(cashflows)

    us_fx_impact_inr = us_cost_inr_at_cur_fx - us_cost_inr_at_acq
    us_price_appreciation_inr = us_mkt_inr - us_cost_inr_at_cur_fx

    epf_net_bal = float(epf.get("net_epf_balance") or 0)
    epf_contrib = float(epf.get("total_ee_contrib") or 0) + float(epf.get("total_er_contrib") or 0)
    epf_interest = float(epf.get("total_interest") or 0)
    epf_adjustment = round(epf_net_bal - (epf_contrib + epf_interest), 2)
    div_net_inr = float((dividends.get("summary") or {}).get("total_net_inr") or 0)
    bs_assets_inr = float(totals.get("balance_sheet_assets_inr") or 0)

    components = [
        {"component": "India Capital Invested", "amount_inr": round(in_inv, 2), "category": "CONTRIBUTION"},
        {"component": "India Market Appreciation", "amount_inr": round(in_gain, 2), "category": "GROWTH"},
        {"component": "US Brokerage Capital", "amount_inr": round(us_brokerage_cost_inr, 2), "category": "CONTRIBUTION"},
        {"component": "US RSU & ESPP Vesting/Purchase", "amount_inr": round(rsu_espp_cost_inr, 2), "category": "COMPENSATION"},
        {"component": "US Market Appreciation (USD)", "amount_inr": round(us_price_appreciation_inr, 2), "category": "GROWTH"},
        {"component": "US Currency (FX) Appreciation", "amount_inr": round(us_fx_impact_inr, 2), "category": "FX"},
        {"component": "EPF Contributions (EE + ER)", "amount_inr": round(epf_contrib, 2), "category": "CONTRIBUTION"},
        {"component": "EPF Interest Earned", "amount_inr": round(epf_interest, 2), "category": "INCOME"},
        {"component": "Other Balance Sheet Assets", "amount_inr": round(bs_assets_inr, 2), "category": "OTHER_ASSETS"},
    ]
    if abs(epf_adjustment) >= 0.01:
        components.insert(
            8,
            {
                "component": "EPF Withdrawals / Adjustments",
                "amount_inr": epf_adjustment,
                "category": "ADJUSTMENT",
            },
        )
    components_total_inr = round(sum(c["amount_inr"] for c in components), 2)
    memo_items = [
        {
            "component": "Net Dividends (India + US)",
            "amount_inr": round(div_net_inr, 2),
            "category": "INCOME",
            "note": "Cumulative cashflow income; excluded from gross asset attribution to avoid double-counting.",
        }
    ]

    return {
        "gross_assets_inr": totals["gross_assets_inr"],
        "components_total_inr": components_total_inr,
        "total_liabilities_inr": totals["total_liabilities_inr"],
        "net_worth_inr": totals["net_worth_inr"],
        "net_dividends_inr": round(div_net_inr, 2),
        "us_xirr_pct": us_xirr,
        "components": components,
        "memo_items": memo_items,
        "fx_warnings": fx_warnings.to_dict(),
    }
