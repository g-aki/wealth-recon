from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from decimal import Decimal
import logging
from typing import Any, Dict, List, Optional

from app.fx_rates import FxWarningCollector, get_fx_resolver
from app.salary.analytics import indian_fy_label

logger = logging.getLogger(__name__)


def _fy_sort_key(fy: str) -> int:
    try:
        return int(fy.split()[1].split("-")[0])
    except Exception:
        return 0


def reconcile_salary_rsu_with_us_stocks(
    records: List[Dict[str, Any]],
    components: List[Dict[str, Any]],
    us_lots: List[Dict[str, Any]],
    fx_resolver=None,
    default_usd_inr: float = 85.0,
) -> Dict[str, Any]:
    """Reconcile payslip RSU/ESPP perquisites against us_stock_lots (Foreign Stocks)."""
    if fx_resolver is None:
        try:
            fx_resolver = get_fx_resolver()
        except Exception as exc:
            logger.warning("Failed to load FX resolver for RSU reconciliation; using default rate %.2f: %s", default_usd_inr, exc)
            fx_resolver = None

    rec_map = {int(r["id"]): r for r in records if r.get("id") is not None}
    sal_by_period: Dict[str, Dict[str, Any]] = {}
    espp_ded_by_period: Dict[str, float] = defaultdict(float)

    for c in components:
        rid = int(c.get("salary_record_id") or 0)
        if rid not in rec_map:
            continue
        ctype = str(c.get("component_type") or "").upper()
        cat = str(c.get("category") or "")
        r = rec_map[rid]
        period = str(r.get("pay_period") or "")
        if not period:
            continue
        amt = float(c.get("amount") or 0)
        if ctype == "DEDUCTION" and cat == "espp_deduction":
            espp_ded_by_period[period] += amt
            continue
        if ctype != "STATUTORY_SUMMARY":
            continue
        if cat not in ("rsu_perquisite_value", "espp_perquisite_value", "rsu_withholding_tax", "rsu_withholding_adjustment"):
            continue
        yr, mo = int(r.get("payslip_year") or 0), int(r.get("payslip_month") or 0)
        b = sal_by_period.setdefault(
            period,
            {
                "pay_period": period,
                "financial_year": indian_fy_label(yr, mo) if yr and mo else "Unknown",
                "employer_name": str(r.get("employer_name") or ""),
                "payslip_rsu_inr": 0.0,
                "payslip_espp_taxable_inr": 0.0,
                "payslip_rsu_tax_inr": 0.0,
                "payslip_rsu_adj_inr": 0.0,
            },
        )
        amt = float(c.get("amount") or 0)
        if cat == "rsu_perquisite_value":
            b["payslip_rsu_inr"] += amt
        elif cat == "espp_perquisite_value":
            b["payslip_espp_taxable_inr"] += amt
        elif cat == "rsu_withholding_tax":
            b["payslip_rsu_tax_inr"] += amt
        elif cat == "rsu_withholding_adjustment":
            b["payslip_rsu_adj_inr"] += amt

    lots_by_period: Dict[str, Dict[str, Any]] = {}
    fx_warnings = FxWarningCollector()
    for lot in us_lots:
        acq_str = str(lot.get("acquired_date") or "")[:10]
        try:
            dt = datetime.strptime(acq_str, "%Y-%m-%d").date()
        except Exception as exc:
            logger.warning("Skipping US lot with invalid acquired_date %r in RSU reconciliation: %s", acq_str, exc)
            continue
        period = f"{dt.year:04d}-{dt.month:02d}"
        fy = indian_fy_label(dt.year, dt.month)
        rate = default_usd_inr
        if fx_resolver is not None:
            try:
                rate_dec, matched_dt, match_status = fx_resolver.resolve(dt, "tt_buy", Decimal(str(default_usd_inr)))
                rate = float(rate_dec)
                fx_warnings.record(f"RSU recon lot ({lot.get('symbol') or 'US'})", dt, rate_dec, matched_dt, match_status)
            except Exception as exc:
                logger.warning("FX resolution failed for US lot acquired on %s; using default %.2f: %s", dt, default_usd_inr, exc)
                rate = default_usd_inr
                fx_warnings.record(f"RSU recon lot ({lot.get('symbol') or 'US'})", dt, rate, None, "DEFAULT_FALLBACK")
        else:
            fx_warnings.record(f"RSU recon lot ({lot.get('symbol') or 'US'})", dt, rate, None, "DEFAULT_FALLBACK")

        cost_usd = float(lot.get("cost_basis") or 0)
        cost_inr = cost_usd * rate
        qty = float(lot.get("quantity") or 0)
        src = str(lot.get("share_source") or lot.get("source_system") or "").upper()
        sym = str(lot.get("symbol") or "")

        b = lots_by_period.setdefault(
            period,
            {
                "pay_period": period,
                "financial_year": fy,
                "symbols": set(),
                "rsu_qty": 0.0,
                "rsu_usd": 0.0,
                "rsu_inr": 0.0,
                "espp_qty": 0.0,
                "espp_usd": 0.0,
                "espp_inr": 0.0,
                "fx_rates": [],
            },
        )
        if sym:
            b["symbols"].add(sym)
        b["fx_rates"].append(rate)
        if "ESPP" in src:
            b["espp_qty"] += qty
            b["espp_usd"] += cost_usd
            b["espp_inr"] += cost_inr
        else:
            b["rsu_qty"] += qty
            b["rsu_usd"] += cost_usd
            b["rsu_inr"] += cost_inr

    all_periods = sorted(set(sal_by_period.keys()) | set(lots_by_period.keys()), reverse=True)
    monthly_rows: List[Dict[str, Any]] = []
    fy_agg: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {
            "payslip_rsu_inr": 0.0,
            "payslip_rsu_tax_inr": 0.0,
            "us_lots_rsu_usd": 0.0,
            "us_lots_rsu_inr": 0.0,
            "payslip_espp_taxable_inr": 0.0,
            "us_lots_espp_usd": 0.0,
            "us_lots_espp_inr": 0.0,
            "months_count": 0,
        }
    )

    counts = {"matched": 0, "sell_to_cover_variance": 0, "variance": 0, "payslip_only": 0, "us_lots_only": 0}

    for per in all_periods:
        sp = sal_by_period.get(per)
        lp = lots_by_period.get(per)
        fy = (sp or lp)["financial_year"]  # type: ignore[index]

        p_rsu = round(sp["payslip_rsu_inr"], 2) if sp else 0.0
        p_espp_tax = round(sp["payslip_espp_taxable_inr"], 2) if sp else 0.0
        p_rsu_tax = round(sp["payslip_rsu_tax_inr"], 2) if sp else 0.0
        p_rsu_adj = round(sp["payslip_rsu_adj_inr"], 2) if sp else 0.0

        l_rsu_usd = round(lp["rsu_usd"], 2) if lp else 0.0
        l_rsu_inr = round(lp["rsu_inr"], 2) if lp else 0.0
        l_espp_usd = round(lp["espp_usd"], 2) if lp else 0.0
        l_espp_inr = round(lp["espp_inr"], 2) if lp else 0.0
        avg_fx = round(sum(lp["fx_rates"]) / len(lp["fx_rates"]), 2) if lp and lp["fx_rates"] else None
        syms = ", ".join(sorted(lp["symbols"])) if lp else "-"

        diff_inr = round(p_rsu - l_rsu_inr, 2)
        net_after_tax_inr = round(p_rsu - p_rsu_tax, 2)
        post_tax_diff_inr = round(net_after_tax_inr - l_rsu_inr, 2)
        net_diff = abs(post_tax_diff_inr)

        # Rolling 6-month ESPP payroll deductions ending in `per` (when ESPP purchase occurred)
        espp_6m_ded = 0.0
        if l_espp_inr > 0 or p_espp_tax > 0:
            try:
                p_dt = datetime.strptime(per + "-01", "%Y-%m-%d")
                for offset in range(6):
                    m_tot = (p_dt.year * 12 + (p_dt.month - 1)) - offset
                    oy, om = divmod(m_tot, 12)
                    espp_6m_ded += espp_ded_by_period.get(f"{oy:04d}-{om + 1:02d}", 0.0)
            except Exception as exc:
                logger.warning("Invalid pay period %r when computing 6-month ESPP deductions: %s", per, exc)
        espp_6m_ded = round(espp_6m_ded, 2)

        if p_rsu == 0 and p_espp_tax == 0 and p_rsu_tax == 0 and l_rsu_inr == 0 and l_espp_inr == 0:
            continue

        if p_rsu == 0 and p_espp_tax == 0 and (l_rsu_inr > 0 or l_espp_inr > 0):
            status = "US_LOTS_ONLY"
            counts["us_lots_only"] += 1
        elif (p_rsu > 0 or p_espp_tax > 0) and l_rsu_inr == 0 and l_espp_inr == 0:
            status = "PAYSLIP_ONLY"
            counts["payslip_only"] += 1
        elif p_rsu > 0 and abs(diff_inr) <= max(5000.0, p_rsu * 0.05):
            status = "MATCHED"
            counts["matched"] += 1
        elif p_rsu > 0 and p_rsu_tax > 0 and net_diff <= max(10000.0, p_rsu * 0.08):
            # US stock lots reflect net shares held after sell-to-cover tax withholding
            status = "SELL_TO_COVER_VARIANCE"
            counts["sell_to_cover_variance"] += 1
        elif p_rsu == 0 and p_espp_tax > 0 and l_espp_inr > 0:
            status = "MATCHED"
            counts["matched"] += 1
        else:
            status = "VARIANCE"
            counts["variance"] += 1

        monthly_rows.append(
            {
                "pay_period": per,
                "financial_year": fy,
                "employer_name": sp["employer_name"] if sp else "-",
                "symbols": syms,
                "payslip_rsu_inr": p_rsu,
                "payslip_rsu_tax_inr": p_rsu_tax,
                "payslip_rsu_adj_inr": p_rsu_adj,
                "payslip_net_rsu_after_tax_inr": net_after_tax_inr,
                "post_tax_rsu_diff_inr": post_tax_diff_inr,
                "us_lots_rsu_usd": l_rsu_usd,
                "us_lots_rsu_inr": l_rsu_inr,
                "rsu_diff_inr": diff_inr,
                "payslip_espp_taxable_inr": p_espp_tax,
                "payslip_espp_6m_deductions_inr": espp_6m_ded,
                "us_lots_espp_usd": l_espp_usd,
                "us_lots_espp_inr": l_espp_inr,
                "espp_diff_inr": round(espp_6m_ded - l_espp_inr, 2) if l_espp_inr > 0 else 0.0,
                "avg_fx_rate": avg_fx,
                "status": status,
            }
        )

        fyb = fy_agg[fy]
        fyb["payslip_rsu_inr"] += p_rsu
        fyb["payslip_rsu_tax_inr"] += p_rsu_tax
        fyb["us_lots_rsu_usd"] += l_rsu_usd
        fyb["us_lots_rsu_inr"] += l_rsu_inr
        fyb["payslip_espp_taxable_inr"] += p_espp_tax
        fyb["us_lots_espp_usd"] += l_espp_usd
        fyb["us_lots_espp_inr"] += l_espp_inr
        fyb["months_count"] += 1

    fy_summary = []
    for fy_k in sorted(fy_agg.keys(), key=_fy_sort_key, reverse=True):
        b = fy_agg[fy_k]
        fy_summary.append(
            {
                "financial_year": fy_k,
                "months_count": b["months_count"],
                "payslip_rsu_inr": round(b["payslip_rsu_inr"], 2),
                "payslip_rsu_tax_inr": round(b["payslip_rsu_tax_inr"], 2),
                "us_lots_rsu_usd": round(b["us_lots_rsu_usd"], 2),
                "us_lots_rsu_inr": round(b["us_lots_rsu_inr"], 2),
                "rsu_diff_inr": round(b["payslip_rsu_inr"] - b["us_lots_rsu_inr"], 2),
                "payslip_espp_taxable_inr": round(b["payslip_espp_taxable_inr"], 2),
                "us_lots_espp_usd": round(b["us_lots_espp_usd"], 2),
                "us_lots_espp_inr": round(b["us_lots_espp_inr"], 2),
            }
        )

    return {
        "summary": {
            **counts,
            "total_payslip_rsu_inr": round(sum(r["payslip_rsu_inr"] for r in monthly_rows), 2),
            "total_payslip_rsu_tax_inr": round(sum(r["payslip_rsu_tax_inr"] for r in monthly_rows), 2),
            "total_us_lots_rsu_inr": round(sum(r["us_lots_rsu_inr"] for r in monthly_rows), 2),
            "total_us_lots_rsu_usd": round(sum(r["us_lots_rsu_usd"] for r in monthly_rows), 2),
            "total_payslip_espp_taxable_inr": round(sum(r["payslip_espp_taxable_inr"] for r in monthly_rows), 2),
            "total_us_lots_espp_inr": round(sum(r["us_lots_espp_inr"] for r in monthly_rows), 2),
        },
        "fy_summary": fy_summary,
        "items": monthly_rows,
        "fx_warnings": fx_warnings.to_dict(),
    }


