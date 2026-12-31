from __future__ import annotations

import logging
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Dict, List, Optional

import pdfplumber
import xlrd

from app.parsers.base import BasePlatformParser, ParsedStatement, register_parser
from app.parsers.cdsl_cas_parser import _get_cas_password

logger = logging.getLogger(__name__)


def _to_decimal(val: Any, default: Decimal = Decimal("0")) -> Decimal:
    if val is None or val == "":
        return default
    s = str(val).strip().replace(",", "").replace("(", "-").replace(")", "")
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
    return s if s else None


def _normalize_folio(folio: Optional[str]) -> Optional[str]:
    if not folio:
        return None
    return re.sub(r"\s+", "", folio).split("/")[0]


def _parse_date(val: Any, datemode: int = 0) -> str:
    if isinstance(val, (int, float)) and val > 20000:
        dt = xlrd.xldate_as_datetime(val, datemode)
        return dt.strftime("%Y-%m-%d")
    s = str(val or "").strip()
    for fmt in ("%d-%b-%Y", "%d-%b-%y", "%d-%m-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return s


def _normalize_tx_type(raw_type: str, amount: Decimal) -> str:
    t = raw_type.strip().upper()
    # Handle cancellations and reversals BEFORE amount < 0 so a reversed purchase is never treated as a SELL
    if any(k in t for k in ("CANCEL", "REVERS", "REJECT", "VOID", "BOUNCE")):
        return "CANCELLED"
    if any(k in t for k in ("SWITCH OUT", "SWITCH-OUT", "REDEMP", "SELL", "SWP")):
        return "SELL"
    if any(
        k in t
        for k in (
            "SYSTEMATIC INVESTMENT",
            "SYS. INVESTMENT",
            "SYS INVESTMENT",
            "SIP",
            "SWITCH IN",
            "SWITCH-IN",
            "REINVEST",
            "DIVIDEND REINVEST",
            "IDCW REINVEST",
            "ADDITIONAL PURCHASE",
            "PURCHASE",
            "BUY",
        )
    ):
        return "BUY"
    if amount < 0:
        return "SELL"
    return t


def parse_cams_xls(file_path: Path) -> ParsedStatement:
    wb = xlrd.open_workbook(str(file_path))
    sh = wb.sheet_by_index(0)
    first_row = [str(sh.cell_value(0, c)).strip() for c in range(sh.ncols)]

    # Format 1: AS*.xls transaction history
    if "MF_NAME" in first_row and "TRANSACTION_TYPE" in first_row:
        col = {h: i for i, h in enumerate(first_row)}
        txs: List[Dict[str, Any]] = []
        for r in range(1, sh.nrows):
            raw_type = _clean_str(sh.cell_value(r, col["TRANSACTION_TYPE"])) or ""
            amt_raw = sh.cell_value(r, col["AMOUNT"])
            units_raw = sh.cell_value(r, col["UNITS"])
            if amt_raw == "" and units_raw == "":
                # Non-financial KRA/Nominee update row
                continue
            amount = abs(_to_decimal(amt_raw))
            units = abs(_to_decimal(units_raw))
            price = _to_decimal(sh.cell_value(r, col["PRICE"]))
            tx_type = _normalize_tx_type(raw_type, _to_decimal(amt_raw))
            if tx_type == "CANCELLED":
                continue

            txs.append(
                {
                    "source_system": "CAMS_XLS",
                    "asset_class": "Mutual Fund",
                    "instrument_name": _clean_str(sh.cell_value(r, col["SCHEME_NAME"])) or "Unknown",
                    "isin": None,
                    "symbol": _clean_str(sh.cell_value(r, col["PRODUCT_CODE"])),
                    "folio_no": _normalize_folio(_clean_str(sh.cell_value(r, col["FOLIO_NUMBER"]))),
                    "transaction_type": tx_type,
                    "quantity": str(units.quantize(Decimal("0.0001"))),
                    "unit_price": str(price.quantize(Decimal("0.0001"))),
                    "gross_amount": str(amount.quantize(Decimal("0.01"))),
                    "exchange": _clean_str(sh.cell_value(r, col["BROKER"])) or "CAMS",
                    "external_order_id": None,
                    "execution_date": _parse_date(sh.cell_value(r, col["TRADE_DATE"]), wb.datemode),
                    "order_status": "Executed",
                }
            )
        return ParsedStatement(statement_type="cams_xls_orders", transactions=txs)

    # Format 2: CurrentValuation*.xls
    header_row = None
    for r in range(min(sh.nrows, 5)):
        vals = [str(sh.cell_value(r, c)).strip() for c in range(sh.ncols)]
        if "AMC Name" in vals and "Unit Balance" in vals:
            header_row = r
            col = {h: i for i, h in enumerate(vals)}
            break
    if header_row is not None:
        holdings: List[Dict[str, Any]] = []
        for r in range(header_row + 1, sh.nrows):
            scheme = _clean_str(sh.cell_value(r, col["Scheme"]))
            if not scheme:
                continue
            units = _to_decimal(sh.cell_value(r, col["Unit Balance"]))
            cost_val = _to_decimal(sh.cell_value(r, col["Cost Value(Rs.)"]))
            cur_val = _to_decimal(sh.cell_value(r, col["Current Value(Rs.)"]))
            if units == 0 and cur_val == 0 and cost_val == 0:
                continue
            pnl = cur_val - cost_val
            avg_nav = (cost_val / units).quantize(Decimal("0.0001")) if units > 0 else Decimal("0")
            cur_nav = (cur_val / units).quantize(Decimal("0.0001")) if units > 0 else Decimal("0")
            nav_date = _parse_date(sh.cell_value(r, col["NAV Date"]), wb.datemode)

            holdings.append(
                {
                    "source_system": "CAMS_XLS",
                    "asset_class": "Mutual Fund",
                    "instrument_name": scheme,
                    "isin": None,
                    "symbol": _clean_str(sh.cell_value(r, col["SCHEMECODE"])),
                    "amc_or_exchange": _clean_str(sh.cell_value(r, col["AMC Name"])),
                    "category": _clean_str(sh.cell_value(r, col["Type"])),
                    "sub_category": None,
                    "folio_no": _normalize_folio(_clean_str(sh.cell_value(r, col["Folio"]))),
                    "source_platform": "CAMS",
                    "quantity": str(units.quantize(Decimal("0.0001"))),
                    "avg_buy_price": str(avg_nav),
                    "invested_value": str(cost_val.quantize(Decimal("0.01"))),
                    "current_price": str(cur_nav),
                    "current_value": str(cur_val.quantize(Decimal("0.01"))),
                    "unrealized_pnl": str(pnl.quantize(Decimal("0.01"))),
                    "xirr_pct": None,
                    "as_of_date": nav_date,
                }
            )
        return ParsedStatement(statement_type="cams_xls_holdings", holdings=holdings)

    raise ValueError(f"Unrecognized CAMS .xls format in {file_path.name}")


def parse_cams_pdf(file_path: Path) -> ParsedStatement:
    holdings: List[Dict[str, Any]] = []
    transactions: List[Dict[str, Any]] = []

    current_amc: Optional[str] = None
    current_folio: Optional[str] = None
    current_scheme: Optional[str] = None
    current_isin: Optional[str] = None
    current_registrar: str = "CAMS"

    folio_re = re.compile(r"^Folio No:\s*([0-9A-Za-z/ ]+?)\s+PAN:", re.IGNORECASE)
    scheme_re = re.compile(
        r"^([A-Z0-9]+)-(.+?)\s*-\s*ISIN:\s*(INF[A-Z0-9]+).*?(?:Registrar\s*:\s*(CAMS|KFINTECH))?",
        re.IGNORECASE,
    )
    tx_re = re.compile(
        r"^(\d{2}-[A-Za-z]{3}-\d{4})\s+(.+?)\s+(-?[\d,]+\.\d{2}|\([\d,]+\.\d{2}\))\s+(-?[\d,]+\.\d{3}|\([\d,]+\.\d{3}\))\s+([\d,]+\.\d+)\s+([\d,]+\.\d{3})$"
    )
    closing_re = re.compile(
        r"Closing Unit Balance:\s*([\d,]+\.\d{3})\s+NAV on\s+(\d{2}-[A-Za-z]{3}-\d{4}):\s*INR\s*([\d,]+\.\d+)\s+Total Cost Value:\s*([\d,]+\.\d{2})\s+Market Value on\s+\d{2}-[A-Za-z]{3}-\d{4}:\s*INR\s*([\d,]+\.\d{2})",
        re.IGNORECASE,
    )

    pw = _get_cas_password()
    pdf = None
    for attempt_pw in ([pw, ""] if pw else [""]):
        try:
            pdf = pdfplumber.open(str(file_path), password=attempt_pw)
            break
        except Exception as exc:
            # Never log attempt_pw (may contain PAN/PII)
            logger.debug("Failed to open CAMS PDF %s: %s", file_path.name, exc)
            pdf = None
    if pdf is None:
        raise ValueError(f"Unable to open CAMS PDF (check CAS_PDF_PASSWORD in .env): {file_path.name}")

    with pdf:
        all_lines: List[str] = []
        for page in pdf.pages:
            text = page.extract_text() or ""
            for line in text.splitlines():
                s = line.strip()
                if s:
                    all_lines.append(s)

    i = 0
    while i < len(all_lines):
        line = all_lines[i]

        # Detect AMC header (e.g. "HDFC Mutual Fund", "MOTILAL OSWAL MUTUAL FUND", "Quant MF")
        if (
            ("Mutual Fund" in line or line.endswith("MF"))
            and "Folio No:" not in line
            and "ISIN:" not in line
            and not re.match(r"^\d{2}-[A-Za-z]{3}-\d{4}", line)
            and len(line) < 60
        ):
            # Ignore summary table lines that end with numbers
            if not re.search(r"\d+\.\d{2}$", line):
                current_amc = line

        fm = folio_re.match(line)
        if fm:
            current_folio = _normalize_folio(fm.group(1))
            i += 1
            continue

        # Scheme line may wrap across 2 lines (either Registrar on next line, or ISIN on second line)
        if "ISIN:" in line:
            combined = line
            if not re.match(r"^[A-Z0-9]+-", line) and i > 0 and re.match(r"^[A-Z0-9]+-", all_lines[i - 1]):
                combined = f"{all_lines[i - 1]} {line}"
            elif i + 1 < len(all_lines) and "Registrar" in all_lines[i + 1] and not tx_re.match(all_lines[i + 1]):
                combined = f"{line} {all_lines[i + 1]}"
            sm = scheme_re.search(combined)
            if sm:
                current_scheme = sm.group(2).replace("(Non-Demat)", "").replace("(Non Demat)", "").strip()
                current_isin = sm.group(3).strip()
                if sm.group(4):
                    current_registrar = sm.group(4).upper()
                i += 1
                continue

        tm = tx_re.match(line)
        if tm and current_scheme:
            exec_date = _parse_date(tm.group(1))
            desc = tm.group(2).strip()
            raw_amt = tm.group(3)
            amt = abs(_to_decimal(raw_amt))
            units = abs(_to_decimal(tm.group(4)))
            nav = _to_decimal(tm.group(5))
            tx_type = _normalize_tx_type(desc, _to_decimal(raw_amt))

            transactions.append(
                {
                    "source_system": "CAMS_PDF",
                    "asset_class": "Mutual Fund",
                    "instrument_name": current_scheme,
                    "isin": current_isin,
                    "symbol": None,
                    "folio_no": current_folio,
                    "transaction_type": tx_type,
                    "quantity": str(units.quantize(Decimal("0.0001"))),
                    "unit_price": str(nav.quantize(Decimal("0.0001"))),
                    "gross_amount": str(amt.quantize(Decimal("0.01"))),
                    "exchange": current_registrar,
                    "external_order_id": None,
                    "execution_date": exec_date,
                    "order_status": "Executed",
                }
            )
            i += 1
            continue

        cm = closing_re.search(line)
        if cm and current_scheme:
            units = _to_decimal(cm.group(1))
            nav_date = _parse_date(cm.group(2))
            nav = _to_decimal(cm.group(3))
            cost_val = _to_decimal(cm.group(4))
            mkt_val = _to_decimal(cm.group(5))
            if units > 0 or mkt_val > 0 or cost_val > 0:
                avg_nav = (cost_val / units).quantize(Decimal("0.0001")) if units > 0 else Decimal("0")
                pnl = mkt_val - cost_val
                holdings.append(
                    {
                        "source_system": "CAMS_PDF",
                        "asset_class": "Mutual Fund",
                        "instrument_name": current_scheme,
                        "isin": current_isin,
                        "symbol": None,
                        "amc_or_exchange": current_amc,
                        "category": None,
                        "sub_category": None,
                        "folio_no": current_folio,
                        "source_platform": current_registrar,
                        "quantity": str(units.quantize(Decimal("0.0001"))),
                        "avg_buy_price": str(avg_nav),
                        "invested_value": str(cost_val.quantize(Decimal("0.01"))),
                        "current_price": str(nav.quantize(Decimal("0.0001"))),
                        "current_value": str(mkt_val.quantize(Decimal("0.01"))),
                        "unrealized_pnl": str(pnl.quantize(Decimal("0.01"))),
                        "xirr_pct": None,
                        "as_of_date": nav_date,
                    }
                )
            i += 1
            continue

        i += 1

    return ParsedStatement(statement_type="cams_pdf_cas", holdings=holdings, transactions=transactions)


class CamsParser(BasePlatformParser):
    platform_name = "CAMS"
    folder_names = ("cams",)
    supported_extensions = (".xls", ".pdf")

    def parse(self, file_path: Path) -> ParsedStatement:
        if file_path.suffix.lower() == ".xls":
            return parse_cams_xls(file_path)
        return parse_cams_pdf(file_path)


register_parser(CamsParser())
