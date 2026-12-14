import csv
import re
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Dict, List, Optional

from app.parsers.base import BasePlatformParser, ParsedStatement, register_parser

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

        # Infer symbol from filename prefix if formatted like TICKER_...csv
        stem_match = re.match(r"^([A-Z]{2,5})[_\-\s]", file_path.stem.upper())
        symbol = stem_match.group(1) if stem_match else "US_RSU_EQUITY"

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
        )


register_parser(UsSchwabLotsParser())
register_parser(UsEsppPurchaseParser())
register_parser(UsRsuLotParser())
