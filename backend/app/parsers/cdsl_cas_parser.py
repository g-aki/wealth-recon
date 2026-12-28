from __future__ import annotations

import logging
import os
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pdfplumber

from app.parsers.base import BasePlatformParser, ParsedStatement, register_parser

logger = logging.getLogger(__name__)

ENV_PATH = Path(__file__).resolve().parents[2] / ".env"


def _get_cas_password() -> str:
    pw = os.environ.get("CAS_PDF_PASSWORD", "").strip()
    if pw:
        return pw
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == "CAS_PDF_PASSWORD":
                return v.strip().strip('"').strip("'")
    return ""


def _dec(val: Any, default: Decimal = Decimal("0")) -> Decimal:
    if val is None:
        return default
    s = str(val).strip().replace(",", "").replace("₹", "").replace("`", "").strip()
    if not s or s in ("-", "--", "NA", "N/A", "null", "None"):
        return default
    try:
        return Decimal(s)
    except InvalidOperation:
        return default


def _clean(val: Any) -> str:
    if val is None:
        return ""
    return re.sub(r"\s+", " ", str(val).replace("\xad", "")).strip()


def _dedup_hdr(text: str) -> str:
    """Collapse bilingual doubled-character PDF headers (e.g. TTrraannssaaccttiioonn -> TRANSACTION)."""
    return re.sub(r"(.)\1+", r"\1", re.sub(r"[^A-Z]", "", text.upper()))


