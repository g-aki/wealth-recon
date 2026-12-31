"""Phase 3A: Unified Dividend Analytics & Stock Compensation (RSU/ESPP) Analytics."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
import logging
from typing import Any, Dict, List

from app.fx_rates import FxWarningCollector, get_fx_resolver

logger = logging.getLogger(__name__)
DEFAULT_USD_INR_RATE = Decimal("85.00")


def _r2(val: Decimal) -> float:
    return float(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _r4(val: Decimal) -> float:
    return float(val.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))


def _indian_fy(d_str: str) -> str:
    try:
        dt = datetime.strptime(d_str[:10], "%Y-%m-%d").date()
    except Exception:
        return "Unknown"
    start_year = dt.year if dt.month >= 4 else dt.year - 1
    return f"FY {start_year}-{str(start_year + 1)[-2:]}"


def compute_dividend_summary(
    tx_rows: List[Dict[str, Any]],
    fx_resolver=None,
) -> Dict[str, Any]:
    """Pure dividend & withholding-tax aggregator across Indian and US statements."""
    by_fy: Dict[str, Dict[str, Decimal]] = {}
    by_instrument: Dict[str, Dict[str, Any]] = {}
    events: List[Dict[str, Any]] = []
    fx_warnings = FxWarningCollector()

    total_in_gross = Decimal("0")
    total_us_gross_usd = Decimal("0")
    total_us_wht_usd = Decimal("0")
    total_inr_net = Decimal("0")

    for r in tx_rows:
        ttype = str(r.get("transaction_type") or "").upper()
        if ttype not in ("DIVIDEND", "TAX_WITHHOLDING"):
            continue
        market = str(r.get("market") or "IN").upper()
        currency = str(r.get("currency") or ("USD" if market == "US" else "INR")).upper()
        exec_date = str(r.get("execution_date") or "")
        fy = _indian_fy(exec_date)
        inst = str(r.get("instrument_name") or r.get("symbol") or "Unknown")
        amt = Decimal(str(r.get("gross_amount") or 0))

        rate = Decimal("1")
        fx_status = "EXACT"
        if currency == "USD" and fx_resolver is not None:
            try:
                d_obj = datetime.strptime(exec_date[:10], "%Y-%m-%d").date()
                resolved_rate, matched_date, match_status = fx_resolver.resolve(
                    d_obj, "tt_buy", DEFAULT_USD_INR_RATE
                )
                rate = Decimal(str(resolved_rate))
                fx_status = match_status
                fx_warnings.record(f"Dividend ({inst})", d_obj, resolved_rate, matched_date, match_status)
            except Exception as exc:
                logger.warning(
                    "Falling back to default USD/INR rate for dividend on %s: %s",
                    exec_date,
                    exc,
                )
                rate = DEFAULT_USD_INR_RATE
                fx_status = "DEFAULT_FALLBACK"
                fx_warnings.record(f"Dividend ({inst})", exec_date, rate, None, fx_status)
        elif currency == "USD":
            rate = DEFAULT_USD_INR_RATE
            fx_status = "DEFAULT_FALLBACK"
            fx_warnings.record(f"Dividend ({inst})", exec_date, rate, None, fx_status)

        amt_inr = amt * rate

        fy_bucket = by_fy.setdefault(
            fy,
            {"gross_inr": Decimal("0"), "tax_withheld_inr": Decimal("0"), "net_inr": Decimal("0")},
        )
        inst_key = f"{market}:{inst}"
        inst_bucket = by_instrument.setdefault(
            inst_key,
            {
                "instrument_name": inst,
                "market": market,
                "currency": currency,
                "gross_native": Decimal("0"),
                "tax_withheld_native": Decimal("0"),
                "net_native": Decimal("0"),
                "net_inr": Decimal("0"),
                "events_count": 0,
            },
        )

        if ttype == "DIVIDEND":
            fy_bucket["gross_inr"] += amt_inr
            fy_bucket["net_inr"] += amt_inr
            inst_bucket["gross_native"] += amt
            inst_bucket["net_native"] += amt
            inst_bucket["net_inr"] += amt_inr
            inst_bucket["events_count"] += 1
            total_inr_net += amt_inr
            if currency == "USD":
                total_us_gross_usd += amt
            else:
                total_in_gross += amt
        else:  # TAX_WITHHOLDING (+ve = withheld tax, -ve = refund/adjustment)
            fy_bucket["tax_withheld_inr"] += amt_inr
            fy_bucket["net_inr"] -= amt_inr
            inst_bucket["tax_withheld_native"] += amt
            inst_bucket["net_native"] -= amt
            inst_bucket["net_inr"] -= amt_inr
            total_inr_net -= amt_inr
            if currency == "USD":
                total_us_wht_usd += amt

        events.append(
            {
                "execution_date": exec_date,
                "financial_year": fy,
                "market": market,
                "currency": currency,
                "instrument_name": inst,
                "transaction_type": ttype,
                "amount_native": _r2(amt),
                "fx_rate": _r4(rate),
                "fx_status": fx_status,
                "amount_inr": _r2(amt_inr),
                "source_system": r.get("source_system"),
            }
        )

    fy_list = [
        {
            "financial_year": k,
            "gross_inr": _r2(v["gross_inr"]),
            "tax_withheld_inr": _r2(v["tax_withheld_inr"]),
            "net_inr": _r2(v["net_inr"]),
        }
        for k, v in sorted(by_fy.items(), reverse=True)
    ]

    inst_list = sorted(
        [
            {
                **v,
                "gross_native": _r2(v["gross_native"]),
                "tax_withheld_native": _r2(v["tax_withheld_native"]),
                "net_native": _r2(v["net_native"]),
                "net_inr": _r2(v["net_inr"]),
            }
            for v in by_instrument.values()
        ],
        key=lambda x: x["net_inr"],
        reverse=True,
    )

    return {
        "summary": {
            "india_gross_inr": _r2(total_in_gross),
            "us_gross_usd": _r2(total_us_gross_usd),
            "us_withholding_tax_usd": _r2(total_us_wht_usd),
            "us_net_usd": _r2(total_us_gross_usd - total_us_wht_usd),
            "total_net_inr": _r2(total_inr_net),
            "events_count": len(events),
        },
        "by_financial_year": fy_list,
        "by_instrument": inst_list,
        "events": events,
        "fx_warnings": fx_warnings.to_dict(),
    }


def get_dividend_analytics(conn, user_id: int) -> Dict[str, Any]:
    rows = [
        dict(r)
        for r in conn.execute(
            """
            SELECT source_system, instrument_name, symbol, transaction_type,
                   gross_amount, execution_date, market, currency
            FROM consolidated_transactions
            WHERE user_id = ? AND transaction_type IN ('DIVIDEND', 'TAX_WITHHOLDING')
            ORDER BY execution_date DESC, id DESC
            """,
            (user_id,),
        ).fetchall()
    ]
    # Also include bank statement dividend credits not already in consolidated_transactions
    seen_in_dates = {
        (str(r["execution_date"])[:10], round(abs(float(r["gross_amount"] or 0)), 2))
        for r in rows
        if r.get("market") == "IN" and r.get("transaction_type") == "DIVIDEND"
    }
    bank_divs = conn.execute(
        """
        SELECT bank_name, transaction_date, narration, credit
        FROM bank_transactions
        WHERE user_id = ? AND category = 'DIVIDEND' AND credit > 0
        ORDER BY transaction_date DESC, id DESC
        """,
        (user_id,),
    ).fetchall()
    for b in bank_divs:
        dt_str = str(b["transaction_date"])[:10]
        amt = round(float(b["credit"] or 0), 2)
        if (dt_str, amt) in seen_in_dates:
            continue
        rows.append(
            {
                "source_system": b["bank_name"],
                "instrument_name": (b["narration"] or "Bank Dividend Credit")[:60],
                "symbol": None,
                "transaction_type": "DIVIDEND",
                "gross_amount": amt,
                "execution_date": dt_str,
                "market": "IN",
                "currency": "INR",
            }
        )
    resolver = get_fx_resolver()
    return compute_dividend_summary(rows, fx_resolver=resolver)


def compute_stock_comp_summary(lots: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Summarize RSU & ESPP holdings, cost basis, market value, concentration, and FY vesting."""
    comp_symbols = {
        str(l.get("symbol") or "UNKNOWN")
        for l in lots
        if (
            "ESPP" in str(l.get("share_source") or l.get("asset_class") or "").upper()
            or str(l.get("share_source") or "").upper() in ("SP", "RS", "DO", "RSU")
        )
    }

    rsu_lots = []
    espp_lots = []
    other_lots = []
    by_fy: Dict[str, Dict[str, float]] = {}
    by_symbol: Dict[str, Dict[str, float]] = {}

    for lot in lots:
        src = str(lot.get("share_source") or lot.get("asset_class") or "").upper()
        aclass = str(lot.get("asset_class") or "").upper()
        sym = str(lot.get("symbol") or "UNKNOWN")
        qty = float(lot.get("quantity") or 0)
        cost = float(lot.get("cost_basis") or 0)
        val = float(lot.get("market_value") or 0)
        gain = float(lot.get("gain_loss") or (val - cost))
        acq = str(lot.get("acquired_date") or "")
        fy = _indian_fy(acq)

        is_espp = "ESPP" in src or src == "SP"
        is_rsu = "RSU" in src or src in ("RS", "DO") or (src == "BROKERAGE" and aclass == "EQUITY" and sym in comp_symbols)

        if is_espp:
            espp_lots.append(lot)
        elif is_rsu:
            rsu_lots.append(lot)
        else:
            other_lots.append(lot)

        if is_rsu or is_espp:
            fy_b = by_fy.setdefault(fy, {"rsu_cost_usd": 0.0, "espp_cost_usd": 0.0, "market_value_usd": 0.0})
            if is_rsu:
                fy_b["rsu_cost_usd"] += cost
            else:
                fy_b["espp_cost_usd"] += cost
            fy_b["market_value_usd"] += val

            sym_b = by_symbol.setdefault(sym, {"quantity": 0.0, "cost_basis_usd": 0.0, "market_value_usd": 0.0, "gain_loss_usd": 0.0})
            sym_b["quantity"] += qty
            sym_b["cost_basis_usd"] += cost
            sym_b["market_value_usd"] += val
            sym_b["gain_loss_usd"] += gain

    comp_lots = rsu_lots + espp_lots
    total_cost = sum(float(l.get("cost_basis") or 0) for l in comp_lots)
    total_val = sum(float(l.get("market_value") or 0) for l in comp_lots)
    total_gain = total_val - total_cost

    return {
        "summary": {
            "rsu_lots_count": len(rsu_lots),
            "espp_lots_count": len(espp_lots),
            "rsu_market_value_usd": round(sum(float(l.get("market_value") or 0) for l in rsu_lots), 2),
            "espp_market_value_usd": round(sum(float(l.get("market_value") or 0) for l in espp_lots), 2),
            "total_comp_cost_basis_usd": round(total_cost, 2),
            "total_comp_market_value_usd": round(total_val, 2),
            "total_comp_unrealized_gain_usd": round(total_gain, 2),
        },
        "by_financial_year": [
            {
                "financial_year": k,
                "rsu_cost_usd": round(v["rsu_cost_usd"], 2),
                "espp_cost_usd": round(v["espp_cost_usd"], 2),
                "market_value_usd": round(v["market_value_usd"], 2),
            }
            for k, v in sorted(by_fy.items(), reverse=True)
        ],
        "by_symbol": [
            {
                "symbol": k,
                "quantity": round(v["quantity"], 6),
                "cost_basis_usd": round(v["cost_basis_usd"], 2),
                "market_value_usd": round(v["market_value_usd"], 2),
                "gain_loss_usd": round(v["gain_loss_usd"], 2),
            }
            for k, v in sorted(by_symbol.items(), key=lambda kv: kv[1]["market_value_usd"], reverse=True)
        ],
    }


def get_stock_comp_analytics(conn, user_id: int) -> Dict[str, Any]:
    rows = [
        dict(r)
        for r in conn.execute(
            """
            SELECT symbol, instrument_name, asset_class, share_source,
                   acquired_date, grant_date, quantity, cost_basis, market_value, gain_loss
            FROM us_stock_lots
            WHERE user_id = ?
            ORDER BY acquired_date DESC, id DESC
            """,
            (user_id,),
        ).fetchall()
    ]
    return compute_stock_comp_summary(rows)
