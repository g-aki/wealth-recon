"""Phase 5: Portfolio Intelligence — MF/Equity Overlap, Tax-Aware Harvesting & Rebalancing Engine."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
import logging
from typing import Any, Dict, List, Optional

from app.analytics import get_epf_summary
from app.balance_sheet import get_balance_sheet_summary
from app.compare import get_holding_horizon_analysis
from app.foundation import load_current_holdings
from app.fx_rates import FxWarningCollector, get_fx_resolver
from app.fund_classifier import rebalance_bucket_allocations

logger = logging.getLogger(__name__)


DEFAULT_TARGETS: Dict[str, float] = {
    "Indian Equity": 30.0,
    "US Equity": 35.0,
    "Debt & Retirement": 25.0,
    "Gold": 5.0,
    "Real Estate & Other": 5.0,
}


def upsert_fund_disclosures(conn, user_id: int, items: List[Dict[str, Any]]) -> int:
    """Replace disclosures for each (user_id, fund_name, disclosure_date) batch and insert rows."""
    batches = {(it["fund_name"], it["disclosure_date"]) for it in items}
    for fname, ddate in batches:
        conn.execute(
            "DELETE FROM fund_disclosures WHERE user_id = ? AND fund_name = ? AND disclosure_date = ?",
            (user_id, fname, ddate),
        )
    count = 0
    for it in items:
        conn.execute(
            """
            INSERT INTO fund_disclosures (
                user_id, fund_name, fund_isin, disclosure_date,
                stock_name, stock_isin, stock_symbol, sector, weight_pct
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                it["fund_name"],
                it.get("fund_isin"),
                it["disclosure_date"],
                it["stock_name"],
                it.get("stock_isin"),
                it.get("stock_symbol"),
                it.get("sector"),
                it["weight_pct"],
            ),
        )
        count += 1
    return count


