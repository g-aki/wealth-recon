from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple

import pdfplumber


# ---------------------------------------------------------------------------
# PII Masking & Decimal Helpers
# ---------------------------------------------------------------------------


def mask_pan(value: Optional[str]) -> Optional[str]:
    """Mask PAN keeping only last 4 characters (e.g., XXXXX1234X -> XXXXXX234X)."""
    if not value:
        return None
    cleaned = re.sub(r"\s+", "", value.strip().upper())
    if len(cleaned) <= 4:
        return "X" * len(cleaned)
    return ("X" * (len(cleaned) - 4)) + cleaned[-4:]


def mask_identifier(value: Optional[str], visible_tail: int = 4) -> Optional[str]:
    """Mask sensitive IDs (bank account, UAN, employee code, PF number) keeping only tail."""
    if not value:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) <= visible_tail:
        return "X" * len(cleaned)
    return ("X" * (len(cleaned) - visible_tail)) + cleaned[-visible_tail:]


def to_decimal(value: Any, default: Optional[Decimal] = None) -> Optional[Decimal]:
    """Parse numeric/currency string into Decimal safely without float rounding."""
    if value is None:
        return default
    if isinstance(value, Decimal):
        return value
    if isinstance(value, (int, float)):
        return Decimal(str(value))
    s = str(value).strip()
    if not s or s in ("-", "--", "N/A", "NA", "nil", "Nil"):
        return default
    # Strip currency symbols, commas, and whitespace
    s = re.sub(r"[₹$,\s]|Rs\.?|INR", "", s, flags=re.IGNORECASE).strip()
    # Handle parentheses for negative numbers e.g. (123.45)
    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1].strip()
    try:
        return Decimal(s)
    except (InvalidOperation, ValueError):
        return default


# ---------------------------------------------------------------------------
# Canonical Salary Data Model
# ---------------------------------------------------------------------------


@dataclass
class SalaryComponent:
    original_label: str
    normalized_name: str
    category: str
    component_type: str  # EARNING | DEDUCTION | EMPLOYER_CONTRIBUTION | STATUTORY_SUMMARY
    amount: Decimal = Decimal("0.00")
    arrear_amount: Optional[Decimal] = None
    reference_amount: Optional[Decimal] = None
    ytd_amount: Optional[Decimal] = None
    currency: str = "INR"
    source_page: int = 1
    extraction_method: str = "table"
    confidence: float = 1.0
    is_non_cash_perq: bool = False
    is_unknown: bool = False


@dataclass
class SalaryMetadata:
    employer_name: Optional[str] = None
    employer_legal_entity: Optional[str] = None
    payroll_provider: Optional[str] = None
    employee_name: Optional[str] = None
    employee_id_masked: Optional[str] = None
    designation: Optional[str] = None
    department: Optional[str] = None
    location: Optional[str] = None
    date_of_joining: Optional[str] = None
    pan_masked: Optional[str] = None
    uan_masked: Optional[str] = None
    pf_number_masked: Optional[str] = None
    bank_name: Optional[str] = None
    bank_account_masked: Optional[str] = None
    pay_period: Optional[str] = None  # YYYY-MM
    payslip_month: Optional[int] = None
    payslip_year: Optional[int] = None
    payment_date: Optional[str] = None
    paid_days: Optional[Decimal] = None
    working_days: Optional[Decimal] = None
    lop_days: Optional[Decimal] = None
    arrear_paid_days: Optional[Decimal] = None


@dataclass
class ParsedSalarySlip:
    metadata: SalaryMetadata
    earnings: List[SalaryComponent] = field(default_factory=list)
    deductions: List[SalaryComponent] = field(default_factory=list)
    employer_contributions: List[SalaryComponent] = field(default_factory=list)
    statutory_summaries: List[SalaryComponent] = field(default_factory=list)
    total_earnings: Optional[Decimal] = None
    total_deductions: Optional[Decimal] = None
    net_salary: Optional[Decimal] = None
    net_pay_in_words: Optional[str] = None
    gross_compensation: Optional[Decimal] = None
    ctc: Optional[Decimal] = None
    ytd_earnings: Optional[Decimal] = None
    ytd_deductions: Optional[Decimal] = None
    payslip_type: str = "REGULAR"  # REGULAR | BONUS | ARREARS | SUPPLEMENTARY | FNF
    parser_name: str = ""
    parser_version: str = "1.0.0"
    format_id: str = ""
    status: str = "PARSED"  # PARSED | UNSUPPORTED_FORMAT | NEEDS_REVIEW
    warnings: List[str] = field(default_factory=list)
    source_filename: Optional[str] = None


