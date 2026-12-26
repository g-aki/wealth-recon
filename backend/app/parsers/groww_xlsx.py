from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Dict, List, Optional

import openpyxl

from app.parsers.base import BasePlatformParser, ParsedStatement, register_parser


def _to_decimal(val: Any, default: Optional[Decimal] = Decimal("0")) -> Optional[Decimal]:
    if val is None:
        return default
    s = str(val).strip().replace(",", "").replace("%", "")
    if not s or s.lower() in {"none", "null", "na", "n/a", "-"}:
        return default
    try:
        return Decimal(s)
    except InvalidOperation:
        return default


def _clean_str(val: Any) -> Optional[str]:
    if val is None:
        return None
    s = str(val).strip()
    if not s or s.lower() in {"none", "null", "n/a"}:
        return None
    return s


def _parse_date(val: Any) -> str:
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%d")
    s = str(val or "").strip()
    for fmt in ("%d %b %Y", "%d-%m-%Y %I:%M %p", "%d-%m-%Y %H:%M:%S", "%d-%m-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return s


def _classify_equity_instrument(name: Optional[str], isin: Optional[str]) -> str:
    n = (name or "").upper()
    i = (isin or "").upper()
    # Indian ISINs: INE + 3-char issuer + 1-char series/type + 2-char security type (07/08 = Debt/NCD/Bond)
    if "NCD" in n or (i.startswith("INE") and len(i) >= 9 and i[7:9] in {"07", "08"}):
        return "Bond"
    if "ETF" in n or i.startswith("INF"):
        return "ETF"
    return "Equity"


def _find_header_row(ws: openpyxl.worksheet.worksheet.Worksheet, expected_cols: List[str]) -> int:
    expected_lower = [c.lower() for c in expected_cols]
    for r in range(1, ws.max_row + 1):
        row_vals = [str(ws.cell(r, c).value or "").strip().lower() for c in range(1, ws.max_column + 1)]
        if all(col in row_vals for col in expected_lower):
            return r
    raise ValueError(f"Could not find expected header columns {expected_cols} in sheet {ws.title}")


def detect_statement_type(ws: openpyxl.worksheet.worksheet.Worksheet) -> str:
    preview = " ".join(
        str(ws.cell(r, c).value or "")
        for r in range(1, min(ws.max_row + 1, 25))
        for c in range(1, min(ws.max_column + 1, 13))
    ).lower()
    if "scheme name" in preview and "folio no." in preview:
        return "groww_mf_holdings"
    if "scheme name" in preview and "transaction type" in preview and "nav" in preview:
        return "groww_mf_orders"
    if "stock name" in preview and "average buy price" in preview and "closing price" in preview:
        return "groww_stocks_holdings"
    if "stock name" in preview and "exchange order id" in preview:
        return "groww_stocks_orders"
    if "segment type" in preview and "voucher no." in preview and "debit (rs.)" in preview:
        return "groww_fund_ledger"
    raise ValueError(f"Unrecognized Groww Excel format in sheet '{ws.title}'")


def parse_groww_xlsx(file_path: Path) -> ParsedStatement:
    wb = openpyxl.load_workbook(file_path, data_only=True)
    try:
        ws = wb[wb.sheetnames[0]]
        stmt_type = detect_statement_type(ws)

        if stmt_type == "groww_mf_holdings":
            return _parse_mf_holdings(ws)
        if stmt_type == "groww_mf_orders":
            return _parse_mf_orders(ws)
        if stmt_type == "groww_stocks_holdings":
            return _parse_stocks_holdings(ws)
        if stmt_type == "groww_stocks_orders":
            return _parse_stocks_orders(ws)
        if stmt_type == "groww_fund_ledger":
            return _parse_fund_ledger(ws)
        raise ValueError(f"Unsupported statement type: {stmt_type}")
    finally:
        wb.close()


def _parse_mf_holdings(ws: openpyxl.worksheet.worksheet.Worksheet) -> ParsedStatement:
    as_of_date = None
    for r in range(1, 22):
        val = str(ws.cell(r, 1).value or "")
        m = re.search(r"(\d{4}-\d{2}-\d{2})", val)
        if m:
            as_of_date = m.group(1)
            break

    header_row = _find_header_row(ws, ["Scheme Name", "AMC", "Units", "Invested Value", "Current Value"])
    headers = [str(ws.cell(header_row, c).value or "").strip() for c in range(1, ws.max_column + 1)]
    col_idx = {h: i + 1 for i, h in enumerate(headers) if h}

    holdings: List[Dict[str, Any]] = []
    for r in range(header_row + 1, ws.max_row + 1):
        scheme = _clean_str(ws.cell(r, col_idx["Scheme Name"]).value)
        if not scheme:
            continue
        units = _to_decimal(ws.cell(r, col_idx["Units"]).value)
        invested = _to_decimal(ws.cell(r, col_idx["Invested Value"]).value)
        current = _to_decimal(ws.cell(r, col_idx["Current Value"]).value)
        returns = _to_decimal(ws.cell(r, col_idx["Returns"]).value)
        xirr = _to_decimal(ws.cell(r, col_idx["XIRR"]).value, default=None)

        avg_nav = (invested / units).quantize(Decimal("0.0001")) if units and units > 0 else Decimal("0")
        cur_nav = (current / units).quantize(Decimal("0.0001")) if units and units > 0 else Decimal("0")

        holdings.append(
            {
                "source_system": "Groww",
                "asset_class": "Mutual Fund",
                "instrument_name": scheme,
                "isin": None,
                "symbol": None,
                "amc_or_exchange": _clean_str(ws.cell(r, col_idx["AMC"]).value),
                "category": _clean_str(ws.cell(r, col_idx["Category"]).value),
                "sub_category": _clean_str(ws.cell(r, col_idx["Sub-category"]).value),
                "folio_no": _clean_str(ws.cell(r, col_idx["Folio No."]).value),
                "source_platform": _clean_str(ws.cell(r, col_idx["Source"]).value) or "Groww",
                "quantity": str(units.quantize(Decimal("0.0001"))),
                "avg_buy_price": str(avg_nav),
                "invested_value": str(invested.quantize(Decimal("0.01"))),
                "current_price": str(cur_nav),
                "current_value": str(current.quantize(Decimal("0.01"))),
                "unrealized_pnl": str(returns.quantize(Decimal("0.01"))),
                "xirr_pct": str(xirr.quantize(Decimal("0.01"))) if xirr is not None else None,
                "as_of_date": as_of_date,
            }
        )
    return ParsedStatement(statement_type="groww_mf_holdings", holdings=holdings)


def _parse_mf_orders(ws: openpyxl.worksheet.worksheet.Worksheet) -> ParsedStatement:
    header_row = _find_header_row(ws, ["Scheme Name", "Transaction Type", "Units", "NAV", "Amount", "Date"])
    headers = [str(ws.cell(header_row, c).value or "").strip() for c in range(1, ws.max_column + 1)]
    col_idx = {h: i + 1 for i, h in enumerate(headers) if h}

    transactions: List[Dict[str, Any]] = []
    for r in range(header_row + 1, ws.max_row + 1):
        scheme = _clean_str(ws.cell(r, col_idx["Scheme Name"]).value)
        if not scheme:
            continue
        raw_tx_type = (_clean_str(ws.cell(r, col_idx["Transaction Type"]).value) or "BUY").upper()
        tx_type = "SELL" if any(k in raw_tx_type for k in ("REDEEM", "SELL", "WITHDRAW")) else "BUY"
        units = _to_decimal(ws.cell(r, col_idx["Units"]).value)
        nav = _to_decimal(ws.cell(r, col_idx["NAV"]).value)
        amount = _to_decimal(ws.cell(r, col_idx["Amount"]).value)
        exec_date = _parse_date(ws.cell(r, col_idx["Date"]).value)

        transactions.append(
            {
                "source_system": "Groww",
                "asset_class": "Mutual Fund",
                "instrument_name": scheme,
                "isin": None,
                "symbol": None,
                "folio_no": None,
                "transaction_type": tx_type,
                "quantity": str(units.quantize(Decimal("0.0001"))),
                "unit_price": str(nav.quantize(Decimal("0.0001"))),
                "gross_amount": str(amount.quantize(Decimal("0.01"))),
                "exchange": "MF",
                "external_order_id": None,
                "execution_date": exec_date,
                "order_status": "Executed",
            }
        )
    return ParsedStatement(statement_type="groww_mf_orders", transactions=transactions)


def _parse_stocks_holdings(ws: openpyxl.worksheet.worksheet.Worksheet) -> ParsedStatement:
    as_of_date = None
    for r in range(1, 10):
        val = str(ws.cell(r, 1).value or "")
        m = re.search(r"(\d{2}-\d{2}-\d{4})", val)
        if m:
            as_of_date = _parse_date(m.group(1))
            break

    header_row = _find_header_row(ws, ["Stock Name", "ISIN", "Quantity", "Buy value", "Closing value"])
    headers = [str(ws.cell(header_row, c).value or "").strip() for c in range(1, ws.max_column + 1)]
    col_idx = {h: i + 1 for i, h in enumerate(headers) if h}

    holdings: List[Dict[str, Any]] = []
    for r in range(header_row + 1, ws.max_row + 1):
        name = _clean_str(ws.cell(r, col_idx["Stock Name"]).value)
        isin = _clean_str(ws.cell(r, col_idx["ISIN"]).value)
        if not name and not isin:
            continue
        display_name = name or isin or "Unknown Instrument"
        qty = _to_decimal(ws.cell(r, col_idx["Quantity"]).value)
        avg_buy = _to_decimal(ws.cell(r, col_idx["Average buy price"]).value)
        buy_val = _to_decimal(ws.cell(r, col_idx["Buy value"]).value)
        close_price = _to_decimal(ws.cell(r, col_idx["Closing price"]).value)
        close_val = _to_decimal(ws.cell(r, col_idx["Closing value"]).value)
        pnl = _to_decimal(ws.cell(r, col_idx["Unrealised P&L"]).value)

        holdings.append(
            {
                "source_system": "Groww",
                "asset_class": _classify_equity_instrument(display_name, isin),
                "instrument_name": display_name,
                "isin": isin,
                "symbol": None,
                "amc_or_exchange": "NSE/BSE",
                "category": None,
                "sub_category": None,
                "folio_no": None,
                "source_platform": "Groww",
                "quantity": str(qty.quantize(Decimal("0.0001"))),
                "avg_buy_price": str(avg_buy.quantize(Decimal("0.0001"))),
                "invested_value": str(buy_val.quantize(Decimal("0.01"))),
                "current_price": str(close_price.quantize(Decimal("0.0001"))),
                "current_value": str(close_val.quantize(Decimal("0.01"))),
                "unrealized_pnl": str(pnl.quantize(Decimal("0.01"))),
                "xirr_pct": None,
                "as_of_date": as_of_date,
            }
        )
    return ParsedStatement(statement_type="groww_stocks_holdings", holdings=holdings)


def _parse_stocks_orders(ws: openpyxl.worksheet.worksheet.Worksheet) -> ParsedStatement:
    header_row = _find_header_row(ws, ["Stock name", "ISIN", "Type", "Quantity", "Value", "Execution date and time"])
    headers = [str(ws.cell(header_row, c).value or "").strip() for c in range(1, ws.max_column + 1)]
    col_idx = {h: i + 1 for i, h in enumerate(headers) if h}

    transactions: List[Dict[str, Any]] = []
    for r in range(header_row + 1, ws.max_row + 1):
        isin = _clean_str(ws.cell(r, col_idx["ISIN"]).value)
        raw_name = _clean_str(ws.cell(r, col_idx["Stock name"]).value)
        symbol = _clean_str(ws.cell(r, col_idx["Symbol"]).value)
        if not isin and not raw_name:
            continue
        display_name = raw_name or symbol or isin or "Unknown Instrument"
        tx_type = (_clean_str(ws.cell(r, col_idx["Type"]).value) or "BUY").upper()
        qty = _to_decimal(ws.cell(r, col_idx["Quantity"]).value)
        value = _to_decimal(ws.cell(r, col_idx["Value"]).value)
        unit_price = (value / qty).quantize(Decimal("0.0001")) if qty and qty > 0 else Decimal("0")

        transactions.append(
            {
                "source_system": "Groww",
                "asset_class": _classify_equity_instrument(display_name, isin),
                "instrument_name": display_name,
                "isin": isin,
                "symbol": symbol,
                "folio_no": None,
                "transaction_type": tx_type,
                "quantity": str(qty.quantize(Decimal("0.0001"))),
                "unit_price": str(unit_price),
                "gross_amount": str(value.quantize(Decimal("0.01"))),
                "exchange": _clean_str(ws.cell(r, col_idx["Exchange"]).value),
                "external_order_id": _clean_str(ws.cell(r, col_idx["Exchange Order Id"]).value),
                "execution_date": _parse_date(ws.cell(r, col_idx["Execution date and time"]).value),
                "order_status": _clean_str(ws.cell(r, col_idx["Order status"]).value) or "Executed",
            }
        )
    return ParsedStatement(statement_type="groww_stocks_orders", transactions=transactions)


def _parse_fund_ledger(ws: openpyxl.worksheet.worksheet.Worksheet) -> ParsedStatement:
    header_row = _find_header_row(ws, ["Transaction Date", "Segment Type", "Debit (Rs.)", "Credit (Rs.)", "Balance (Rs.)"])
    headers = [str(ws.cell(header_row, c).value or "").strip() for c in range(1, ws.max_column + 1)]
    col_idx = {h: i + 1 for i, h in enumerate(headers) if h}

    ledger: List[Dict[str, Any]] = []
    for r in range(header_row + 1, ws.max_row + 1):
        tx_date_raw = _clean_str(ws.cell(r, col_idx["Transaction Date"]).value)
        if not tx_date_raw or not re.match(r"^\d{2}-\d{2}-\d{4}$", tx_date_raw):
            continue
        ledger.append(
            {
                "source_platform": "Groww",
                "transaction_date": _parse_date(tx_date_raw),
                "settlement_date": _parse_date(ws.cell(r, col_idx["Settlement Date"]).value) if "Settlement Date" in col_idx else None,
                "segment_type": _clean_str(ws.cell(r, col_idx["Segment Type"]).value),
                "transaction_type": _clean_str(ws.cell(r, col_idx["Transaction Type"]).value),
                "narration": _clean_str(ws.cell(r, col_idx["Particulars / Narration"]).value),
                "bill_no": _clean_str(ws.cell(r, col_idx["Bill/Chq No."]).value),
                "voucher_no": _clean_str(ws.cell(r, col_idx["Voucher No."]).value),
                "debit": str(_to_decimal(ws.cell(r, col_idx["Debit (Rs.)"]).value).quantize(Decimal("0.01"))),
                "credit": str(_to_decimal(ws.cell(r, col_idx["Credit (Rs.)"]).value).quantize(Decimal("0.01"))),
                "balance": str(_to_decimal(ws.cell(r, col_idx["Balance (Rs.)"]).value).quantize(Decimal("0.01"))),
            }
        )
    return ParsedStatement(statement_type="groww_fund_ledger", fund_ledger=ledger)


class GrowwParser(BasePlatformParser):
    platform_name = "Groww"
    folder_names = ("groww",)
    supported_extensions = (".xlsx",)

    def parse(self, file_path: Path) -> ParsedStatement:
        return parse_groww_xlsx(file_path)


register_parser(GrowwParser())
