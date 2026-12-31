import csv
import logging
import re
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Dict, List, Optional

from app.parsers.base import BasePlatformParser, ParsedStatement, register_parser

logger = logging.getLogger(__name__)

KNOWN_US_ETFS = {
    "SMH", "QQQ", "SPY", "VOO", "VTI", "IVV", "SOXX", "ARKK",
    "VT", "VXUS", "SCHD", "GLD", "SLV", "IWM", "DIA", "XLK", "XLF", "XLV",
}


def _dec(val: object, default: str = "0") -> Decimal:
    if val is None:
        return Decimal(default)
    s = str(val).strip()
    if not s or s in ("-", "--", "N/A", "n/a"):
        return Decimal(default)
    s = s.replace("$", "").replace(",", "").replace("%", "").strip()
    try:
        return Decimal(s)
    except InvalidOperation:
        return Decimal(default)


def _parse_us_date(val: object) -> Optional[str]:
    if val is None:
        return None
    s = str(val).strip()
    if not s or s in ("-", "--"):
        return None
    for fmt in ("%m/%d/%Y", "%m-%d-%Y", "%b-%d-%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _read_csv_rows(file_path: Path) -> List[List[str]]:
    text = file_path.read_text(encoding="utf-8-sig", errors="replace")
    return list(csv.reader(text.splitlines()))


def _classify_us_asset(symbol: str) -> str:
    return "ETF" if symbol.strip().upper() in KNOWN_US_ETFS else "Equity"


def _aggregate_lots_to_holdings(lots: List[Dict]) -> List[Dict]:
    grouped: Dict[tuple, Dict] = {}
    for lot in lots:
        key = (lot["symbol"], lot["asset_class"], lot["broker_platform"], lot["source_system"])
        g = grouped.setdefault(
            key,
            {
                "symbol": lot["symbol"],
                "asset_class": lot["asset_class"],
                "broker_platform": lot["broker_platform"],
                "source_system": lot["source_system"],
                "qty": Decimal("0"),
                "cost_basis": Decimal("0"),
                "market_value": Decimal("0"),
                "gain_loss": Decimal("0"),
                "latest_price": Decimal(lot["current_price"]),
                "latest_date": lot["acquired_date"],
            },
        )
        g["qty"] += Decimal(lot["quantity"])
        g["cost_basis"] += Decimal(lot["cost_basis"])
        g["market_value"] += Decimal(lot["market_value"])
        g["gain_loss"] += Decimal(lot["gain_loss"])
        if lot["acquired_date"] >= g["latest_date"]:
            g["latest_date"] = lot["acquired_date"]
            g["latest_price"] = Decimal(lot["current_price"])

    holdings: List[Dict] = []
    for g in grouped.values():
        qty = g["qty"]
        avg_cost = (g["cost_basis"] / qty).quantize(Decimal("0.0001")) if qty > 0 else Decimal("0")
        holdings.append(
            {
                "source_system": g["source_system"],
                "asset_class": g["asset_class"],
                "instrument_name": g["symbol"],
                "isin": None,
                "symbol": g["symbol"],
                "amc_or_exchange": "US Market (NASDAQ/NYSE)",
                "category": "US Equity/ETF",
                "sub_category": g["broker_platform"],
                "folio_no": None,
                "source_platform": g["broker_platform"],
                "quantity": str(qty.quantize(Decimal("0.0001"))),
                "avg_buy_price": str(avg_cost),
                "invested_value": str(g["cost_basis"].quantize(Decimal("0.01"))),
                "current_price": str(g["latest_price"].quantize(Decimal("0.0001"))),
                "current_value": str(g["market_value"].quantize(Decimal("0.01"))),
                "unrealized_pnl": str(g["gain_loss"].quantize(Decimal("0.01"))),
                "xirr_pct": None,
                "as_of_date": date.today().isoformat(),
                "market": "US",
                "currency": "USD",
            }
        )
    return holdings


def _lots_to_transactions(lots: List[Dict]) -> List[Dict]:
    txs: List[Dict] = []
    for lot in lots:
        txs.append(
            {
                "source_system": lot["source_system"],
                "asset_class": lot["asset_class"],
                "instrument_name": lot["symbol"],
                "isin": None,
                "symbol": lot["symbol"],
                "folio_no": lot.get("plan_id") or lot.get("share_source"),
                "transaction_type": "BUY",
                "quantity": lot["quantity"],
                "unit_price": lot["cost_per_share"],
                "gross_amount": lot["cost_basis"],
                "exchange": "US",
                "external_order_id": None,
                "execution_date": lot["acquired_date"],
                "order_status": "Executed",
                "market": "US",
                "currency": "USD",
            }
        )
    return txs


class UsSchwabLotsParser(BasePlatformParser):
    """Parser for Charles Schwab Lot Details CSV (supports multi-ticker sections in one file)."""

    platform_name = "US_Schwab"
    folder_names = ("us stocks", "us_stocks", "us", "schwab", "auto")
    supported_extensions = (".csv",)

    def can_parse(self, file_path: Path) -> bool:
        if file_path.suffix.lower() != ".csv":
            return False
        head = file_path.read_text(encoding="utf-8-sig", errors="replace")[:1500]
        return "Lot Details" in head and "Open Date" in head and "Cost/Share" in head

    def parse(self, file_path: Path) -> ParsedStatement:
        rows = _read_csv_rows(file_path)
        current_symbol: Optional[str] = None
        lots: List[Dict] = []
        dates: List[str] = []

        for row in rows:
            if not row or all(not c.strip() for c in row):
                continue
            first = row[0].strip()

            m = re.match(r"^([A-Z0-9.\-]+)\s+Lot Details\b", first)
            if m:
                current_symbol = m.group(1).upper()
                continue

            if first in ("Open Date", "Total"):
                continue

            open_dt = _parse_us_date(first)
            if not open_dt or not current_symbol or len(row) < 9:
                continue

            qty = _dec(row[1])
            price = _dec(row[2])
            cost_per_share = _dec(row[3])
            market_val = _dec(row[4])
            cost_basis = _dec(row[5])
            gain_loss = _dec(row[6])
            gain_loss_pct = _dec(row[7])
            holding_period = row[8].strip() or "Short Term"
            asset_class = _classify_us_asset(current_symbol)
            dates.append(open_dt)

            lots.append(
                {
                    "source_system": "US_Schwab",
                    "broker_platform": "Schwab",
                    "asset_class": asset_class,
                    "symbol": current_symbol,
                    "instrument_name": current_symbol,
                    "plan_id": None,
                    "share_source": "Brokerage",
                    "acquired_date": open_dt,
                    "grant_date": None,
                    "holding_period_met_date": None,
                    "quantity": str(qty.quantize(Decimal("0.0001"))),
                    "available_to_sell": str(qty.quantize(Decimal("0.0001"))),
                    "cost_per_share": str(cost_per_share.quantize(Decimal("0.000001"))),
                    "cost_basis": str(cost_basis.quantize(Decimal("0.01"))),
                    "current_price": str(price.quantize(Decimal("0.0001"))),
                    "market_value": str(market_val.quantize(Decimal("0.01"))),
                    "gain_loss": str(gain_loss.quantize(Decimal("0.01"))),
                    "gain_loss_pct": str(gain_loss_pct.quantize(Decimal("0.01"))),
                    "holding_period": holding_period,
                    "currency": "USD",
                }
            )

        return ParsedStatement(
            statement_type="us_schwab_lots",
            holdings=_aggregate_lots_to_holdings(lots),
            transactions=_lots_to_transactions(lots),
            us_lots=lots,
            period_start=min(dates) if dates else None,
            period_end=max(dates) if dates else None,
        )


class UsEsppPurchaseParser(BasePlatformParser):
    """Parser for US ESPP Purchase History CSV (Purchase Date, Symbol, Plan Id, Market Value, ...)."""

    platform_name = "US_ESPP"
    folder_names = ("us stocks", "us_stocks", "us", "espp", "auto")
    supported_extensions = (".csv",)

    def can_parse(self, file_path: Path) -> bool:
        if file_path.suffix.lower() != ".csv":
            return False
        head = file_path.read_text(encoding="utf-8-sig", errors="replace")[:1500]
        return "Purchase Date" in head and "Shares Purchased" in head and "Subscription FMV" in head

    def parse(self, file_path: Path) -> ParsedStatement:
        rows = _read_csv_rows(file_path)
        header_idx: Optional[int] = None
        for idx, row in enumerate(rows):
            if row and row[0].strip() == "Purchase Date":
                header_idx = idx
                break
        if header_idx is None:
            return ParsedStatement(statement_type="us_espp_purchases")

        cutoff = (date.today() - timedelta(days=365)).isoformat()
        lots: List[Dict] = []
        dates: List[str] = []

        for row in rows[header_idx + 1 :]:
            if not row or not row[0].strip() or row[0].strip().lower() == "totals":
                continue
            acq_dt = _parse_us_date(row[0])
            if not acq_dt or len(row) < 9:
                continue

            symbol = row[1].strip().upper()
            plan_id = row[2].strip() or None
            market_val = _dec(row[3])
            purchase_price = _dec(row[5])
            hp_met_dt = _parse_us_date(row[6])
            qty = _dec(row[7])
            avail = _dec(row[8])

            cost_basis = (qty * purchase_price).quantize(Decimal("0.01"))
            cur_price = (market_val / qty).quantize(Decimal("0.0001")) if qty > 0 else Decimal("0")
            gain_loss = (market_val - cost_basis).quantize(Decimal("0.01"))
            gain_pct = ((gain_loss / cost_basis) * Decimal("100")).quantize(Decimal("0.01")) if cost_basis > 0 else Decimal("0")
            holding_period = "Long Term" if acq_dt <= cutoff else "Short Term"
            dates.append(acq_dt)

            lots.append(
                {
                    "source_system": "US_Schwab",
                    "broker_platform": "Schwab",
                    "asset_class": _classify_us_asset(symbol),
                    "symbol": symbol,
                    "instrument_name": symbol,
                    "plan_id": plan_id,
                    "share_source": "ESPP",
                    "acquired_date": acq_dt,
                    "grant_date": _parse_us_date(row[9]) if len(row) > 9 else None,
                    "holding_period_met_date": hp_met_dt,
                    "quantity": str(qty.quantize(Decimal("0.0001"))),
                    "available_to_sell": str(avail.quantize(Decimal("0.0001"))),
                    "cost_per_share": str(purchase_price.quantize(Decimal("0.000001"))),
                    "cost_basis": str(cost_basis),
                    "current_price": str(cur_price),
                    "market_value": str(market_val.quantize(Decimal("0.01"))),
                    "gain_loss": str(gain_loss),
                    "gain_loss_pct": str(gain_pct),
                    "holding_period": holding_period,
                    "currency": "USD",
                }
            )

        return ParsedStatement(
            statement_type="us_espp_purchases",
            holdings=_aggregate_lots_to_holdings(lots),
            transactions=_lots_to_transactions(lots),
            us_lots=lots,
            period_start=min(dates) if dates else None,
            period_end=max(dates) if dates else None,
        )


class UsRsuLotParser(BasePlatformParser):
    """Parser for E*TRADE / Morgan Stanley RSU & SP Lot CSV (Date acquired, Quantity, Cost basis, ...)."""

    platform_name = "US_RSU"
    folder_names = ("us stocks", "us_stocks", "us", "etrade", "auto")
    supported_extensions = (".csv",)

    def can_parse(self, file_path: Path) -> bool:
        if file_path.suffix.lower() != ".csv":
            return False
        head = file_path.read_text(encoding="utf-8-sig", errors="replace")[:1500]
        return "Date acquired" in head and "Cost basis/share" in head and "Share source" in head

    def parse(self, file_path: Path) -> ParsedStatement:
        rows = _read_csv_rows(file_path)
        header_idx: Optional[int] = None
        for idx, row in enumerate(rows):
            if row and row[0].strip() == "Date acquired":
                header_idx = idx
                break
        if header_idx is None:
            return ParsedStatement(statement_type="us_rsu_lots")

        # Never guess ticker from filename stem (e.g. RSU_lots.csv would become "RSU");
        # always ask the user to confirm the ticker symbol before commit.
        symbol = "UNKNOWN_SYMBOL"
        warnings = [
            "RSU/ESPP CSV does not contain a ticker symbol column; please confirm the stock ticker before approving."
        ]

        lower_name = file_path.stem.lower()
        if "fidelity" in lower_name or "fidility" in lower_name:
            broker_platform = "Fidelity"
            source_system = "US_Fidelity"
        elif "etrade" in lower_name:
            broker_platform = "E*TRADE"
            source_system = "US_RSU"
        else:
            broker_platform = "RSU / Grant"
            source_system = "US_RSU"

        lots: List[Dict] = []
        dates: List[str] = []

        for row in rows[header_idx + 1 :]:
            if not row or not row[0].strip():
                continue
            acq_dt = _parse_us_date(row[0])
            if not acq_dt or len(row) < 11:
                continue

            qty = _dec(row[1])
            cost_basis = _dec(row[2])
            cost_per_share = _dec(row[3])
            market_val = _dec(row[4])
            gain_loss = _dec(row[5])
            grant_dt = _parse_us_date(row[8])
            share_source = row[9].strip() or "DO"
            raw_hp = row[10].strip().lower()
            holding_period = "Long Term" if "long" in raw_hp else "Short Term"
            cur_price = (market_val / qty).quantize(Decimal("0.0001")) if qty > 0 else Decimal("0")
            gain_pct = ((gain_loss / cost_basis) * Decimal("100")).quantize(Decimal("0.01")) if cost_basis > 0 else Decimal("0")
            dates.append(acq_dt)

            lots.append(
                {
                    "source_system": source_system,
                    "broker_platform": broker_platform,
                    "asset_class": _classify_us_asset(symbol),
                    "symbol": symbol,
                    "instrument_name": symbol,
                    "plan_id": None,
                    "share_source": share_source,
                    "acquired_date": acq_dt,
                    "grant_date": grant_dt,
                    "holding_period_met_date": None,
                    "quantity": str(qty.quantize(Decimal("0.0001"))),
                    "available_to_sell": str(qty.quantize(Decimal("0.0001"))),
                    "cost_per_share": str(cost_per_share.quantize(Decimal("0.000001"))),
                    "cost_basis": str(cost_basis.quantize(Decimal("0.01"))),
                    "current_price": str(cur_price),
                    "market_value": str(market_val.quantize(Decimal("0.01"))),
                    "gain_loss": str(gain_loss.quantize(Decimal("0.01"))),
                    "gain_loss_pct": str(gain_pct),
                    "holding_period": holding_period,
                    "currency": "USD",
                }
            )

        return ParsedStatement(
            statement_type="us_rsu_lots",
            holdings=_aggregate_lots_to_holdings(lots),
            transactions=_lots_to_transactions(lots),
            us_lots=lots,
            period_start=min(dates) if dates else None,
            period_end=max(dates) if dates else None,
            warnings=warnings,
        )


class FidelityDividendPdfParser(BasePlatformParser):
    """Parser for Fidelity NetBenefits 'Custom transaction summary' PDFs (Dividends & NRA Tax Withholding)."""

    platform_name = "US Stocks"
    folder_names = ("us stocks", "us_stocks", "us", "foreign stocks", "foreign_stocks", "fidelity")
    supported_extensions = (".pdf",)

    def can_parse(self, file_path: Path) -> bool:
        if file_path.suffix.lower() != ".pdf":
            return False
        name = file_path.name.lower()
        if any(k in name for k in ("fidelity", "fidility")):
            return True
        if file_path.parent.name.lower() in (*self.folder_names, "auto"):
            try:
                import pdfplumber

                with pdfplumber.open(file_path) as pdf:
                    first = (pdf.pages[0].extract_text() or "").lower() if pdf.pages else ""
                return "fidelity" in first and ("dividend income" in first or "custom transaction summary" in first)
            except Exception:
                return False
        return False

    def parse(self, file_path: Path) -> ParsedStatement:
        import pdfplumber

        stem_match = re.match(r"^([A-Z]{2,5})[_\-\s]", file_path.stem.upper())
        cand_sym = stem_match.group(1) if stem_match else None
        if cand_sym in (None, "CUSTOM", "FIDEL", "NETBE", "STOCK"):
            cand_sym = None
        sym = cand_sym
        txs: List[Dict[str, Any]] = []
        dates: List[str] = []
        period_start: Optional[str] = None
        period_end: Optional[str] = None

        date_re = re.compile(r"^[A-Za-z]{3}-\d{2}-\d{4}$")
        amt_re = re.compile(r"^(-?)\$([\d,]+\.\d{2})$")

        current_section: Optional[str] = None

        with pdfplumber.open(file_path) as pdf:
            full_text = "\n".join((p.extract_text() or "") for p in pdf.pages)
            low_full = full_text.lower()
            if not sym:
                if "broadcom" in low_full or "avgo" in low_full:
                    sym = "AVGO"
                elif "microsoft" in low_full or "msft" in low_full:
                    sym = "MSFT"
                else:
                    sym = "UNKNOWN_SYMBOL"
            m_part = re.search(r"Participant\s+number[^:\n]*:\s*\**(\d{4})", full_text, re.I)
            acct_tag = m_part.group(1) if m_part else re.sub(r"[^A-Z0-9]", "", file_path.stem.upper())[:8]

            m_period = re.search(r"From\s+([A-Za-z]{3}-\d{2}-\d{4})\s+to\s+([A-Za-z]{3}-\d{2}-\d{4})", full_text)
            if m_period:
                try:
                    period_start = datetime.strptime(m_period.group(1), "%b-%d-%Y").date().isoformat()
                    period_end = datetime.strptime(m_period.group(2), "%b-%d-%Y").date().isoformat()
                except ValueError as exc:
                    logger.warning(
                        "Could not parse Fidelity dividend PDF period (%r, %r) in %s: %s",
                        m_period.group(1),
                        m_period.group(2),
                        file_path.name,
                        exc,
                    )

            row_seq = 0
            for page in pdf.pages:
                words = page.extract_words() or []
                # Group words into visual lines by top coordinate (3pt tolerance)
                lines: List[Tuple[float, List[Dict[str, Any]]]] = []
                for w in sorted(words, key=lambda x: (x["top"], x["x0"])):
                    if lines and abs(w["top"] - lines[-1][0]) <= 3.5:
                        lines[-1][1].append(w)
                    else:
                        lines.append((w["top"], [w]))

                # Track section headings across pages
                page_date_rows: List[Tuple[float, str]] = []
                page_amt_tokens: List[Tuple[float, str]] = []

                for top, line_words in lines:
                    line_txt = " ".join(w["text"] for w in line_words).strip()
                    low = line_txt.lower()
                    if low == "dividend income":
                        current_section = "DIVIDEND"
                        continue
                    if low in ("nonresident alien withholding", "foreign tax paid", "us backup tax withholding"):
                        current_section = "TAX_WITHHOLDING"
                        continue
                    if low in ("interest income", "stock sales"):
                        current_section = "OTHER"
                        continue

                    if current_section not in ("DIVIDEND", "TAX_WITHHOLDING"):
                        continue

                    # Date token in left column (x0 < 120)
                    first_w = line_words[0]
                    if first_w["x0"] < 120 and date_re.match(first_w["text"]):
                        page_date_rows.append((top, first_w["text"]))

                    # Amount token in right column (x0 >= 420)
                    for w in line_words:
                        if w["x0"] >= 420 and amt_re.match(w["text"]):
                            page_amt_tokens.append((top, w["text"]))

                # Pair each date row on this page with the nearest amount token within ±14pt vertically
                if current_section in ("DIVIDEND", "TAX_WITHHOLDING"):
                    used_amt_indices: set[int] = set()
                    for d_top, d_str in page_date_rows:
                        best_idx: Optional[int] = None
                        best_dist = 999.0
                        for ai, (a_top, _a_str) in enumerate(page_amt_tokens):
                            if ai in used_amt_indices:
                                continue
                            dist = abs(a_top - d_top)
                            if dist <= 14.0 and dist < best_dist:
                                best_dist = dist
                                best_idx = ai
                        if best_idx is None:
                            continue
                        used_amt_indices.add(best_idx)
                        a_str = page_amt_tokens[best_idx][1]
                        m_amt = amt_re.match(a_str)
                        if not m_amt:
                            continue
                        sign, num_s = m_amt.groups()
                        try:
                            iso_dt = datetime.strptime(d_str, "%b-%d-%Y").date().isoformat()
                        except ValueError:
                            continue
                        amt = _dec(num_s)
                        if amt == 0:
                            continue
                        if current_section == "TAX_WITHHOLDING":
                            # Withholding is negative in Fidelity PDF (-$36.14); positive ($0.75) is a tax refund/adjustment
                            stored_amt = amt if sign == "-" else -amt
                            label = "NRA Tax" if sign == "-" else "NRA Tax Adj"
                        else:
                            stored_amt = -amt if sign == "-" else amt
                            label = "Dividend"

                        row_seq += 1
                        dates.append(iso_dt)
                        txs.append(
                            {
                                "source_system": "Fidelity_PDF",
                                "asset_class": "Equity",
                                "instrument_name": f"{sym} (Fidelity {label})",
                                "isin": None,
                                "symbol": sym,
                                "folio_no": None,
                                "transaction_type": current_section,
                                "quantity": "0",
                                "unit_price": "0",
                                "gross_amount": str(stored_amt.quantize(Decimal("0.01"))),
                                "execution_date": iso_dt,
                                "exchange": "NASDAQ",
                                "order_status": "EXECUTED",
                                "external_order_id": f"FID-{acct_tag}-{current_section[:3]}-{iso_dt}-{sym}-{row_seq}",
                                "market": "US",
                                "currency": "USD",
                            }
                        )

        return ParsedStatement(
            statement_type="us_dividend_pdf",
            holdings=[],
            transactions=txs,
            period_start=period_start or (min(dates) if dates else None),
            period_end=period_end or (max(dates) if dates else None),
        )


register_parser(UsSchwabLotsParser())
register_parser(UsEsppPurchaseParser())
register_parser(UsRsuLotParser())
register_parser(FidelityDividendPdfParser())
