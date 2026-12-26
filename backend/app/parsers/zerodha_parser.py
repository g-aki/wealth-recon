from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Dict, List, Optional

import openpyxl

from app.parsers.base import BasePlatformParser, ParsedStatement, register_parser


def _to_decimal(val: Any, default: Decimal = Decimal("0")) -> Decimal:
    if val is None or val == "":
        return default
    s = str(val).strip().replace(",", "")
    if not s or s.lower() in {"none", "null", "na", "-"}:
        return default
    try:
        return Decimal(s)
    except InvalidOperation:
        return default


def _clean_str(val: Any) -> Optional[str]:
    if val is None:
        return None
    s = str(val).strip()
    return s if s and s.lower() not in {"none", "null"} else None


def _classify_isin(symbol: str, isin: Optional[str]) -> str:
    s = symbol.upper()
    i = (isin or "").upper()
    if "NCD" in s or (i.startswith("INE") and len(i) >= 9 and i[7:9] in {"07", "08"}):
        return "Bond"
    if "ETF" in s or "BEES" in s or i.startswith("INF"):
        return "ETF"
    return "Equity"


class ZerodhaParser(BasePlatformParser):
    platform_name = "Zerodha"
    folder_names = ("zerodha",)
    supported_extensions = (".xlsx",)

    def parse(self, file_path: Path) -> ParsedStatement:
        wb = openpyxl.load_workbook(file_path, data_only=True)
        try:
            if "Equity" in wb.sheetnames and "Combined" in wb.sheetnames:
                return self._parse_holdings(wb)
            if "Equity" in wb.sheetnames:
                ws = wb["Equity"]
                preview = " ".join(
                    str(ws.cell(r, c).value or "")
                    for r in range(1, min(ws.max_row + 1, 20))
                    for c in range(1, min(ws.max_column + 1, 15))
                ).lower()
                if "tradebook" in preview or "trade id" in preview:
                    return self._parse_tradebook(ws)
            raise ValueError(f"Unrecognized Zerodha Excel format in {file_path.name}")
        finally:
            wb.close()

    def _parse_holdings(self, wb: openpyxl.Workbook) -> ParsedStatement:
        holdings: List[Dict[str, Any]] = []
        ws = wb["Equity"]

        as_of_date = None
        for r in range(1, 20):
            txt = " ".join(str(ws.cell(r, c).value or "") for c in range(1, 6))
            m = re.search(r"(\d{4}-\d{2}-\d{2})", txt)
            if m:
                as_of_date = m.group(1)
                break

        header_row = None
        col_idx: Dict[str, int] = {}
        for r in range(1, min(ws.max_row + 1, 30)):
            vals = [str(ws.cell(r, c).value or "").strip() for c in range(1, ws.max_column + 1)]
            if "Symbol" in vals and "ISIN" in vals and "Quantity Available" in vals:
                header_row = r
                col_idx = {v: i + 1 for i, v in enumerate(vals) if v}
                break

        if header_row is not None:
            for r in range(header_row + 1, ws.max_row + 1):
                symbol = _clean_str(ws.cell(r, col_idx["Symbol"]).value)
                isin = _clean_str(ws.cell(r, col_idx["ISIN"]).value)
                if not symbol or not isin:
                    continue
                qty = _to_decimal(ws.cell(r, col_idx["Quantity Available"]).value)
                avg_price = _to_decimal(ws.cell(r, col_idx["Average Price"]).value)
                prev_close = _to_decimal(ws.cell(r, col_idx["Previous Closing Price"]).value)
                invested = (qty * avg_price).quantize(Decimal("0.01"))
                current = (qty * prev_close).quantize(Decimal("0.01"))
                pnl = (current - invested).quantize(Decimal("0.01"))

                holdings.append(
                    {
                        "source_system": "Zerodha",
                        "asset_class": _classify_isin(symbol, isin),
                        "instrument_name": symbol,
                        "isin": isin,
                        "symbol": symbol,
                        "amc_or_exchange": _clean_str(ws.cell(r, col_idx["Sector"]).value) if "Sector" in col_idx else "NSE/BSE",
                        "category": _clean_str(ws.cell(r, col_idx["Sector"]).value) if "Sector" in col_idx else None,
                        "sub_category": None,
                        "folio_no": None,
                        "source_platform": "Zerodha",
                        "quantity": str(qty.quantize(Decimal("0.0001"))),
                        "avg_buy_price": str(avg_price.quantize(Decimal("0.0001"))),
                        "invested_value": str(invested),
                        "current_price": str(prev_close.quantize(Decimal("0.0001"))),
                        "current_value": str(current),
                        "unrealized_pnl": str(pnl),
                        "xirr_pct": None,
                        "as_of_date": as_of_date,
                    }
                )

        return ParsedStatement(
            statement_type="zerodha_stocks_holdings",
            holdings=holdings,
        )

    def _parse_tradebook(self, ws: openpyxl.worksheet.worksheet.Worksheet) -> ParsedStatement:
        period_start = None
        period_end = None
        for r in range(1, 20):
            txt = " ".join(str(ws.cell(r, c).value or "") for c in range(1, 6))
            m = re.search(r"(\d{4}-\d{2}-\d{2})\s+to\s+(\d{4}-\d{2}-\d{2})", txt)
            if m:
                period_start, period_end = m.group(1), m.group(2)
                break

        header_row = None
        col_idx: Dict[str, int] = {}
        for r in range(1, min(ws.max_row + 1, 25)):
            vals = [str(ws.cell(r, c).value or "").strip() for c in range(1, ws.max_column + 1)]
            if "Symbol" in vals and "ISIN" in vals and "Trade Date" in vals and "Trade Type" in vals:
                header_row = r
                col_idx = {v: i + 1 for i, v in enumerate(vals) if v}
                break

        if header_row is None:
            raise ValueError("Could not locate Zerodha Tradebook headers")

        transactions: List[Dict[str, Any]] = []
        for r in range(header_row + 1, ws.max_row + 1):
            symbol = _clean_str(ws.cell(r, col_idx["Symbol"]).value)
            isin = _clean_str(ws.cell(r, col_idx["ISIN"]).value)
            trade_date = _clean_str(ws.cell(r, col_idx["Trade Date"]).value)
            if not symbol or not isin or not trade_date:
                continue

            if isinstance(ws.cell(r, col_idx["Trade Date"]).value, datetime):
                exec_date = ws.cell(r, col_idx["Trade Date"]).value.strftime("%Y-%m-%d")
            else:
                exec_date = trade_date[:10]

            tx_type = (_clean_str(ws.cell(r, col_idx["Trade Type"]).value) or "BUY").upper()
            qty = _to_decimal(ws.cell(r, col_idx["Quantity"]).value)
            price = _to_decimal(ws.cell(r, col_idx["Price"]).value)
            gross_amt = (qty * price).quantize(Decimal("0.01"))

            transactions.append(
                {
                    "source_system": "Zerodha",
                    "asset_class": _classify_isin(symbol, isin),
                    "instrument_name": symbol,
                    "isin": isin,
                    "symbol": symbol,
                    "folio_no": None,
                    "transaction_type": "SELL" if tx_type == "SELL" else "BUY",
                    "quantity": str(qty.quantize(Decimal("0.0001"))),
                    "unit_price": str(price.quantize(Decimal("0.0001"))),
                    "gross_amount": str(gross_amt),
                    "exchange": _clean_str(ws.cell(r, col_idx["Exchange"]).value) or "NSE",
                    "external_order_id": _clean_str(ws.cell(r, col_idx["Order ID"]).value),
                    "execution_date": exec_date,
                    "order_status": "Executed",
                }
            )

        return ParsedStatement(
            statement_type="zerodha_eq_orders",
            transactions=transactions,
            period_start=period_start,
            period_end=period_end,
        )


register_parser(ZerodhaParser())