def _parse_date(val: Any) -> Optional[str]:
    s = _clean(val)
    if not s or s in ("-", "--"):
        return None
    for fmt in ("%d-%m-%Y", "%d-%b-%Y", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _short_dp_name(dp_text: str) -> str:
    u = dp_text.upper()
    if "GROWW" in u:
        return "Groww"
    if "ZERODHA" in u:
        return "Zerodha"
    if "PAYTM" in u:
        return "Paytm Money"
    if "INDSTOCK" in u or "INDMONEY" in u:
        return "INDstocks"
    return _clean(dp_text)[:40] or "CDSL Demat"


def _classify_demat_asset(isin: str, name: str, is_bond: bool = False) -> str:
    if is_bond:
        return "Bond"
    u_name = name.upper()
    u_isin = isin.upper()
    if u_isin.startswith("INF"):
        if "EXCHANGE" in u_name or "ETF" in u_name or "BEES" in u_name:
            return "ETF"
        return "Mutual Fund"
    if "BOND" in u_name or "NCD" in u_name or "DEBENTURE" in u_name or "SGB" in u_name:
        return "Bond"
    return "Equity"


class CdslCasParser(BasePlatformParser):
    """Parser for CDSL Consolidated Account Statement (CAS) PDFs (Demat + Mutual Funds)."""

    platform_name = "CDSL_CAS"
    folder_names = ("cdsl_cas", "cdsl cas", "cas")
    supported_extensions = (".pdf",)

    def parse(self, file_path: Path) -> ParsedStatement:
        pw = _get_cas_password()
        pdf = None
        for attempt_pw in ([pw, ""] if pw else [""]):
            try:
                pdf = pdfplumber.open(file_path, password=attempt_pw)
                break
            except Exception as exc:
                # Never log attempt_pw (may contain PAN/PII)
                logger.debug("Failed to open CDSL CAS PDF %s: %s", file_path.name, exc)
                pdf = None
        if pdf is None:
            raise ValueError(f"Unable to open CDSL CAS PDF (check CAS_PDF_PASSWORD in .env): {file_path.name}")

        holdings: List[Dict[str, Any]] = []
        transactions: List[Dict[str, Any]] = []
        period_start: Optional[str] = None
        period_end: Optional[str] = None
        as_of_date: Optional[str] = None

        try:
            # 1. Statement period from Page 1
            if pdf.pages:
                p1_text = pdf.pages[0].extract_text() or ""
                m = re.search(
                    r"FOR THE PERIOD FROM\s+(\d{2}-\d{2}-\d{4}).*?TO\s+(\d{2}-\d{2}-\d{4})",
                    p1_text,
                    re.S | re.I,
                )
                if m:
                    period_start = _parse_date(m.group(1))
                    period_end = _parse_date(m.group(2))
                    as_of_date = period_end

            # 2. Parse CDSL Demat Accounts summary from Page 2 to map portfolio values -> DP/Broker
            demat_accounts: List[Dict[str, Any]] = []
            if len(pdf.pages) >= 2:
                for tbl in pdf.pages[1].extract_tables() or []:
                    for row in tbl:
                        cells = [_clean(c) for c in row]
                        if len(cells) >= 4 and "CDSL DEMAT ACCOUNT" in cells[0].upper():
                            val = _dec(cells[3])
                            if val > 0 or _dec(cells[2]) > 0:
                                demat_accounts.append(
                                    {
                                        "dp_name": _short_dp_name(cells[1]),
                                        "details": cells[1],
                                        "expected_value": val,
                                        "matched": False,
                                    }
                                )

            # Track pending Demat holdings block to associate with its DP via Portfolio Value
            pending_demat_rows: List[Dict[str, Any]] = []
            pending_demat_total = Decimal("0")
            last_flushed_dp = "CDSL Demat"

            def _flush_demat_block(reported_total: Decimal, is_bond_flush: bool = False) -> None:
                nonlocal pending_demat_rows, pending_demat_total, last_flushed_dp
                if not pending_demat_rows:
                    return
                if is_bond_flush:
                    dp_label = last_flushed_dp
                else:
                    dp_label = "CDSL Demat"
                    target = reported_total if reported_total > 0 else pending_demat_total
                    for acc in demat_accounts:
                        if not acc["matched"] and abs(acc["expected_value"] - target) <= Decimal("5.00"):
                            acc["matched"] = True
                            dp_label = acc["dp_name"]
                            break
                    if dp_label == "CDSL Demat":
                        for acc in demat_accounts:
                            if not acc["matched"]:
                                acc["matched"] = True
                                dp_label = acc["dp_name"]
                                break
                    last_flushed_dp = dp_label
                for item in pending_demat_rows:
                    item["folio_no"] = dp_label
                    holdings.append(item)
                pending_demat_rows = []
                pending_demat_total = Decimal("0")

            # 3. Walk all pages and extract tables by header signature
            for page in pdf.pages:
                for tbl in page.extract_tables() or []:
                    if not tbl or len(tbl) < 2:
                        continue
                    header_row = [_clean(c).upper() for c in tbl[0]]
                    header_joined = " ".join(header_row)
                    hdr_dedup = _dedup_hdr(header_joined)
                    sub_header_joined = " ".join(_clean(c).upper() for c in tbl[1]) if len(tbl) > 1 else ""

                    # A. Demat Transactions Table (handles bilingual doubled-character headers)
                    if ("TRANSACTION" in header_joined or "TRANSACT" in hdr_dedup) and (
                        ("CREDIT" in header_joined and "DEBIT" in header_joined)
                        or ("CR" in hdr_dedup and "DEB" in hdr_dedup)
                    ):
                        last_isin = ""
                        last_sec = ""
                        for row in tbl[1:]:
                            cells = [_clean(c) for c in row]
                            if len(cells) < 8:
                                continue
                            isin = cells[0] or last_isin
                            sec = cells[1] or last_sec
                            if cells[0]:
                                last_isin = cells[0]
                            if cells[1]:
                                last_sec = cells[1]
                            dt = _parse_date(cells[3])
                            if not dt or not isin:
                                continue
                            cr = _dec(cells[5])
                            dr = _dec(cells[6])
                            if cr <= 0 and dr <= 0:
                                continue
                            tx_type = "BUY" if cr > 0 else "SELL"
                            units = cr if cr > 0 else dr
                            transactions.append(
                                {
                                    "execution_date": dt,
                                    "asset_class": _classify_demat_asset(isin, sec),
                                    "instrument_name": sec,
                                    "isin": isin,
                                    "symbol": None,
                                    "folio_no": None,
                                    "transaction_type": tx_type,
                                    "quantity": units,
                                    "unit_price": Decimal("0"),
                                    "gross_amount": Decimal("0"),
                                    "exchange": "CDSL",
                                    "external_order_id": None,
                                    "order_status": "EXECUTED",
                                    "source_system": "CDSL_CAS",
                                    "market": "IN",
                                    "currency": "INR",
                                }
                            )

                    # B. Demat Equity / ETF / MF Holdings Table
                    elif ("ISIN" in header_joined and "CURRENT" in header_joined and "FREE" in header_joined and "MARKET PRICE" in header_joined):
                        for row in tbl[1:]:
                            cells = [_clean(c) for c in row]
                            if not cells:
                                continue
                            first = cells[0]
                            if first.upper().startswith("PORTFOLIO VALUE"):
                                m_val = re.search(r"([0-9,]+\.\d+)", first)
                                _flush_demat_block(_dec(m_val.group(1)) if m_val else Decimal("0"))
                                continue
                            if len(cells) < 9 or not re.match(r"^IN[A-Z0-9]{10}$", first.upper()):
                                continue
                            isin = first.upper()
                            sec = cells[1]
                            qty = _dec(cells[2])
                            price = _dec(cells[7])
                            val = _dec(cells[8])
                            if qty <= 0 and val <= 0:
                                continue
                            pending_demat_total += val
                            pending_demat_rows.append(
                                {
                                    "asset_class": _classify_demat_asset(isin, sec, is_bond=False),
                                    "instrument_name": sec,
                                    "isin": isin,
                                    "symbol": None,
                                    "amc_or_exchange": "CDSL",
                                    "category": "Demat",
                                    "sub_category": None,
                                    "folio_no": None,
                                    "source_platform": "CDSL_CAS",
                                    "quantity": qty,
                                    "avg_buy_price": Decimal("0"),
                                    "invested_value": Decimal("0"),
                                    "current_price": price,
                                    "current_value": val,
                                    "unrealized_pnl": Decimal("0"),
                                    "xirr_pct": None,
                                    "source_system": "CDSL_CAS",
                                    "market": "IN",
                                    "currency": "INR",
                                    "as_of_date": as_of_date,
                                }
                            )

                    # C. Demat Bonds / NCD Holdings Table
                    elif ("ISIN" in header_joined and "COUPON" in header_joined and "MATURITY" in header_joined):
                        for row in tbl[1:]:
                            cells = [_clean(c) for c in row]
                            if not cells:
                                continue
                            first = cells[0]
                            if first.upper().startswith("PORTFOLIO VALUE"):
                                m_val = re.search(r"([0-9,]+\.\d+)", first)
                                bond_total = _dec(m_val.group(1)) if m_val else Decimal("0")
                                _flush_demat_block(bond_total, is_bond_flush=True)
                                continue
                            if len(cells) < 8 or not re.match(r"^IN[A-Z0-9]{10}$", first.upper()):
                                continue
                            isin = first.upper()
                            sec = cells[1]
                            qty = _dec(cells[4])
                            price = _dec(cells[6])
                            val = _dec(cells[7])
                            pending_demat_total += val
                            pending_demat_rows.append(
                                {
                                    "asset_class": "Bond",
                                    "instrument_name": sec,
                                    "isin": isin,
                                    "symbol": None,
                                    "amc_or_exchange": "CDSL",
                                    "category": "Bond / NCD",
                                    "sub_category": None,
                                    "folio_no": None,
                                    "source_platform": "CDSL_CAS",
                                    "quantity": qty,
                                    "avg_buy_price": _dec(cells[5]),
                                    "invested_value": qty * _dec(cells[5]),
                                    "current_price": price,
                                    "current_value": val,
                                    "unrealized_pnl": val - (qty * _dec(cells[5])),
                                    "xirr_pct": None,
                                    "source_system": "CDSL_CAS",
                                    "market": "IN",
                                    "currency": "INR",
                                    "as_of_date": as_of_date,
                                }
                            )

                    # D. Mutual Fund SoA Holdings Table (CAMS + KFintech)
                    elif ("SCHEME NAME" in header_joined and "FOLIO" in header_joined) or (
                        "SCHEME NAME" in sub_header_joined and "FOLIO" in sub_header_joined
                    ):
                        start_idx = 2 if ("SCHEME NAME" in sub_header_joined) else 1
                        for row in tbl[start_idx:]:
                            cells = [_clean(c) for c in row]
                            if len(cells) < 8:
                                continue
                            scheme, isin, folio = cells[0], re.sub(r"[^A-Z0-9]", "", cells[1].upper()), cells[2]
                            if not re.match(r"^INF[A-Z0-9]{9}$", isin):
                                continue
                            # Strip scheme code prefix like "66Y - Aditya Birla..."
                            scheme_clean = re.sub(r"^[A-Z0-9]{2,8}\s*-\s*", "", scheme).strip()
                            units = _dec(cells[3])
                            nav = _dec(cells[4])
                            inv = _dec(cells[5])
                            val = _dec(cells[6])
                            pnl = _dec(cells[7]) if len(cells) > 7 else (val - inv)
                            holdings.append(
                                {
                                    "asset_class": "Mutual Fund",
                                    "instrument_name": scheme_clean or scheme,
                                    "isin": isin,
                                    "symbol": None,
                                    "amc_or_exchange": "MF/RTA",
                                    "category": "Mutual Fund SoA",
                                    "sub_category": None,
                                    "folio_no": folio,
                                    "source_platform": "CDSL_CAS",
                                    "quantity": units,
                                    "avg_buy_price": (inv / units) if units > 0 else Decimal("0"),
                                    "invested_value": inv,
                                    "current_price": nav,
                                    "current_value": val,
                                    "unrealized_pnl": pnl,
                                    "xirr_pct": None,
                                    "source_system": "CDSL_CAS",
                                    "market": "IN",
                                    "currency": "INR",
                                    "as_of_date": as_of_date,
                                }
                            )

                    # E. Mutual Fund SoA Transactions Table (CAMS + KFintech)
                    elif ("ISIN" in header_joined and "TRANSACTION DESCRIPTION" in sub_header_joined):
                        m_isin = re.search(r"ISIN\s*:\s*(INF[A-Z0-9]{9})", header_joined, re.I)
                        isin = m_isin.group(1).upper() if m_isin else ""
                        for row in tbl[2:]:
                            cells = [_clean(c) for c in row]
                            if len(cells) < 6:
                                continue
                            dt = _parse_date(cells[0])
                            desc = cells[1]
                            if not dt or not desc or "BALANCE" in desc.upper():
                                continue
                            amt = abs(_dec(cells[2]))
                            nav = _dec(cells[3])
                            units = _dec(cells[5])
                            u_desc = desc.upper()
                            tx_type = (
                                "SELL"
                                if any(k in u_desc for k in ("REDEMPTION", "SWITCH OUT", "SELL", "WITHDRAWAL")) or units < 0
                                else "BUY"
                            )
                            transactions.append(
                                {
                                    "execution_date": dt,
                                    "asset_class": "Mutual Fund",
                                    "instrument_name": desc[:80],
                                    "isin": isin or None,
                                    "symbol": None,
                                    "folio_no": None,
                                    "transaction_type": tx_type,
                                    "quantity": abs(units),
                                    "unit_price": nav,
                                    "gross_amount": amt,
                                    "exchange": "MF/RTA",
                                    "external_order_id": None,
                                    "order_status": "EXECUTED",
                                    "source_system": "CDSL_CAS",
                                    "market": "IN",
                                    "currency": "INR",
                                }
                            )

            # Flush any trailing demat block
            _flush_demat_block(pending_demat_total)
        finally:
            pdf.close()

        return ParsedStatement(
            statement_type="cdsl_cas",
            holdings=holdings,
            transactions=transactions,
            period_start=period_start,
            period_end=period_end,
        )


register_parser(CdslCasParser())
