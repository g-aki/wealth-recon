from __future__ import annotations

import logging
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Dict, List, Optional

import openpyxl
import pdfplumber

from app.parsers.base import BasePlatformParser, ParsedStatement, register_parser

logger = logging.getLogger(__name__)


def _to_decimal(val: Any, default: Decimal = Decimal("0")) -> Decimal:
    if val is None or val == "":
        return default
    s = str(val).strip().replace("₹", "").replace(",", "").replace("+", "")
    if not s or s.lower() in {"none", "null", "na", "-"}:
        return default
    try:
        return Decimal(s)
    except InvalidOperation:
        return default


def _clean_str(val: Any) -> Optional[str]:
    if val is None:
        return None
    s = re.sub(r"\s+", " ", str(val)).strip()
    return s if s else None


def _parse_date(val: Any) -> str:
    s = re.sub(r"\s+", " ", str(val or "")).strip()
    for fmt in ("%Y-%m-%d", "%d %b %Y", "%d-%m-%Y", "%d-%b-%Y"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return s


def _classify_ledger_segment(entry_type: Optional[str], desc: Optional[str]) -> str:
    et = (entry_type or "").lower()
    d = (desc or "").lower()
    if "receipt" in et or "fund add" in d:
        return "PAYTM_DEPOSIT"
    if "payment" in et or "withdrawal" in d or "settlement" in d:
        return "PAYTM_WITHDRAWAL"
    if "bills" in et or "settno=" in d or "bill entry" in d:
        return "STOCKS_SETTLEMENT"
    if "journal" in et or "fee" in d or "depository" in d or "igst" in d:
        return "CHARGES"
    return (entry_type or "OTHER").upper()


def _parse_period_range(ws: openpyxl.worksheet.worksheet.Worksheet) -> tuple[Optional[str], Optional[str]]:
    for r in range(1, min(ws.max_row + 1, 25)):
        label = str(ws.cell(r, 1).value or "").strip().lower()
        if label == "period":
            val = str(ws.cell(r, 2).value or "").strip()
            m = re.match(r"(\d{2}-\d{2}-\d{4})\s+to\s+(\d{2}-\d{2}-\d{4})", val, re.IGNORECASE)
            if m:
                return _parse_date(m.group(1)), _parse_date(m.group(2))
    return None, None


def parse_paytm_ledger_xlsx(file_path: Path) -> ParsedStatement:
    wb = openpyxl.load_workbook(file_path, data_only=True)
    try:
        ws = wb[wb.sheetnames[0]]
        period_start, period_end = _parse_period_range(ws)

        header_row = None
        col_idx: Dict[str, int] = {}
        for r in range(1, min(ws.max_row + 1, 40)):
            vals = [str(ws.cell(r, c).value or "").strip() for c in range(1, 10)]
            if "Voucher Date" in vals and "Entry Type" in vals and "Debit Amount" in vals:
                header_row = r
                col_idx = {v: i + 1 for i, v in enumerate(vals) if v}
                break

        if header_row is None:
            raise ValueError(f"Unrecognized Paytm Money ledger format in {file_path.name}")

        ledger: List[Dict[str, Any]] = []
        for r in range(header_row + 1, ws.max_row + 1):
            vdate_raw = _clean_str(ws.cell(r, col_idx["Voucher Date"]).value)
            if not vdate_raw or not re.match(r"^\d{4}-\d{2}-\d{2}$", vdate_raw):
                continue
            entry_type = _clean_str(ws.cell(r, col_idx["Entry Type"]).value)
            desc = _clean_str(ws.cell(r, col_idx["Description"]).value)
            debit = _to_decimal(ws.cell(r, col_idx["Debit Amount"]).value)
            credit = _to_decimal(ws.cell(r, col_idx["Credit Amount"]).value)
            balance = _to_decimal(ws.cell(r, col_idx["Balance"]).value)

            ledger.append(
                {
                    "source_platform": "Paytm Money",
                    "transaction_date": vdate_raw,
                    "settlement_date": None,
                    "segment_type": _classify_ledger_segment(entry_type, desc),
                    "transaction_type": entry_type,
                    "narration": desc,
                    "bill_no": None,
                    "voucher_no": desc,
                    "debit": str(debit.quantize(Decimal("0.01"))),
                    "credit": str(credit.quantize(Decimal("0.01"))),
                    "balance": str(balance.quantize(Decimal("0.01"))),
                }
            )

        return ParsedStatement(
            statement_type="paytm_fund_ledger",
            fund_ledger=ledger,
            period_start=period_start,
            period_end=period_end,
        )
    finally:
        wb.close()


def parse_paytm_tradebook_xlsx(file_path: Path) -> ParsedStatement:
    wb = openpyxl.load_workbook(file_path, data_only=True)
    ws = wb[wb.sheetnames[0]]
    period_start, period_end = _parse_period_range(ws)

    header_row = None
    col_idx: Dict[str, int] = {}
    for r in range(1, min(ws.max_row + 1, 20)):
        vals = [str(ws.cell(r, c).value or "").strip() for c in range(1, 18)]
        if "Date" in vals and "Script" in vals and "ISIN" in vals and "Order Number" in vals:
            header_row = r
            col_idx = {v: i + 1 for i, v in enumerate(vals) if v}
            break

    if header_row is None:
        raise ValueError(f"Unrecognized Paytm Money Tradebook format in {file_path.name}")

    transactions: List[Dict[str, Any]] = []
    for r in range(header_row + 1, ws.max_row + 1):
        dt_raw = _clean_str(ws.cell(r, col_idx["Date"]).value)
        isin = _clean_str(ws.cell(r, col_idx["ISIN"]).value)
        if not dt_raw or not isin:
            continue
        script = _clean_str(ws.cell(r, col_idx["Script"]).value) or isin
        tx_type = (_clean_str(ws.cell(r, col_idx["Type"]).value) or "BUY").upper()
        qty = _to_decimal(ws.cell(r, col_idx["Quantity"]).value)
        price = _to_decimal(ws.cell(r, col_idx["Price"]).value)
        gross_amt = (qty * price).quantize(Decimal("0.01"))
        asset_class = "ETF" if ("ETF" in script.upper() or isin.startswith("INF")) else "Equity"

        transactions.append(
            {
                "source_system": "Paytm_EQ",
                "asset_class": asset_class,
                "instrument_name": script,
                "isin": isin,
                "symbol": script,
                "folio_no": None,
                "transaction_type": tx_type,
                "quantity": str(qty.quantize(Decimal("0.0001"))),
                "unit_price": str(price.quantize(Decimal("0.0001"))),
                "gross_amount": str(gross_amt),
                "exchange": _clean_str(ws.cell(r, col_idx["Exchange"]).value) or "NSE",
                "external_order_id": _clean_str(ws.cell(r, col_idx["Order Number"]).value),
                "execution_date": _parse_date(dt_raw),
                "order_status": "Executed",
            }
        )

    return ParsedStatement(
        statement_type="paytm_eq_orders",
        transactions=transactions,
        period_start=period_start,
        period_end=period_end,
    )


def parse_paytm_mf_pdf(file_path: Path) -> ParsedStatement:
    with pdfplumber.open(str(file_path)) as pdf:
        first_text = pdf.pages[0].extract_text() or ""
        if "Total Investment" in first_text and "Portfolio Details" in first_text:
            return _parse_paytm_mf_holdings(pdf)
        if "Investment Activity" in first_text and "Investment Transaction Summary" in first_text:
            return _parse_paytm_mf_orders(pdf)
        if "Transactions cum Holdings Statement" in first_text and "Closing Balances as of" in first_text:
            return _parse_paytm_stocks_holdings(pdf)
        if "ANNUAL GLOBAL TRANSACTION STATEMENT" in first_text:
            return _parse_paytm_ats(pdf)
    raise ValueError(f"Unrecognized Paytm Money PDF format in {file_path.name}")


def _parse_paytm_mf_holdings(pdf: pdfplumber.PDF) -> ParsedStatement:
    holdings: List[Dict[str, Any]] = []
    as_of_date = None
    first_text = pdf.pages[0].extract_text() or ""
    m = re.search(r"as of\s+(\d{1,2}\w*\s+[A-Za-z]+\s+\d{4})", first_text, re.IGNORECASE)
    if m:
        cleaned = re.sub(r"(\d+)(st|nd|rd|th)", r"\1", m.group(1))
        as_of_date = _parse_date(cleaned)

    for page in pdf.pages:
        for table in page.extract_tables() or []:
            for row in table:
                cells = [c.strip() if isinstance(c, str) else "" for c in row if c is not None and str(c).strip() != ""]
                if len(cells) < 6:
                    continue
                # Look for rows where cells[2..4] contain ₹ amounts (NAV, Invested, Current, Returns)
                # Typical extracted non-empty cells: [scheme_with_cat, units, ₹nav, ₹invested, ₹current, ₹returns (pct%)]
                if not (cells[2].startswith("₹") and cells[3].startswith("₹") and cells[4].startswith("₹")):
                    continue
                if cells[0].lower().startswith("total"):
                    continue

                scheme_raw = cells[0]
                cat = None
                sub_cat = None
                cat_match = re.search(r"\(([^)]+)\)\s*$", scheme_raw)
                if cat_match:
                    parts = [p.strip() for p in cat_match.group(1).split("-")]
                    cat = parts[0] if parts else None
                    sub_cat = parts[1] if len(parts) > 1 else None
                    scheme_name = scheme_raw[: cat_match.start()].replace("\n", " ").strip()
                else:
                    scheme_name = scheme_raw.replace("\n", " ").strip()
                scheme_name = re.sub(r"\s+", " ", scheme_name)

                units = _to_decimal(cells[1])
                nav = _to_decimal(cells[2])
                invested = _to_decimal(cells[3])
                current = _to_decimal(cells[4])
                ret_str = cells[5].split("(")[0]
                returns = _to_decimal(ret_str)
                avg_nav = (invested / units).quantize(Decimal("0.0001")) if units > 0 else Decimal("0")

                holdings.append(
                    {
                        "source_system": "Paytm_PDF",
                        "asset_class": "Mutual Fund",
                        "instrument_name": scheme_name,
                        "isin": None,
                        "symbol": None,
                        "amc_or_exchange": "Paytm Money",
                        "category": cat,
                        "sub_category": sub_cat,
                        "folio_no": None,
                        "source_platform": "Paytm Money",
                        "quantity": str(units.quantize(Decimal("0.0001"))),
                        "avg_buy_price": str(avg_nav),
                        "invested_value": str(invested.quantize(Decimal("0.01"))),
                        "current_price": str(nav.quantize(Decimal("0.0001"))),
                        "current_value": str(current.quantize(Decimal("0.01"))),
                        "unrealized_pnl": str(returns.quantize(Decimal("0.01"))),
                        "xirr_pct": None,
                        "as_of_date": as_of_date,
                    }
                )

    return ParsedStatement(statement_type="paytm_mf_holdings", holdings=holdings)


def _parse_paytm_mf_orders(pdf: pdfplumber.PDF) -> ParsedStatement:
    transactions: List[Dict[str, Any]] = []
    date_prefix_re = re.compile(r"^(\d{2}\s+[A-Za-z]{3})(?:\s+(\d{4}))?$")

    all_rows: List[List[str]] = []
    for page in pdf.pages:
        for table in page.extract_tables() or []:
            for row in table:
                cells = [c.strip() if isinstance(c, str) else "" for c in row if c is not None and str(c).strip() != ""]
                if cells:
                    all_rows.append(cells)

    for idx, cells in enumerate(all_rows):
        if len(cells) < 7:
            continue
        date_cell = re.sub(r"\s+", " ", cells[0]).strip()
        dm = date_prefix_re.match(date_cell)
        if not dm:
            continue
        if not (len(cells) >= 7 and cells[5].startswith("₹") and cells[6].startswith("₹")):
            continue

        scheme_raw, folio, raw_type, units_s, nav_s, amt_s, status = (
            cells[1],
            cells[2],
            cells[3],
            cells[4],
            cells[5],
            cells[6],
            cells[7] if len(cells) > 7 else "Confirmed",
        )

        # Handle year wrapping on page break (e.g. "06 Jan" with "2025" on next row)
        if dm.group(2):
            exec_date = _parse_date(date_cell)
        else:
            inferred_year = None
            if idx + 1 < len(all_rows) and re.match(r"^20\d{2}$", all_rows[idx + 1][0]):
                inferred_year = all_rows[idx + 1][0]
            elif transactions:
                inferred_year = transactions[-1]["execution_date"][:4]
            else:
                inferred_year = "2025"
            exec_date = _parse_date(f"{dm.group(1)} {inferred_year}")

        scheme_name = re.sub(r"\([^)]+\)\s*$", "", scheme_raw.replace("\n", " ")).strip()
        scheme_name = re.sub(r"\s+", " ", scheme_name)

        t_upper = raw_type.upper()
        tx_type = "SELL" if "WITHDRAW" in t_upper or "REDEEM" in t_upper or "SELL" in t_upper else "BUY"

        transactions.append(
            {
                "source_system": "Paytm_PDF",
                "asset_class": "Mutual Fund",
                "instrument_name": scheme_name,
                "isin": None,
                "symbol": None,
                "folio_no": re.sub(r"\s+", "", folio).split("/")[0],
                "transaction_type": tx_type,
                "quantity": str(_to_decimal(units_s).quantize(Decimal("0.0001"))),
                "unit_price": str(_to_decimal(nav_s).quantize(Decimal("0.0001"))),
                "gross_amount": str(_to_decimal(amt_s).quantize(Decimal("0.01"))),
                "exchange": "Paytm Money",
                "external_order_id": None,
                "execution_date": exec_date,
                "order_status": status.strip(),
            }
        )

    return ParsedStatement(statement_type="paytm_mf_orders", transactions=transactions)


def _parse_paytm_stocks_holdings(pdf: pdfplumber.PDF) -> ParsedStatement:
    holdings: List[Dict[str, Any]] = []
    all_lines: List[str] = []
    for page in pdf.pages:
        for line in (page.extract_text() or "").splitlines():
            s = line.strip()
            if s:
                all_lines.append(s)

    as_of_date = None
    for line in all_lines[:30]:
        m = re.search(r"Closing Balances as of\s+(\d{2}-[A-Za-z]{3}-\d{4})", line, re.IGNORECASE)
        if m:
            as_of_date = _parse_date(m.group(1))
            break

    scrip_re = re.compile(r"^(.+?)\s+(IN[EF][A-Z0-9]{9})$")
    val_re = re.compile(r"^Value\s*\(Rs\.\)\s*:\s*([\d,]+\.?\d*)$", re.IGNORECASE)

    i = 0
    while i < len(all_lines):
        sm = scrip_re.match(all_lines[i])
        if sm:
            name = sm.group(1).strip()
            isin = sm.group(2).strip()
            qty = Decimal("0")
            val = Decimal("0")

            if i + 1 < len(all_lines) and re.match(r"^\d+", all_lines[i + 1]):
                parts = all_lines[i + 1].split()
                qty = _to_decimal(parts[0])
            if i + 2 < len(all_lines):
                vm = val_re.match(all_lines[i + 2])
                if vm:
                    val = _to_decimal(vm.group(1))

            asset_class = "ETF" if ("ETF" in name.upper() or isin.startswith("INF")) else "Equity"
            cur_price = (val / qty).quantize(Decimal("0.0001")) if qty > 0 else Decimal("0")

            holdings.append(
                {
                    "source_system": "Paytm_PDF",
                    "asset_class": asset_class,
                    "instrument_name": name,
                    "isin": isin,
                    "symbol": None,
                    "amc_or_exchange": "CDSL Demat (12088800)",
                    "category": None,
                    "sub_category": None,
                    "folio_no": None,
                    "source_platform": "Paytm Money",
                    "quantity": str(qty.quantize(Decimal("0.0001"))),
                    "avg_buy_price": None,
                    "invested_value": "0.00",
                    "current_price": str(cur_price),
                    "current_value": str(val.quantize(Decimal("0.01"))),
                    "unrealized_pnl": "0.00",
                    "xirr_pct": None,
                    "as_of_date": as_of_date,
                }
            )
            i += 3
            continue
        i += 1

    return ParsedStatement(statement_type="paytm_stocks_holdings", holdings=holdings)


_ATS_ISIN_MAP = {
    "AMBUJA CEMENTS LTD": "INE079A01024",
    "GATEWAY DISTRIPARKS": "INE079J01017",
    "HDFC BANK LTD": "INE040A01034",
    "ICICIPRAMC - BHARATI": "INF109KB15Y7",
    "INDIAN RAIL TOUR COR": "INE335Y01020",
    "ITC LTD": "INE154A01025",
    "JAIPRAKASH POWER VEN": "INE351F01018",
    "MARUTI SUZUKI INDIA": "INE585B01010",
    "NAVNEET EDUCATION LI": "INE060A01024",
    "ONE 97 COMMUNICATION": "INE982J01020",
    "OSIAJEE TEXFAB LIMIT": "INE186R01013",
    "SBI CARDS & PAY SER": "INE018E01016",
    "STATE BANK OF INDIA": "INE062A01020",
    "SUZLON ENERGY LIMITE": "INE040H01021",
    "TATA MOTORS LIMITED": "INE155A01022",
    "TATA STEEL LIMITED": "INE081A01020",
    "TATA STEEL LTD.": "INE081A01020",
    "VEDANTA LIMITED": "INE205A01025",
    "ZOMATO LIMITED": "INE758T01015",
}


def _parse_paytm_ats(pdf: pdfplumber.PDF) -> ParsedStatement:
    transactions: List[Dict[str, Any]] = []
    first_text = pdf.pages[0].extract_text() or ""

    period_start = None
    period_end = None
    fy_match = re.search(
        r"Financial Year\s+([A-Za-z]+\s+\d+\s+\d{4})-([A-Za-z]+\s+\d+\s+\d{4})",
        first_text,
        re.IGNORECASE,
    )
    if fy_match:
        try:
            period_start = datetime.strptime(fy_match.group(1).strip(), "%b %d %Y").strftime("%Y-%m-%d")
            period_end = datetime.strptime(fy_match.group(2).strip(), "%b %d %Y").strftime("%Y-%m-%d")
        except ValueError as exc:
            logger.warning(
                "Could not parse Paytm ATS financial year dates (%r, %r): %s",
                fy_match.group(1),
                fy_match.group(2),
                exc,
            )

    trade_date_re = re.compile(r"^TRADE DATE:\s*(\d{2}/\d{2}/\d{4})\s*\|", re.IGNORECASE)
    row_re = re.compile(
        r"^(.+?)\s+(NSE|BSE)\s+CAPITAL\s+(\d+)\s+([\d.]+)\s+(\d+)\s+([\d.]+)\s+"
    )

    current_date: Optional[str] = None
    for page in pdf.pages:
        for raw_line in (page.extract_text() or "").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            dm = trade_date_re.match(line)
            if dm:
                current_date = datetime.strptime(dm.group(1), "%d/%m/%Y").strftime("%Y-%m-%d")
                continue

            rm = row_re.match(line)
            if rm and current_date:
                desc = rm.group(1).strip()
                exchange = rm.group(2).strip()
                buy_qty = Decimal(rm.group(3))
                buy_val = Decimal(rm.group(4))
                sell_qty = Decimal(rm.group(5))
                sell_val = Decimal(rm.group(6))

                isin = _ATS_ISIN_MAP.get(desc.upper()) or _ATS_ISIN_MAP.get(desc)
                asset_class = "ETF" if (isin and isin.startswith("INF")) or "BHARATI" in desc.upper() else "Equity"

                for tx_type, q, val in (("BUY", buy_qty, buy_val), ("SELL", sell_qty, sell_val)):
                    if q > 0:
                        unit_price = (val / q).quantize(Decimal("0.0001"))
                        transactions.append(
                            {
                                "source_system": "Paytm_ATS",
                                "asset_class": asset_class,
                                "instrument_name": desc,
                                "isin": isin,
                                "symbol": desc,
                                "folio_no": None,
                                "transaction_type": tx_type,
                                "quantity": str(q.quantize(Decimal("0.0001"))),
                                "unit_price": str(unit_price),
                                "gross_amount": str(val.quantize(Decimal("0.01"))),
                                "exchange": exchange,
                                "external_order_id": None,
                                "execution_date": current_date,
                                "order_status": "Executed",
                            }
                        )

    return ParsedStatement(
        statement_type="paytm_ats_orders",
        transactions=transactions,
        period_start=period_start,
        period_end=period_end,
    )


class PaytmParser(BasePlatformParser):
    platform_name = "Paytm Money"
    folder_names = ("paytm_money", "paytm money", "paytm")
    supported_extensions = (".xlsx", ".pdf")

    def parse(self, file_path: Path) -> ParsedStatement:
        if file_path.suffix.lower() == ".xlsx":
            if "tradebook" in file_path.name.lower():
                return parse_paytm_tradebook_xlsx(file_path)
            return parse_paytm_ledger_xlsx(file_path)
        return parse_paytm_mf_pdf(file_path)


register_parser(PaytmParser())