def get_salary_rsu_reconciliation(
    conn,
    user_id: int,
    employer_id: Optional[int] = None,
    fy: Optional[str] = None,
    year: Optional[int] = None,
    start_period: Optional[str] = None,
    end_period: Optional[str] = None,
) -> Dict[str, Any]:
    all_records = conn.execute(
        """
        SELECT r.*, e.employer_name
        FROM salary_records r
        JOIN salary_employers e ON e.id = r.employer_id
        WHERE r.user_id = ?
        ORDER BY r.payslip_year DESC, r.payslip_month DESC
        """,
        (user_id,),
    ).fetchall()
    records = []
    for r in all_records:
        if employer_id is not None and int(r.get("employer_id") or 0) != employer_id:
            continue
        yr, mo = int(r.get("payslip_year") or 0), int(r.get("payslip_month") or 0)
        if fy and indian_fy_label(yr, mo) != fy:
            continue
        if year is not None and yr != year:
            continue
        per = str(r.get("pay_period") or "")
        if start_period and per < start_period:
            continue
        if end_period and per > end_period:
            continue
        records.append(r)

    components = conn.execute(
        "SELECT * FROM salary_components WHERE user_id = ? AND (component_type = 'STATUTORY_SUMMARY' OR (component_type = 'DEDUCTION' AND category = 'espp_deduction'))",
        (user_id,),
    ).fetchall()
    all_lots = conn.execute(
        "SELECT symbol, share_source, source_system, acquired_date, quantity, cost_basis FROM us_stock_lots WHERE user_id = ?",
        (user_id,),
    ).fetchall()
    filtered_lots = []
    for lot in all_lots:
        acq = str(lot.get("acquired_date") or "")[:10]
        try:
            dt = datetime.strptime(acq, "%Y-%m-%d")
        except Exception:
            continue
        per = f"{dt.year:04d}-{dt.month:02d}"
        if fy and indian_fy_label(dt.year, dt.month) != fy:
            continue
        if year is not None and dt.year != year:
            continue
        if start_period and per < start_period:
            continue
        if end_period and per > end_period:
            continue
        filtered_lots.append(lot)

    return reconcile_salary_rsu_with_us_stocks(records, components, filtered_lots)
