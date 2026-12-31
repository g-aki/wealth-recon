"""Composable Forecasting, Retirement/FIRE Simulation, Stress Testing & Explainable Health Score."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from app.analytics import get_epf_summary
from app.balance_sheet import get_balance_sheet_summary
from app.data_quality import list_data_quality_issues
from app.foundation import load_current_holdings
from app.fx_rates import FxWarningCollector, get_fx_resolver
from app.planning import get_nominee_audit, list_goals_with_projections


def simulate_wealth_forecast(
    starting_corpus_inr: float,
    monthly_contribution_inr: float = 50000.0,
    annual_step_up_pct: float = 5.0,
    expected_return_pct: float = 11.0,
    inflation_pct: float = 6.0,
    current_age: int = 35,
    retirement_age: int = 55,
    life_expectancy: int = 85,
    current_annual_expenses_inr: float = 1200000.0,
    safe_withdrawal_rate_pct: float = 4.0,
) -> Dict[str, Any]:
    """Shared Projection Engine powering Retirement, FI/FIRE, Coast FIRE, and Inflation-Adjusted Wealth."""
    years_to_horizon = max(1, life_expectancy - current_age)
    ret_inf = inflation_pct / 100.0
    swr = max(0.01, safe_withdrawal_rate_pct / 100.0)

    def _run_scenario(nom_ret_pct: float) -> List[Dict[str, Any]]:
        r = nom_ret_pct / 100.0
        bal = max(0.0, starting_corpus_inr)
        annual_contrib = max(0.0, monthly_contribution_inr * 12.0)
        rows: List[Dict[str, Any]] = []
        for yr in range(0, years_to_horizon + 1):
            age = current_age + yr
            real_factor = (1.0 + ret_inf) ** yr
            inflated_exp = current_annual_expenses_inr * real_factor
            fire_target_nominal = inflated_exp / swr

            rows.append(
                {
                    "year_offset": yr,
                    "age": age,
                    "nominal_corpus_inr": round(bal, 2),
                    "real_corpus_inr": round(bal / real_factor, 2),
                    "fire_target_nominal_inr": round(fire_target_nominal, 2),
                    "annual_expenses_nominal_inr": round(inflated_exp, 2),
                    "phase": "ACCUMULATION" if age < retirement_age else "RETIREMENT",
                }
            )
            if age < retirement_age:
                bal = bal * (1.0 + r) + annual_contrib
                annual_contrib *= 1.0 + (annual_step_up_pct / 100.0)
            else:
                bal = max(0.0, bal * (1.0 + max(0.04, r - 0.02)) - inflated_exp)
        return rows

    cons_series = _run_scenario(max(1.0, expected_return_pct - 2.5))
    base_series = _run_scenario(expected_return_pct)
    opt_series = _run_scenario(expected_return_pct + 2.0)

    ret_idx = min(len(base_series) - 1, max(0, retirement_age - current_age))
    corpus_at_ret = base_series[ret_idx]["nominal_corpus_inr"]
    corpus_at_ret_real = base_series[ret_idx]["real_corpus_inr"]
    corpus_at_end = base_series[-1]["nominal_corpus_inr"]

    fire_target_today = current_annual_expenses_inr / swr
    years_to_ret = max(0, retirement_age - current_age)
    r_real = ((1.0 + expected_return_pct / 100.0) / (1.0 + ret_inf)) - 1.0
    coast_fire_today = (
        fire_target_today / ((1.0 + max(0.005, r_real)) ** years_to_ret)
        if years_to_ret > 0
        else fire_target_today
    )

    fire_age: Optional[int] = None
    for row in base_series:
        if row["nominal_corpus_inr"] >= row["fire_target_nominal_inr"]:
            fire_age = row["age"]
            break

    return {
        "disclaimer": "User-configured simulation and projection only, not guaranteed returns or financial advice.",
        "summary": {
            "starting_corpus_inr": round(starting_corpus_inr, 2),
            "fire_target_today_inr": round(fire_target_today, 2),
            "coast_fire_target_today_inr": round(coast_fire_today, 2),
            "coast_fire_achieved": starting_corpus_inr >= coast_fire_today,
            "projected_fire_age": fire_age,
            "corpus_at_retirement_nominal_inr": corpus_at_ret,
            "corpus_at_retirement_real_inr": corpus_at_ret_real,
            "corpus_at_life_expectancy_inr": corpus_at_end,
            "retirement_corpus_sufficient": corpus_at_end > 0,
        },
        "series": [
            {
                "age": b["age"],
                "nominal_base_inr": b["nominal_corpus_inr"],
                "real_base_inr": b["real_corpus_inr"],
                "nominal_conservative_inr": c["nominal_corpus_inr"],
                "nominal_optimistic_inr": o["nominal_corpus_inr"],
                "fire_target_inr": b["fire_target_nominal_inr"],
            }
            for c, b, o in zip(cons_series, base_series, opt_series)
        ],
    }


def simulate_stress_test(
    buckets: Dict[str, float],
    equity_shock_pct: float = -30.0,
    us_fx_shock_pct: float = -10.0,
    debt_shock_pct: float = -5.0,
    gold_shock_pct: float = 5.0,
    concentrated_symbol_value_inr: float = 0.0,
    concentrated_symbol_shock_pct: float = 0.0,
    concentrated_symbol_name: Optional[str] = None,
) -> Dict[str, Any]:
    """Apply simultaneous user-configured market/FX/rate and single-stock shocks across portfolio buckets."""
    impacts: List[Dict[str, Any]] = []
    pre_total = 0.0
    post_total = 0.0

    for bucket, val in buckets.items():
        pre_total += val
        b_up = bucket.upper()
        if "US" in b_up:
            # Combined equity + FX shock
            factor = (1.0 + equity_shock_pct / 100.0) * (1.0 + us_fx_shock_pct / 100.0)
            shock_pct = (factor - 1.0) * 100.0
        elif "EQUITY" in b_up:
            shock_pct = equity_shock_pct
        elif "DEBT" in b_up or "RETIREMENT" in b_up:
            shock_pct = debt_shock_pct
        elif "GOLD" in b_up:
            shock_pct = gold_shock_pct
        else:
            shock_pct = 0.0

        post_val = max(0.0, val * (1.0 + shock_pct / 100.0))
        post_total += post_val
        impacts.append(
            {
                "bucket": bucket,
                "pre_shock_inr": round(val, 2),
                "applied_shock_pct": round(shock_pct, 2),
                "post_shock_inr": round(post_val, 2),
                "delta_inr": round(post_val - val, 2),
            }
        )

    if concentrated_symbol_value_inr > 0 and concentrated_symbol_shock_pct != 0:
        extra_delta = concentrated_symbol_value_inr * (concentrated_symbol_shock_pct / 100.0)
        post_total = max(0.0, post_total + extra_delta)
        impacts.append(
            {
                "bucket": f"Concentrated Shock ({concentrated_symbol_name or 'Top Stock'})",
                "pre_shock_inr": round(concentrated_symbol_value_inr, 2),
                "applied_shock_pct": round(concentrated_symbol_shock_pct, 2),
                "post_shock_inr": round(max(0.0, concentrated_symbol_value_inr + extra_delta), 2),
                "delta_inr": round(extra_delta, 2),
            }
        )

    total_delta = post_total - pre_total
    return {
        "disclaimer": "User-configured stress-test simulation, not a market prediction.",
        "summary": {
            "pre_shock_total_inr": round(pre_total, 2),
            "post_shock_total_inr": round(post_total, 2),
            "total_impact_inr": round(total_delta, 2),
            "total_impact_pct": round((total_delta / pre_total) * 100.0, 2) if pre_total > 0 else 0.0,
        },
        "impacts": impacts,
    }


def get_portfolio_stress_test(
    conn,
    user_id: int,
    equity_shock_pct: float = -30.0,
    us_fx_shock_pct: float = -10.0,
    debt_shock_pct: float = -5.0,
    gold_shock_pct: float = 5.0,
    concentrated_symbol: Optional[str] = None,
    concentrated_shock_pct: float = 0.0,
) -> Dict[str, Any]:
    in_holdings, _, _ = load_current_holdings(conn, user_id)
    in_eq = float(
        sum((Decimal(str(h.get("current_value") or 0)) for h in in_holdings), Decimal("0"))
    )

    fx = get_fx_resolver("USD")
    fx_warnings = FxWarningCollector()
    cur_rate, cur_fx_dt, cur_fx_status = fx.resolve(date.today(), "tt_buy", 85.0)
    fx_warnings.record("Stress test current USD/INR", date.today(), cur_rate, cur_fx_dt, cur_fx_status)
    us_row = conn.execute(
        "SELECT COALESCE(SUM(market_value), 0) AS val_usd FROM us_stock_lots WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    us_eq = float(us_row["val_usd"] or 0) * float(cur_rate) if us_row else 0.0

    epf_val = float((get_epf_summary(user_id).get("summary") or {}).get("net_epf_balance") or 0)
    bs = get_balance_sheet_summary(conn, user_id)
    by_cat = (bs.get("totals") or {}).get("by_category") or {}

    buckets = {
        "Indian Equity": in_eq,
        "US Equity": us_eq,
        "Debt & Retirement": epf_val + float(by_cat.get("FIXED_INCOME", 0)) + float(by_cat.get("RETIREMENT", 0)),
        "Gold": float(by_cat.get("GOLD", 0)),
        "Real Estate & Other": float(by_cat.get("REAL_ESTATE", 0)) + float(by_cat.get("INSURANCE", 0)),
    }
    conc_val_inr = 0.0
    if concentrated_symbol and concentrated_symbol.strip():
        sym_up = concentrated_symbol.strip().upper()
        us_sym_row = conn.execute(
            "SELECT COALESCE(SUM(market_value), 0) AS val_usd FROM us_stock_lots WHERE user_id = ? AND UPPER(symbol) = ?",
            (user_id, sym_up),
        ).fetchone()
        conc_val_inr += float(us_sym_row["val_usd"] or 0) * float(cur_rate) if us_sym_row else 0.0
        conc_val_inr += float(
            sum(
                (
                    Decimal(str(h.get("current_value") or 0))
                    for h in in_holdings
                    if str(h.get("symbol") or h.get("instrument_name") or "").upper() == sym_up
                ),
                Decimal("0"),
            )
        )

    result = simulate_stress_test(
        buckets,
        equity_shock_pct=equity_shock_pct,
        us_fx_shock_pct=us_fx_shock_pct,
        debt_shock_pct=debt_shock_pct,
        gold_shock_pct=gold_shock_pct,
        concentrated_symbol_value_inr=conc_val_inr,
        concentrated_symbol_shock_pct=concentrated_shock_pct,
        concentrated_symbol_name=concentrated_symbol,
    )
    result["fx_warnings"] = fx_warnings.to_dict()
    return result


def compute_portfolio_health_score(conn, user_id: int) -> Dict[str, Any]:
    """Explainable component-level Portfolio Health Score with missing-data guards."""
    bs = get_balance_sheet_summary(conn, user_id)
    totals = bs["totals"]
    gross = float(totals.get("gross_assets_inr") or 0.0)
    liabilities = float(totals.get("total_liabilities_inr") or 0.0)

    if gross <= 0:
        return {
            "overall_score": None,
            "status": "INSUFFICIENT_DATA",
            "disclaimer": "Insufficient portfolio data to compute a reliable health score.",
            "components": [],
        }

    # 1. Debt Burden (25 pts)
    debt_ratio = liabilities / gross
    debt_score = max(0, min(100, round((1.0 - min(1.0, debt_ratio * 2.0)) * 100)))

    # 2. Geographic / Asset Diversification (25 pts)
    market_epf = float(totals.get("market_and_epf_assets_inr") or 0.0)
    bs_assets = float(totals.get("balance_sheet_assets_inr") or 0.0)
    div_score = 80 if (market_epf > 0 and bs_assets > 0) else 65

    # 3. Data Quality & Reconciliation (25 pts)
    dq_issues = list_data_quality_issues(conn, user_id=user_id, status="OPEN")
    high_cnt = sum(1 for i in dq_issues if i.get("severity") == "HIGH")
    med_cnt = sum(1 for i in dq_issues if i.get("severity") == "MEDIUM")
    dq_score = max(20, 100 - (high_cnt * 8) - (med_cnt * 3))

    # 4. Goal & Nominee Readiness (25 pts)
    goals = list_goals_with_projections(conn, user_id=user_id)
    nominees = get_nominee_audit(conn, user_id=user_id)
    checked_assets = nominees["summary"]["checked_assets"]
    with_nom = nominees["summary"]["with_nominee"]
    nom_ratio = (with_nom / checked_assets) if checked_assets > 0 else 0.5
    goal_bonus = 30 if goals["summary"]["goals_count"] > 0 else 0
    readiness_score = min(100, round(nom_ratio * 70 + goal_bonus))

    overall = round((debt_score + div_score + dq_score + readiness_score) / 4.0)
    return {
        "overall_score": overall,
        "status": "COMPUTED",
        "disclaimer": "Explainable diagnostic score based on available local records. Missing asset disclosures or goals may affect component scores.",
        "components": [
            {
                "name": "Debt Burden",
                "score": debt_score,
                "reason": f"Liabilities are {round(debt_ratio * 100, 1)}% of gross assets.",
            },
            {
                "name": "Diversification",
                "score": div_score,
                "reason": "Evaluates balance across market equities, retirement, and fixed/physical assets.",
            },
            {
                "name": "Data Quality & Reconciliation",
                "score": dq_score,
                "reason": f"{high_cnt} high and {med_cnt} medium open data-quality issues.",
            },
            {
                "name": "Goals & Nominee Readiness",
                "score": readiness_score,
                "reason": f"{goals['summary']['goals_count']} goals configured; {with_nom}/{checked_assets} balance sheet assets have nominees.",
            },
        ],
    }