def compute_overlap_from_records(
    holdings: List[Dict[str, Any]],
    disclosures: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Compute effective underlying stock exposure and direct/fund overlap without double-counting."""
    total_eq_mf_val = sum(float(h.get("current_value") or 0) for h in holdings)

    # Latest disclosure per fund_name
    latest_date_by_fund: Dict[str, str] = {}
    for d in disclosures:
        fn = str(d.get("fund_name") or "").lower()
        dd = str(d.get("disclosure_date") or "")
        if fn and dd > latest_date_by_fund.get(fn, ""):
            latest_date_by_fund[fn] = dd

    disc_by_fund: Dict[str, List[Dict[str, Any]]] = {}
    for d in disclosures:
        fn = str(d.get("fund_name") or "").lower()
        if str(d.get("disclosure_date") or "") == latest_date_by_fund.get(fn):
            disc_by_fund.setdefault(fn, []).append(d)

    exposure_by_stock: Dict[str, Dict[str, Any]] = {}
    exposure_by_sector: Dict[str, float] = {}
    funds_without_disclosure: List[str] = []

    for h in holdings:
        val = float(h.get("current_value") or 0)
        if val <= 0:
            continue
        aclass = str(h.get("asset_class") or "").upper()
        name = str(h.get("instrument_name") or "")
        if "MF" in aclass or "MUTUAL" in aclass or "ETF" in aclass:
            matched_disc = disc_by_fund.get(name.lower())
            if not matched_disc:
                funds_without_disclosure.append(name)
                continue
            for d in matched_disc:
                w = float(d.get("weight_pct") or 0) / 100.0
                eff_val = val * w
                s_key = str(d.get("stock_isin") or d.get("stock_symbol") or d.get("stock_name")).upper()
                b = exposure_by_stock.setdefault(
                    s_key,
                    {
                        "stock_key": s_key,
                        "stock_name": d.get("stock_name"),
                        "sector": d.get("sector") or "Other",
                        "direct_value_inr": 0.0,
                        "indirect_mf_value_inr": 0.0,
                        "sources": set(),
                    },
                )
                b["indirect_mf_value_inr"] += eff_val
                b["sources"].add(name)
                sec = str(d.get("sector") or "Other")
                exposure_by_sector[sec] = exposure_by_sector.get(sec, 0.0) + eff_val
        else:
            s_key = str(h.get("isin") or h.get("symbol") or name).upper()
            b = exposure_by_stock.setdefault(
                s_key,
                {
                    "stock_key": s_key,
                    "stock_name": name,
                    "sector": h.get("category") or "Direct Equity",
                    "direct_value_inr": 0.0,
                    "indirect_mf_value_inr": 0.0,
                    "sources": set(),
                },
            )
            b["direct_value_inr"] += val
            b["sources"].add("Direct Equity")

    overlaps: List[Dict[str, Any]] = []
    for b in exposure_by_stock.values():
        total_s = b["direct_value_inr"] + b["indirect_mf_value_inr"]
        overlaps.append(
            {
                "stock_key": b["stock_key"],
                "stock_name": b["stock_name"],
                "sector": b["sector"],
                "direct_value_inr": round(b["direct_value_inr"], 2),
                "indirect_mf_value_inr": round(b["indirect_mf_value_inr"], 2),
                "total_exposure_inr": round(total_s, 2),
                "portfolio_weight_pct": round((total_s / total_eq_mf_val) * 100.0, 2) if total_eq_mf_val > 0 else 0.0,
                "sources_count": len(b["sources"]),
                "sources": sorted(b["sources"]),
                "is_overlapping": len(b["sources"]) > 1,
            }
        )

    overlaps.sort(key=lambda x: x["total_exposure_inr"], reverse=True)
    return {
        "summary": {
            "total_evaluated_inr": round(total_eq_mf_val, 2),
            "overlapping_stocks_count": sum(1 for o in overlaps if o["is_overlapping"]),
            "funds_with_disclosures": len(latest_date_by_fund),
            "funds_missing_disclosures": len(set(funds_without_disclosure)),
        },
        "missing_disclosure_funds": sorted(set(funds_without_disclosure)),
        "disclosure_dates": latest_date_by_fund,
        "sector_exposure": [
            {"sector": k, "exposure_inr": round(v, 2)}
            for k, v in sorted(exposure_by_sector.items(), key=lambda kv: kv[1], reverse=True)
        ],
        "underlying_exposures": overlaps,
    }


def get_portfolio_overlap(conn, user_id: int) -> Dict[str, Any]:
    holdings, _, _ = load_current_holdings(conn, user_id)
    disclosures = [
        dict(r)
        for r in conn.execute("SELECT * FROM fund_disclosures WHERE user_id = ?", (user_id,)).fetchall()
    ]
    return compute_overlap_from_records(holdings, disclosures)


def compute_tax_harvesting_simulation(conn, user_id: int) -> Dict[str, Any]:
    """Read-only tax-aware & capital gains harvesting simulation reusing existing holdings & SBI TT FX."""
    fx = get_fx_resolver("USD")
    fx_warnings = FxWarningCollector()
    cur_rate, cur_fx_dt, cur_fx_status = fx.resolve(date.today(), "tt_buy", 85.0)
    fx_warnings.record("Tax simulation current USD/INR", date.today(), cur_rate, cur_fx_dt, cur_fx_status)
    cur_rate_f = float(cur_rate)
    today = date.today()
    try:
        cutoff_2yr = today.replace(year=today.year - 2)
    except ValueError:
        cutoff_2yr = date(today.year - 2, 2, 28)

    in_rows, _, _ = load_current_holdings(conn, user_id)

    us_rows = conn.execute(
        """
        SELECT symbol, broker_platform, share_source, acquired_date, quantity, cost_basis, market_value, gain_loss
        FROM us_stock_lots
        WHERE user_id = ?
        """,
        (user_id,),
    ).fetchall()

    candidates: List[Dict[str, Any]] = []
    total_unrealized_gain_inr = 0.0
    total_harvestable_loss_inr = 0.0
    est_lt_gain_inr = 0.0
    est_st_gain_inr = 0.0
    us_loss_inr = 0.0

    for r in in_rows:
        pnl = float(
            Decimal(str(r.get("current_value") or 0))
            - Decimal(str(r.get("invested_value") or 0))
        )
        total_unrealized_gain_inr += pnl
        if pnl < 0:
            total_harvestable_loss_inr += abs(pnl)
            candidates.append(
                {
                    "market": "IN",
                    "instrument": r["instrument_name"],
                    "platform": r["source_system"],
                    "holding_period": "UNREALIZED_LOSS",
                    "unrealized_pnl_inr": round(pnl, 2),
                    "estimated_tax_inr": 0.0,
                    "harvest_action": "TAX_LOSS_HARVEST",
                }
            )

    for r in us_rows:
        acq_raw = r["acquired_date"]
        acq_dt = acq_raw if isinstance(acq_raw, date) else date.fromisoformat(str(acq_raw)[:10])
        acq_rate, acq_fx_dt, acq_fx_status = fx.resolve(acq_dt, "tt_buy", 85.0)
        fx_warnings.record(f"Tax simulation lot ({r['symbol']})", acq_dt, acq_rate, acq_fx_dt, acq_fx_status)
        cost_inr = float(r["cost_basis"] or 0) * float(acq_rate)
        mkt_inr = float(r["market_value"] or 0) * cur_rate_f
        pnl_inr = mkt_inr - cost_inr
        is_lt = acq_dt <= cutoff_2yr
        total_unrealized_gain_inr += pnl_inr
        if pnl_inr >= 0:
            if is_lt:
                est_lt_gain_inr += pnl_inr
            else:
                est_st_gain_inr += pnl_inr
        else:
            us_loss_inr += abs(pnl_inr)
            total_harvestable_loss_inr += abs(pnl_inr)
            candidates.append(
                {
                    "market": "US",
                    "instrument": f"{r['symbol']} ({r['acquired_date']})",
                    "platform": r["broker_platform"],
                    "holding_period": "Long Term" if is_lt else "Short Term",
                    "unrealized_pnl_inr": round(pnl_inr, 2),
                    "estimated_tax_inr": 0.0,
                    "harvest_action": "TAX_LOSS_HARVEST",
                }
            )

    # Illustrative India LTCG (12.5%, no s.112A 1.25L exemption for foreign shares) & 30% STCG slab estimate on US gains
    est_tax_if_sold_today = max(0.0, est_lt_gain_inr * 0.125) + max(0.0, est_st_gain_inr * 0.30)

    # Also include Indian Equity/MF ST vs LT unrealized gains via existing holding-horizon engine
    in_lt_gain_inr = 0.0
    in_st_gain_inr = 0.0
    in_unclassified_pnl_inr = 0.0
    try:
        horizon = get_holding_horizon_analysis(user_id=user_id)
        overall_h = (horizon.get("summary") or {}).get("All") or {}
        in_lt_gain_inr = float(overall_h.get("lt_pnl") or 0.0)
        in_st_gain_inr = float(overall_h.get("st_pnl") or 0.0)
        in_unclassified_pnl_inr = float(overall_h.get("unclassified_pnl") or 0.0)
    except Exception as exc:
        logger.warning("Failed to load holding horizon analysis for user %s: %s", user_id, exc)

    combined_lt_gain = max(0.0, est_lt_gain_inr + in_lt_gain_inr)
    est_india_tax = max(0.0, (in_lt_gain_inr - 125000.0) * 0.125) + max(0.0, in_st_gain_inr * 0.20)

    return {
        "disclaimer": "Estimated simulation only (not final tax liability). Does not modify holdings or execute trades.",
        "summary": {
            "total_unrealized_pnl_inr": round(total_unrealized_gain_inr, 2),
            "harvestable_loss_inr": round(total_harvestable_loss_inr, 2),
            "us_lt_unrealized_gain_inr": round(est_lt_gain_inr, 2),
            "us_st_unrealized_gain_inr": round(est_st_gain_inr, 2),
            "us_unrealized_loss_inr": round(-us_loss_inr, 2),
            "india_lt_unrealized_gain_inr": round(in_lt_gain_inr, 2),
            "india_st_unrealized_gain_inr": round(in_st_gain_inr, 2),
            "india_unclassified_unrealized_pnl_inr": round(in_unclassified_pnl_inr, 2),
            "combined_lt_unrealized_gain_inr": round(combined_lt_gain, 2),
            "estimated_tax_on_us_gains_inr": round(est_tax_if_sold_today, 2),
            "estimated_tax_on_india_gains_inr": round(est_india_tax, 2),
        },
        "candidates": sorted(candidates, key=lambda x: x["unrealized_pnl_inr"]),
        "fx_warnings": fx_warnings.to_dict(),
    }


def compute_rebalance_plan(
    current_buckets: Dict[str, float],
    target_pcts: Dict[str, float],
    mode: str = "FRESH_INVESTMENT",
) -> Dict[str, Any]:
    """Calculate deviations and required investments/trades to reach target allocation."""
    total_target = sum(target_pcts.values())
    if abs(total_target - 100.0) > 0.05:
        raise ValueError(f"Target allocations must sum to 100% (got {total_target:.2f}%)")

    total_val = sum(current_buckets.values())
    all_buckets = list(dict.fromkeys([*target_pcts.keys(), *current_buckets.keys()]))
    rows: List[Dict[str, Any]] = []

    # For FRESH_INVESTMENT mode, find minimum new capital C such that (current_i) <= target_i * (total + C) for all i
    needed_total = total_val
    if mode.upper() == "FRESH_INVESTMENT" and total_val > 0:
        for b in all_buckets:
            tp = target_pcts.get(b, 0.0) / 100.0
            cv = current_buckets.get(b, 0.0)
            if tp > 0 and cv / tp > needed_total:
                needed_total = cv / tp

    fresh_capital_required = max(0.0, needed_total - total_val)

    for b in all_buckets:
        cur_val = current_buckets.get(b, 0.0)
        cur_pct = (cur_val / total_val * 100.0) if total_val > 0 else 0.0
        tgt_pct = target_pcts.get(b, 0.0)
        dev_pct = cur_pct - tgt_pct

        if mode.upper() == "FRESH_INVESTMENT":
            target_val = needed_total * (tgt_pct / 100.0)
            action_amt = max(0.0, target_val - cur_val)
            action = "BUY" if action_amt >= 1.0 else "HOLD"
        else:
            target_val = total_val * (tgt_pct / 100.0)
            action_amt = target_val - cur_val
            action = "BUY" if action_amt >= 1.0 else ("SELL" if action_amt <= -1.0 else "HOLD")

        rows.append(
            {
                "bucket": b,
                "current_value_inr": round(cur_val, 2),
                "current_pct": round(cur_pct, 2),
                "target_pct": round(tgt_pct, 2),
                "deviation_pct": round(dev_pct, 2),
                "action": action,
                "action_amount_inr": round(action_amt, 2),
            }
        )

    return {
        "mode": mode.upper(),
        "total_portfolio_inr": round(total_val, 2),
        "fresh_capital_required_inr": round(fresh_capital_required, 2),
        "disclaimer": "Simulation and decision-support only. Existing holdings are never modified.",
        "allocations": rows,
    }


def save_allocation_targets(conn, user_id: int, targets: Dict[str, float]) -> Dict[str, float]:
    if not targets:
        raise ValueError("At least one allocation target bucket is required")
    for bucket, pct in targets.items():
        if float(pct) < 0:
            raise ValueError(f"Target allocation for '{bucket}' cannot be negative (got {pct}%)")
    total = sum(float(v) for v in targets.values())
    if abs(total - 100.0) > 0.05:
        raise ValueError(f"Target allocations must sum to 100% (got {total:.2f}%)")
    cur = conn._conn.cursor()
    cur.execute("DELETE FROM allocation_targets WHERE user_id = %s", (user_id,))
    for bucket, pct in targets.items():
        cur.execute(
            """
            INSERT INTO allocation_targets (user_id, bucket_name, target_pct, updated_at)
            VALUES (%s, %s, %s, NOW())
            """,
            (user_id, bucket, float(pct)),
        )
    return {k: float(v) for k, v in targets.items()}


def get_rebalance_analysis(conn, user_id: int, mode: str = "FRESH_INVESTMENT") -> Dict[str, Any]:
    in_holdings, _, _ = load_current_holdings(conn, user_id)

    fx = get_fx_resolver("USD")
    fx_warnings = FxWarningCollector()
    cur_rate, cur_fx_dt, cur_fx_status = fx.resolve(date.today(), "tt_buy", 85.0)
    fx_warnings.record("Rebalance current USD/INR", date.today(), cur_rate, cur_fx_dt, cur_fx_status)
    us_row = conn.execute(
        "SELECT COALESCE(SUM(market_value), 0) AS val_usd FROM us_stock_lots WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    us_val_inr = float(us_row["val_usd"] or 0) * float(cur_rate) if us_row else 0.0

    epf_val = float((get_epf_summary(user_id).get("summary") or {}).get("net_epf_balance") or 0)
    bs = get_balance_sheet_summary(conn, user_id)
    by_cat = (bs.get("totals") or {}).get("by_category") or {}

    current_buckets = {
        "Indian Equity": 0.0,
        "US Equity": us_val_inr,
        "Debt & Retirement": epf_val + float(by_cat.get("FIXED_INCOME", 0)) + float(by_cat.get("RETIREMENT", 0)),
        "Gold": float(by_cat.get("GOLD", 0)),
        "Real Estate & Other": float(by_cat.get("REAL_ESTATE", 0)) + float(by_cat.get("INSURANCE", 0)),
    }
    for h in in_holdings:
        val = float(Decimal(str(h.get("current_value") or 0)))
        for bucket_name, frac in rebalance_bucket_allocations(h):
            current_buckets[bucket_name] = current_buckets.get(bucket_name, 0.0) + (val * frac)

    saved_rows = conn.execute(
        "SELECT bucket_name, target_pct FROM allocation_targets WHERE user_id = ?",
        (user_id,),
    ).fetchall()
    targets = {r["bucket_name"]: float(r["target_pct"]) for r in saved_rows} if saved_rows else dict(DEFAULT_TARGETS)
    plan = compute_rebalance_plan(current_buckets, targets, mode=mode)
    plan["fx_warnings"] = fx_warnings.to_dict()
    return plan
