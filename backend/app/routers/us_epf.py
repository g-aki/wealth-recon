from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.analytics import get_epf_summary, get_us_realized_capital_gains, load_epf_entries
from app.db import get_connection
from app.epf.epf_eligibility_engine import evaluate_epf_eligibility
from app.fx_rates import FxWarningCollector, get_fx_resolver, list_fx_rates, upsert_fx_rates

router = APIRouter()


class FxRatesUpsertRequest(BaseModel):
    currency: str = "USD"
    source: str = "SBI_TT"
    rates: List[Dict[str, Any]]


@router.get("/api/fx/rates")
def fx_rates_list(currency: str = Query(default="USD")):
    return {"currency": currency, "rates": list_fx_rates(currency=currency)}


@router.post("/api/fx/rates")
def fx_rates_upsert(req: FxRatesUpsertRequest):
    cnt = upsert_fx_rates(req.rates, currency=req.currency, source=req.source)
    return {"upserted": cnt, "currency": req.currency, "source": req.source}


@router.get("/api/us/portfolio")
def us_portfolio(
    user_id: int = Query(default=1),
    rate_type: str = Query(default="tt_buy"),
    default_fx_rate: float = Query(default=85.0),
):
    rt = "tt_sell" if rate_type == "tt_sell" else "tt_buy"
    fallback_dec = Decimal(str(default_fx_rate))
    fx = get_fx_resolver("USD")

    conn = get_connection()
    try:
        lots = conn.execute(
            """
            SELECT * FROM us_stock_lots
            WHERE user_id = ?
            ORDER BY acquired_date DESC, id DESC
            """,
            (user_id,),
        ).fetchall()

        total_inv = Decimal("0")
        total_cur = Decimal("0")
        total_pnl = Decimal("0")
        total_inv_inr = Decimal("0")
        total_cur_inr = Decimal("0")
        total_pnl_inr = Decimal("0")
        total_shares = Decimal("0")
        st_inv = Decimal("0")
        st_cur = Decimal("0")
        st_pnl = Decimal("0")
        st_inv_inr = Decimal("0")
        st_cur_inr = Decimal("0")
        lt_inv = Decimal("0")
        lt_cur = Decimal("0")
        lt_pnl = Decimal("0")
        lt_inv_inr = Decimal("0")
        lt_cur_inr = Decimal("0")

        today = date.today()
        fx_warnings = FxWarningCollector()
        cur_fx_rate, cur_fx_date, cur_fx_status = fx.resolve(today, rate_type=rt, default_rate=fallback_dec)
        fx_warnings.record("US portfolio current USD/INR", today, cur_fx_rate, cur_fx_date, cur_fx_status)
        try:
            cutoff_2yr = today.replace(year=today.year - 2)
        except ValueError:
            cutoff_2yr = date(today.year - 2, 2, 28)

        by_asset: dict = {}
        by_source: dict = {}
        positions_map: dict = {}
        out_lots: list = []

        for r in lots:
            qty = Decimal(str(r["quantity"]))
            inv = Decimal(str(r["cost_basis"]))
            cur = Decimal(str(r["market_value"]))
            pnl = Decimal(str(r["gain_loss"]))
            cur_price = Decimal(str(r["current_price"]))

            acq_raw = r["acquired_date"]
            acq_dt = acq_raw if isinstance(acq_raw, date) else date.fromisoformat(str(acq_raw)[:10])
            is_long_term = acq_dt <= cutoff_2yr
            india_hp = "Long Term" if is_long_term else "Short Term"

            acq_fx_rate, acq_fx_date, acq_fx_status = fx.resolve(acq_dt, rate_type="tt_buy", default_rate=fallback_dec)
            fx_warnings.record(f"US lot acquisition ({r['symbol']})", acq_dt, acq_fx_rate, acq_fx_date, acq_fx_status)
            inv_inr = (inv * acq_fx_rate).quantize(Decimal("0.01"))
            cur_inr = (cur * cur_fx_rate).quantize(Decimal("0.01"))
            pnl_inr = (cur_inr - inv_inr).quantize(Decimal("0.01"))

            lot_dict = dict(r)
            lot_dict["holding_period"] = india_hp
            lot_dict["acq_fx_rate"] = float(acq_fx_rate)
            lot_dict["acq_fx_date"] = acq_fx_date
            lot_dict["acq_fx_status"] = acq_fx_status
            lot_dict["cost_basis_inr"] = float(inv_inr)
            lot_dict["market_value_inr"] = float(cur_inr)
            lot_dict["gain_loss_inr"] = float(pnl_inr)
            out_lots.append(lot_dict)

            total_inv += inv
            total_cur += cur
            total_pnl += pnl
            total_inv_inr += inv_inr
            total_cur_inr += cur_inr
            total_pnl_inr += pnl_inr
            total_shares += qty

            if is_long_term:
                lt_inv += inv
                lt_cur += cur
                lt_pnl += pnl
                lt_inv_inr += inv_inr
                lt_cur_inr += cur_inr
            else:
                st_inv += inv
                st_cur += cur
                st_pnl += pnl
                st_inv_inr += inv_inr
                st_cur_inr += cur_inr

            ac = r["asset_class"]
            a_b = by_asset.setdefault(ac, {"asset_class": ac, "invested_usd": Decimal("0"), "current_usd": Decimal("0"), "pnl_usd": Decimal("0"), "invested_inr": Decimal("0"), "current_inr": Decimal("0"), "pnl_inr": Decimal("0"), "lots_count": 0})
            a_b["invested_usd"] += inv
            a_b["current_usd"] += cur
            a_b["pnl_usd"] += pnl
            a_b["invested_inr"] += inv_inr
            a_b["current_inr"] += cur_inr
            a_b["pnl_inr"] += pnl_inr
            a_b["lots_count"] += 1

            src = r["broker_platform"]
            s_b = by_source.setdefault(src, {"source": src, "invested_usd": Decimal("0"), "current_usd": Decimal("0"), "pnl_usd": Decimal("0"), "invested_inr": Decimal("0"), "current_inr": Decimal("0"), "pnl_inr": Decimal("0"), "lots_count": 0})
            s_b["invested_usd"] += inv
            s_b["current_usd"] += cur
            s_b["pnl_usd"] += pnl
            s_b["invested_inr"] += inv_inr
            s_b["current_inr"] += cur_inr
            s_b["pnl_inr"] += pnl_inr
            s_b["lots_count"] += 1

            pkey = (r["symbol"], r["asset_class"], r["broker_platform"])
            pos = positions_map.setdefault(
                pkey,
                {
                    "symbol": r["symbol"],
                    "instrument_name": r["instrument_name"],
                    "asset_class": r["asset_class"],
                    "broker_platform": r["broker_platform"],
                    "source_system": r["source_system"],
                    "quantity": Decimal("0"),
                    "cost_basis_usd": Decimal("0"),
                    "market_value_usd": Decimal("0"),
                    "gain_loss_usd": Decimal("0"),
                    "cost_basis_inr": Decimal("0"),
                    "market_value_inr": Decimal("0"),
                    "gain_loss_inr": Decimal("0"),
                    "current_price_usd": cur_price,
                    "latest_date": r["acquired_date"],
                    "lots_count": 0,
                    "st_value_usd": Decimal("0"),
                    "lt_value_usd": Decimal("0"),
                },
            )
            pos["quantity"] += qty
            pos["cost_basis_usd"] += inv
            pos["market_value_usd"] += cur
            pos["gain_loss_usd"] += pnl
            pos["cost_basis_inr"] += inv_inr
            pos["market_value_inr"] += cur_inr
            pos["gain_loss_inr"] += pnl_inr
            pos["lots_count"] += 1
            if is_long_term:
                pos["lt_value_usd"] += cur
            else:
                pos["st_value_usd"] += cur
            if str(r["acquired_date"]) >= str(pos["latest_date"]):
                pos["latest_date"] = r["acquired_date"]
                pos["current_price_usd"] = cur_price

        positions = []
        for p in positions_map.values():
            q = p["quantity"]
            cb = p["cost_basis_usd"]
            mv = p["market_value_usd"]
            gl = p["gain_loss_usd"]
            cb_inr = p["cost_basis_inr"]
            mv_inr = p["market_value_inr"]
            gl_inr = p["gain_loss_inr"]
            positions.append(
                {
                    "symbol": p["symbol"],
                    "instrument_name": p["instrument_name"],
                    "asset_class": p["asset_class"],
                    "broker_platform": p["broker_platform"],
                    "source_system": p["source_system"],
                    "quantity": float(q),
                    "avg_cost_usd": float((cb / q).quantize(Decimal("0.0001"))) if q > 0 else 0.0,
                    "current_price_usd": float(p["current_price_usd"]),
                    "cost_basis_usd": float(cb),
                    "market_value_usd": float(mv),
                    "gain_loss_usd": float(gl),
                    "gain_loss_pct": float(((gl / cb) * Decimal("100")).quantize(Decimal("0.01"))) if cb > 0 else 0.0,
                    "avg_cost_inr": float((cb_inr / q).quantize(Decimal("0.01"))) if q > 0 else 0.0,
                    "current_price_inr": float((p["current_price_usd"] * cur_fx_rate).quantize(Decimal("0.01"))),
                    "cost_basis_inr": float(cb_inr),
                    "market_value_inr": float(mv_inr),
                    "gain_loss_inr": float(gl_inr),
                    "lots_count": p["lots_count"],
                    "st_value_usd": float(p["st_value_usd"]),
                    "lt_value_usd": float(p["lt_value_usd"]),
                }
            )
        positions.sort(key=lambda x: x["market_value_usd"], reverse=True)

        asset_list = [
            {
                "asset_class": v["asset_class"],
                "invested_usd": float(v["invested_usd"]),
                "current_usd": float(v["current_usd"]),
                "pnl_usd": float(v["pnl_usd"]),
                "invested_inr": float(v["invested_inr"]),
                "current_inr": float(v["current_inr"]),
                "pnl_inr": float(v["pnl_inr"]),
                "pct_of_portfolio": float(((v["current_usd"] / total_cur) * Decimal("100")).quantize(Decimal("0.01"))) if total_cur > 0 else 0.0,
                "lots_count": v["lots_count"],
            }
            for v in by_asset.values()
        ]
        source_list = [
            {
                "source": v["source"],
                "invested_usd": float(v["invested_usd"]),
                "current_usd": float(v["current_usd"]),
                "pnl_usd": float(v["pnl_usd"]),
                "invested_inr": float(v["invested_inr"]),
                "current_inr": float(v["current_inr"]),
                "pnl_inr": float(v["pnl_inr"]),
                "pct_of_portfolio": float(((v["current_usd"] / total_cur) * Decimal("100")).quantize(Decimal("0.01"))) if total_cur > 0 else 0.0,
                "lots_count": v["lots_count"],
            }
            for v in by_source.values()
        ]

        div_rows = conn.execute(
            """
            SELECT id, source_system, symbol, instrument_name, transaction_type, gross_amount, execution_date
            FROM consolidated_transactions
            WHERE user_id = ? AND market = 'US' AND transaction_type IN ('DIVIDEND', 'TAX_WITHHOLDING')
            ORDER BY execution_date DESC, id DESC
            """,
            (user_id,),
        ).fetchall()

        div_gross_usd = Decimal("0")
        div_tax_usd = Decimal("0")
        div_gross_inr = Decimal("0")
        div_tax_inr = Decimal("0")
        div_count = 0
        div_tax_count = 0
        div_list = []

        for drow in div_rows:
            amt_usd = Decimal(str(drow["gross_amount"] or 0)).quantize(Decimal("0.01"))
            exec_raw = drow["execution_date"]
            exec_dt = exec_raw if isinstance(exec_raw, date) else date.fromisoformat(str(exec_raw)[:10])
            d_fx_rate, d_fx_date, d_fx_status = fx.resolve(exec_dt, rate_type="tt_buy", default_rate=fallback_dec)
            fx_warnings.record(f"US dividend ({drow['symbol'] or 'US_DIV'})", exec_dt, d_fx_rate, d_fx_date, d_fx_status)
            amt_inr = (amt_usd * d_fx_rate).quantize(Decimal("0.01"))

            if drow["transaction_type"] == "DIVIDEND":
                div_gross_usd += amt_usd
                div_gross_inr += amt_inr
                div_count += 1
            else:
                div_tax_usd += amt_usd
                div_tax_inr += amt_inr
                div_tax_count += 1

            div_list.append(
                {
                    "id": drow["id"],
                    "source_system": drow["source_system"],
                    "symbol": drow["symbol"] or "US_DIV",
                    "instrument_name": drow["instrument_name"],
                    "transaction_type": drow["transaction_type"],
                    "execution_date": exec_dt.isoformat(),
                    "amount_usd": float(amt_usd),
                    "fx_rate": float(d_fx_rate),
                    "fx_date": d_fx_date,
                    "fx_status": d_fx_status,
                    "amount_inr": float(amt_inr),
                }
            )

        return {
            "currency": "USD",
            "summary": {
                "total_invested_usd": float(total_inv),
                "current_value_usd": float(total_cur),
                "unrealized_pnl_usd": float(total_pnl),
                "pnl_pct": float(((total_pnl / total_inv) * Decimal("100")).quantize(Decimal("0.01"))) if total_inv > 0 else 0.0,
                "total_invested_inr": float(total_inv_inr),
                "current_value_inr": float(total_cur_inr),
                "unrealized_pnl_inr": float(total_pnl_inr),
                "pnl_pct_inr": float(((total_pnl_inr / total_inv_inr) * Decimal("100")).quantize(Decimal("0.01"))) if total_inv_inr > 0 else 0.0,
                "total_shares": float(total_shares),
                "positions_count": len(positions),
                "lots_count": len(lots),
                "st_invested_usd": float(st_inv),
                "st_current_usd": float(st_cur),
                "st_pnl_usd": float(st_pnl),
                "st_invested_inr": float(st_inv_inr),
                "st_current_inr": float(st_cur_inr),
                "st_pct": float(((st_cur / total_cur) * Decimal("100")).quantize(Decimal("0.01"))) if total_cur > 0 else 0.0,
                "lt_invested_usd": float(lt_inv),
                "lt_current_usd": float(lt_cur),
                "lt_pnl_usd": float(lt_pnl),
                "lt_invested_inr": float(lt_inv_inr),
                "lt_current_inr": float(lt_cur_inr),
                "lt_pct": float(((lt_cur / total_cur) * Decimal("100")).quantize(Decimal("0.01"))) if total_cur > 0 else 0.0,
                "cutoff_date": cutoff_2yr.isoformat(),
                "current_fx_rate": float(cur_fx_rate),
                "current_fx_date": cur_fx_date,
                "current_fx_status": cur_fx_status,
                "rate_type": rt,
            },
            "by_asset_class": asset_list,
            "by_source": source_list,
            "positions": positions,
            "lots": out_lots,
            "dividends_summary": {
                "gross_usd": float(div_gross_usd),
                "tax_withheld_usd": float(div_tax_usd),
                "net_usd": float(div_gross_usd - div_tax_usd),
                "gross_inr": float(div_gross_inr),
                "tax_withheld_inr": float(div_tax_inr),
                "net_inr": float(div_gross_inr - div_tax_inr),
                "count": div_count,
                "tax_count": div_tax_count,
            },
            "dividends": div_list,
            "realized_capital_gains": get_us_realized_capital_gains(
                conn, user_id, fx, fallback_dec, rate_type=rt
            ),
            "fx_warnings": fx_warnings.to_dict(),
        }
    finally:
        conn.close()


@router.get("/api/epf/summary")
def epf_summary(user_id: int = Query(default=1)):
    return get_epf_summary(user_id=user_id)


class EpfEligibilityRequest(BaseModel):
    user_id: int = 1
    calculation_date: Optional[str] = None
    declarations: Dict[str, Any] = {}


@router.post("/api/epf/eligibility")
def epf_eligibility(req: EpfEligibilityRequest):
    entries = load_epf_entries(user_id=req.user_id)
    calc_dt = date.fromisoformat(req.calculation_date) if req.calculation_date else date.today()
    return evaluate_epf_eligibility(
        entries=entries,
        as_of_date=calc_dt,
        member_declarations=req.declarations,
    )


@router.get("/api/epf/eligibility")
def epf_eligibility_get(user_id: int = Query(default=1), calculation_date: Optional[str] = Query(default=None)):
    entries = load_epf_entries(user_id=user_id)
    calc_dt = date.fromisoformat(calculation_date) if calculation_date else date.today()
    return evaluate_epf_eligibility(
        entries=entries,
        as_of_date=calc_dt,
        member_declarations={},
    )