# ---------------------------------------------------------------------------
# Document Context & Detector
# ---------------------------------------------------------------------------


@dataclass
class PageContent:
    page_number: int
    text: str
    layout_text: str
    tables: List[List[List[str]]]


class SalaryDocumentContext:
    """Extracts and caches PDF text, layout text, and tables once per document."""

    def __init__(self, file_path: Path, pages: Optional[List[PageContent]] = None):
        self.file_path = Path(file_path)
        self.filename = self.file_path.name
        self._pages: Optional[List[PageContent]] = pages

    @classmethod
    def from_text(cls, filename: str, text: str, tables: Optional[List[List[List[str]]]] = None) -> "SalaryDocumentContext":
        """Create an in-memory context for unit tests without needing a real PDF on disk."""
        page = PageContent(
            page_number=1,
            text=text,
            layout_text=text,
            tables=tables or [],
        )
        return cls(Path(filename), pages=[page])

    @property
    def pages(self) -> List[PageContent]:
        if self._pages is None:
            self._pages = self._load_pdf()
        return self._pages

    @property
    def full_text(self) -> str:
        return "\n".join(p.text for p in self.pages if p.text)

    @property
    def full_text_lower(self) -> str:
        return self.full_text.lower()

    @property
    def is_scanned(self) -> bool:
        return len(self.full_text.strip()) < 40

    def _load_pdf(self) -> List[PageContent]:
        extracted: List[PageContent] = []
        with pdfplumber.open(self.file_path) as pdf:
            for idx, page in enumerate(pdf.pages, start=1):
                txt = page.extract_text() or ""
                try:
                    layout_txt = page.extract_text(layout=True) or txt
                except Exception:
                    layout_txt = txt
                raw_tables = page.extract_tables() or []
                clean_tables: List[List[List[str]]] = []
                for tbl in raw_tables:
                    clean_rows = [
                        [(cell or "").strip() for cell in row]
                        for row in tbl
                    ]
                    clean_tables.append(clean_rows)
                extracted.append(
                    PageContent(
                        page_number=idx,
                        text=txt,
                        layout_text=layout_txt,
                        tables=clean_tables,
                    )
                )
        return extracted


@dataclass
class DetectionResult:
    is_salary_document: bool
    confidence: float
    reasons: List[str] = field(default_factory=list)


class SalaryDocumentDetector:
    """Multi-signal detector that distinguishes payslips from broker/bank/EPF PDFs."""

    _POSITIVE_SIGNALS: Tuple[Tuple[str, float, str], ...] = (
        (r"\bpayslip\b|\bpay\s*slip\b|\bsalary\s*slip\b", 0.35, "payslip_heading"),
        (r"\bearnings\b", 0.15, "earnings_section"),
        (r"\bdeductions\b", 0.15, "deductions_section"),
        (r"\bnet\s*pay(?:able)?\b|\btake\s*home\b", 0.15, "net_pay_label"),
        (r"\bbasic\b", 0.10, "basic_salary_label"),
        (r"\b(?:hra|h\.r\.a|house\s*rent\s*allowance)\b", 0.10, "hra_label"),
        (r"\b(?:income\s*tax|tds|profession(?:al)?\s*tax|provident\s*fund|uan)\b", 0.10, "statutory_label"),
    )

    _NEGATIVE_SIGNALS: Tuple[Tuple[str, float, str], ...] = (
        (r"\bconsolidated\s+account\s+statement\b|\bcdsl\b|\bnsdl\b", 0.50, "demat_cas"),
        (r"\bepfo\b.*\bpassbook\b|\bmember\s+passbook\b", 0.45, "epf_passbook"),
        (r"\baccount\s+statement\b.*\bopening\s+balance\b", 0.35, "bank_statement"),
        (r"\btradebook\b|\bcontract\s+note\b", 0.40, "broker_tradebook"),
    )

    def detect(self, ctx: SalaryDocumentContext) -> DetectionResult:
        if ctx.is_scanned:
            return DetectionResult(
                is_salary_document=False,
                confidence=0.0,
                reasons=["no_extractable_text_scanned_or_empty"],
            )

        text = ctx.full_text_lower
        score = 0.0
        reasons: List[str] = []

        for pattern, weight, tag in self._POSITIVE_SIGNALS:
            if re.search(pattern, text):
                score += weight
                reasons.append(f"+{tag}")

        for pattern, penalty, tag in self._NEGATIVE_SIGNALS:
            if re.search(pattern, text):
                score -= penalty
                reasons.append(f"-{tag}")

        bounded = max(0.0, min(1.0, round(score, 3)))
        return DetectionResult(
            is_salary_document=bounded >= 0.55,
            confidence=bounded,
            reasons=reasons,
        )


