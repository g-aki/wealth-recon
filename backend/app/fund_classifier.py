"""Shared Indian mutual fund & security asset-class classifier.

Used by both rebalancing (asset allocation buckets) and capital-gains taxation
(equity vs debt s.50AA vs gold vs hybrid) so both views agree on every instrument.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional, Tuple


_GOLD_RE = re.compile(
    r"\b(gold|goldbees|silver|silverbees|sgb|sovereign\s*gold)\b",
    re.I,
)

_HYBRID_RE = re.compile(
    r"\b("
    r"hybrid|balanced\s*advantage|balanced\s*fund|aggressive\s*hybrid|"
    r"conservative\s*hybrid|dynamic\s*asset|multi[\s-]*asset|equity\s*savings|"
    r"arbitrage|baf\b"
    r")\b",
    re.I,
)

_DEBT_RE = re.compile(
    r"\b("
    r"liquid|liquidbees|overnight|ultra[\s-]*short|low[\s-]*duration|"
    r"short[\s-]*duration|short[\s-]*term|medium[\s-]*duration|medium[\s-]*term|"
    r"long[\s-]*duration|long[\s-]*term|money\s*market|dynamic\s*bond|"
    r"corporate\s*bond|banking\s*(?:&|and)\s*psu|psu\s*debt|gilt|g[\s-]*sec|"
    r"treasury|t[\s-]*bill|sdl|credit\s*risk|floater|floating\s*rate|"
    r"target\s*maturity|bharat\s*bond|debt\s*fund|bond\s*fund|income\s*fund|"
    r"income\s*builder|savings\s*fund|constant\s*maturity|fmp|fixed\s*maturity|"
    r"ncd|debenture|bond\b|gsec|zero\s*coupon"
    r")\b",
    re.I,
)

_CONSERVATIVE_HYBRID_RE = re.compile(r"\b(conservative\s*hybrid|debt[\s-]*oriented)\b", re.I)
_EQUITY_HYBRID_RE = re.compile(r"\b(arbitrage|equity\s*savings|aggressive\s*hybrid)\b", re.I)


def classify_indian_instrument(
    asset_class: Optional[str],
    instrument_name: Optional[str],
    category: Optional[str] = None,
) -> str:
    """Classify an Indian holding or transaction into EQUITY, DEBT, GOLD, or HYBRID."""
    ac = str(asset_class or "").strip().upper()
    name = str(instrument_name or "").strip()
    cat = str(category or "").strip()
    haystack = f"{cat} {name}".strip()

    if ac == "BOND" or ac == "DEBT":
        return "DEBT"
    if ac == "GOLD":
        return "GOLD"

    # Gold / Silver ETFs, Funds, and Sovereign Gold Bonds
    if _GOLD_RE.search(haystack):
        return "GOLD"

    # Direct stocks are equity unless obviously a gold/debt security handled above
    if ac == "EQUITY":
        return "EQUITY"

    # Hybrid mutual funds before generic debt keywords (e.g. "Conservative Hybrid" contains "Hybrid")
    if _HYBRID_RE.search(haystack):
        return "HYBRID"

    # Debt mutual funds & debt ETFs (LiquidBees, Gilt, Bharat Bond, Corporate Bond, etc.)
    if _DEBT_RE.search(haystack):
        return "DEBT"

    return "EQUITY"


def classify_tax_asset_type(
    asset_class: Optional[str],
    instrument_name: Optional[str],
    category: Optional[str] = None,
    market: str = "IN",
    is_listed: bool = True,
) -> str:
    """Map an instrument to the dated capital-gains tax-rule category."""
    if str(market or "IN").upper() == "US":
        return "US_EQUITY"

    ac = str(asset_class or "").strip().upper()
    bucket = classify_indian_instrument(asset_class, instrument_name, category=category)
    haystack = f"{category or ''} {instrument_name or ''}"

    if ac == "BOND":
        return "IN_LISTED_BOND" if is_listed else "IN_UNLISTED_BOND"
    if bucket == "GOLD":
        return "IN_GOLD_ETF" if ac == "ETF" else "IN_GOLD_MF"
    if bucket == "DEBT":
        return "IN_LISTED_BOND" if (ac == "ETF" and "BOND" in haystack.upper()) else "IN_DEBT_MF"
    if bucket == "HYBRID":
        if _CONSERVATIVE_HYBRID_RE.search(haystack):
            return "IN_DEBT_MF"
        if _EQUITY_HYBRID_RE.search(haystack):
            return "IN_EQUITY_MF"
        return "IN_HYBRID_MF"
    if ac == "MUTUAL FUND":
        return "IN_EQUITY_MF"
    return "IN_LISTED_EQUITY"


def rebalance_bucket_allocations(
    holding: Dict[str, Any],
) -> Tuple[Tuple[str, float], ...]:
    """Return weighted (bucket_name, fraction) pairs summing to 1.0 for rebalancing.

    Preserves total gross assets exactly when summed across holdings.
    """
    bucket = classify_indian_instrument(
        holding.get("asset_class"),
        holding.get("instrument_name"),
        holding.get("category"),
    )
    if bucket == "GOLD":
        return (("Gold", 1.0),)
    if bucket == "DEBT":
        return (("Debt & Retirement", 1.0),)
    if bucket == "HYBRID":
        name = str(holding.get("instrument_name") or "")
        if _CONSERVATIVE_HYBRID_RE.search(name):
            return (("Indian Equity", 0.25), ("Debt & Retirement", 0.75))
        return (("Indian Equity", 0.65), ("Debt & Retirement", 0.35))
    return (("Indian Equity", 1.0),)
