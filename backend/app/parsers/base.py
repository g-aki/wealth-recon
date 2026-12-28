from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import logging
from pathlib import Path
import re
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class ParsedStatement:
    statement_type: str
    holdings: List[Dict[str, Any]] = field(default_factory=list)
    transactions: List[Dict[str, Any]] = field(default_factory=list)
    fund_ledger: List[Dict[str, Any]] = field(default_factory=list)
    us_lots: List[Dict[str, Any]] = field(default_factory=list)
    bank_transactions: List[Dict[str, Any]] = field(default_factory=list)
    epf_entries: List[Dict[str, Any]] = field(default_factory=list)
    period_start: Optional[str] = None
    period_end: Optional[str] = None
    warnings: List[str] = field(default_factory=list)


class BasePlatformParser(ABC):
    """Isolated parser interface per platform. Adding a new platform never touches existing ones."""

    platform_name: str
    folder_names: tuple[str, ...]
    supported_extensions: tuple[str, ...]

    def can_parse(self, file_path: Path) -> bool:
        return (
            file_path.parent.name.lower() in self.folder_names
            and file_path.suffix.lower() in self.supported_extensions
        )

    @abstractmethod
    def parse(self, file_path: Path) -> ParsedStatement:
        raise NotImplementedError


_PARSERS: List[BasePlatformParser] = []


def register_parser(parser: BasePlatformParser) -> BasePlatformParser:
    _PARSERS.append(parser)
    return parser


def _auto_detect_platform(file_path: Path) -> Optional[str]:
    name = file_path.name.lower()
    ext = file_path.suffix.lower()

    if any(k in name for k in ("groww", "stocks_order_history", "stocks_holdings_statement", "mutual_funds_")):
        return "Groww"
    if any(k in name for k in ("paytm", "tradebook_eq_", "ledger_af")):
        return "Paytm Money"
    if any(k in name for k in ("holdings-", "tradebook-")) and ext in (".xlsx", ".xls", ".csv"):
        return "Zerodha"
    if "_txn" in name and ext == ".pdf":
        return "CDSL_CAS"
    if any(k in name for k in ("cdsl",)) and ext == ".pdf":
        return "CDSL_CAS"
    if any(k in name for k in ("cams", "currentvaluation", "as233")):
        return "CAMS"
    if any(k in name for k in ("schwab", "swchwab", "fidelity", "fidility", "espp")) and ext in (".csv", ".pdf"):
        return "US Stocks"
    if any(k in name for k in ("hdfc", "idfc", "sbi_", "sbi-", "icici", "axis", "kotak", "bank")):
        return "Bank"
    if any(k in name for k in ("epf", "epfo", "passbook", "uan")) or (
        ext == ".pdf" and re.match(r"^[a-z]{5}\d{10,20}", name)
    ):
        return "EPF"
    return None


def _has_records(parsed: ParsedStatement) -> bool:
    return bool(
        parsed.holdings
        or parsed.transactions
        or parsed.fund_ledger
        or parsed.us_lots
        or parsed.bank_transactions
        or parsed.epf_entries
    )


def detect_actual_parser(
    file_path: Path, exclude_platform: Optional[str] = None
) -> Optional[tuple[BasePlatformParser, ParsedStatement]]:
    """Probe registered parsers by filename & content (ignoring parent folder) to identify actual file type."""
    ext = file_path.suffix.lower()
    guessed = _auto_detect_platform(file_path)
    ordered = list(_PARSERS)
    if guessed:
        ordered.sort(key=lambda p: 0 if p.platform_name == guessed else 1)

    for parser in ordered:
        if exclude_platform and parser.platform_name == exclude_platform:
            continue
        if ext not in parser.supported_extensions:
            continue
        try:
            parsed = parser.parse(file_path)
            if _has_records(parsed):
                return parser, parsed
        except Exception as exc:
            logger.debug("Parser probe %s failed on %s: %s", parser.platform_name, file_path.name, exc)
            continue
    return None


def resolve_parser(file_path: Path) -> Optional[BasePlatformParser]:
    for parser in _PARSERS:
        if parser.can_parse(file_path):
            return parser

    # Auto-detect fallback for files uploaded to "Auto" or unrecognized folders
    ext = file_path.suffix.lower()
    guessed_platform = _auto_detect_platform(file_path)
    if guessed_platform:
        for parser in _PARSERS:
            if parser.platform_name == guessed_platform and ext in parser.supported_extensions:
                return parser

    # Last-resort content probe across parsers supporting this extension
    for parser in _PARSERS:
        if ext not in parser.supported_extensions:
            continue
        try:
            parsed = parser.parse(file_path)
            if _has_records(parsed):
                return parser
        except Exception as exc:
            logger.debug("Parser probe %s failed on %s: %s", parser.platform_name, file_path.name, exc)
            continue

    return None


def list_registered_parsers() -> List[BasePlatformParser]:
    return list(_PARSERS)