# ---------------------------------------------------------------------------
# Base Parser & Registry
# ---------------------------------------------------------------------------


class BaseSalaryParser(ABC):
    """Version-aware base class for employer/format-specific payslip parsers."""

    parser_name: str
    parser_version: str = "1.0.0"
    format_id: str
    employer_name: str
    min_score: float = 0.65

    @abstractmethod
    def detect_score(self, ctx: SalaryDocumentContext) -> float:
        """Return 0.0..1.0 confidence using multiple signals (entity, headings, headers, layout)."""
        raise NotImplementedError

    @abstractmethod
    def parse(self, ctx: SalaryDocumentContext) -> ParsedSalarySlip:
        """Extract structured salary slip without fabricating missing values."""
        raise NotImplementedError

    def parse_all(self, ctx: SalaryDocumentContext) -> List[ParsedSalarySlip]:
        """Override for multi-page payslip PDFs containing one payslip per page."""
        return [self.parse(ctx)]


class SalaryParserRegistry:
    """Registry that selects the best matching salary parser variant or reports unsupported."""

    def __init__(self) -> None:
        self._parsers: List[BaseSalaryParser] = []
        self._detector = SalaryDocumentDetector()

    def register(self, parser: BaseSalaryParser) -> BaseSalaryParser:
        self._parsers.append(parser)
        return parser

    def list_parsers(self) -> List[BaseSalaryParser]:
        return list(self._parsers)

    def select_parser(
        self, ctx: SalaryDocumentContext
    ) -> Tuple[Optional[BaseSalaryParser], float, DetectionResult]:
        det = self._detector.detect(ctx)
        if not det.is_salary_document:
            return None, 0.0, det

        best_parser: Optional[BaseSalaryParser] = None
        best_score = 0.0
        for parser in self._parsers:
            try:
                score = float(parser.detect_score(ctx))
            except Exception:
                score = 0.0
            if score >= parser.min_score and score > best_score:
                best_parser = parser
                best_score = score

        return best_parser, best_score, det

    def parse_document(self, file_path: Path) -> ParsedSalarySlip:
        ctx = SalaryDocumentContext(file_path)
        return self.parse_context(ctx)

    def parse_context(self, ctx: SalaryDocumentContext) -> ParsedSalarySlip:
        return self.parse_context_multi(ctx)[0]

    def parse_context_multi(self, ctx: SalaryDocumentContext) -> List[ParsedSalarySlip]:
        parser, score, det = self.select_parser(ctx)
        if not det.is_salary_document:
            return [ParsedSalarySlip(
                metadata=SalaryMetadata(),
                status="UNSUPPORTED_FORMAT",
                warnings=[
                    "Document does not match payslip detection signals "
                    f"(confidence={det.confidence}, reasons={','.join(det.reasons)})"
                ],
                source_filename=ctx.filename,
            )]

        if parser is None:
            return [ParsedSalarySlip(
                metadata=SalaryMetadata(),
                status="UNSUPPORTED_FORMAT",
                warnings=[
                    "Payslip detected, but no registered employer/format parser matched "
                    "above confidence threshold. Manual review required."
                ],
                source_filename=ctx.filename,
            )]

        slips = parser.parse_all(ctx)
        for slip in slips:
            slip.parser_name = parser.parser_name
            slip.parser_version = parser.parser_version
            slip.format_id = parser.format_id
            slip.source_filename = ctx.filename
        return slips


DEFAULT_SALARY_REGISTRY = SalaryParserRegistry()
