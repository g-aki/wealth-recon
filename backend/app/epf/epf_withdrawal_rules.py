"""Shared EPF calculation result models, Decimal balance helpers, and withdrawal rule utilities."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from enum import Enum
import logging
import re
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


TWO_PLACES = Decimal("0.01")
_OLD_MEMBER_ID_RE = re.compile(r"Old\s*Member\s*Id[-\s]*:\s*([A-Z0-9/\-]+)", re.I)


def d2(val: Any) -> Decimal:
    """Convert numeric input to quantized 2-decimal Decimal."""
    if val is None:
        return Decimal("0.00")
    if isinstance(val, Decimal):
        return val.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    return Decimal(str(val)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def add_months(d: date, months: int) -> date:
    """Add calendar months to a date safely (clamping day to month end)."""
    month_idx = d.month - 1 + months
    year = d.year + month_idx // 12
    month = month_idx % 12 + 1
    # Days in target month
    if month == 12:
        next_month_first = date(year + 1, 1, 1)
    else:
        next_month_first = date(year, month + 1, 1)
    max_day = (next_month_first.toordinal() - date(year, month, 1).toordinal())
    return date(year, month, min(d.day, max_day))


def fy_for_date(d: date) -> str:
    yr = d.year if d.month >= 4 else d.year - 1
    return f"FY {yr}-{(yr + 1) % 100:02d}"


class EligibilityStatus(str, Enum):
    ELIGIBLE = "ELIGIBLE"
    NOT_ELIGIBLE = "NOT_ELIGIBLE"
    CONDITIONALLY_ELIGIBLE = "CONDITIONALLY_ELIGIBLE"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    REQUIRES_LEGAL_REVIEW = "REQUIRES_LEGAL_REVIEW"


@dataclass
class CalculationResult:
    category: str
    eligibility_status: EligibilityStatus
    eligible_amount: Decimal
    restricted_amount: Decimal
    minimum_retained_amount: Decimal
    earliest_eligibility_date: Optional[date]
    applicable_rule: str
    rule_version: str
    calculation_breakdown: Dict[str, Any] = field(default_factory=dict)
    missing_information: List[str] = field(default_factory=list)
    assumptions: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    source_references: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "category": self.category,
            "eligibility_status": self.eligibility_status.value,
            "eligible_amount": float(self.eligible_amount),
            "restricted_amount": float(self.restricted_amount),
            "minimum_retained_amount": float(self.minimum_retained_amount),
            "earliest_eligibility_date": (
                self.earliest_eligibility_date.isoformat() if self.earliest_eligibility_date else None
            ),
            "applicable_rule": self.applicable_rule,
            "rule_version": self.rule_version,
            "calculation_breakdown": self.calculation_breakdown,
            "missing_information": self.missing_information,
            "assumptions": self.assumptions,
            "warnings": self.warnings,
            "source_references": self.source_references,
        }


@dataclass
class EpfBalanceSnapshot:
    ee_share: Decimal
    er_epf_share: Decimal
    interest_earned: Decimal
    total_epf_balance: Decimal
    previous_withdrawals_amount: Decimal
    previous_withdrawals_count: int
    previous_withdrawals_in_current_fy: int
    monthly_wage_estimate: Optional[Decimal]


def compute_epf_balances(
    entries: List[Dict[str, Any]],
    as_of_date: date,
) -> EpfBalanceSnapshot:
    """Compute net EPF balances (excluding EPS) using Decimal arithmetic without double-counting transfers."""
    ee_net = Decimal("0.00")
    er_net = Decimal("0.00")
    interest_total = Decimal("0.00")
    wdl_amount = Decimal("0.00")
    wdl_count = 0
    wdl_fy_count = 0
    cur_fy = fy_for_date(as_of_date)

    # Identify member IDs that have been transferred out downstream so we don't double-count
    # pre-transfer balances if a source passbook lacks its final TRANSFER_OUT row.
    transferred_from_mids: set[str] = set()
    has_explicit_out: set[str] = set()
    for e in entries:
        dt_raw = e.get("transaction_date")
        if dt_raw:
            try:
                dt = dt_raw if isinstance(dt_raw, date) else date.fromisoformat(str(dt_raw)[:10])
                if dt > as_of_date:
                    continue
            except ValueError as exc:
                logger.warning("Ignoring invalid EPF transaction_date %r: %s", dt_raw, exc)
        tt = str(e.get("tx_type") or "")
        if tt == "TRANSFER_IN":
            m_old = _OLD_MEMBER_ID_RE.search(str(e.get("particulars", "")))
            if m_old:
                transferred_from_mids.add(m_old.group(1).strip())
        elif tt == "TRANSFER_OUT":
            has_explicit_out.add(str(e.get("member_id") or ""))

    unclosed_transferred_mids = transferred_from_mids - has_explicit_out

    recent_ee_contribs: List[Decimal] = []
    for e in entries:
        dt_raw = e.get("transaction_date")
        dt: Optional[date] = None
        if dt_raw:
            try:
                dt = dt_raw if isinstance(dt_raw, date) else date.fromisoformat(str(dt_raw)[:10])
                if dt > as_of_date:
                    continue
            except ValueError as exc:
                logger.warning("Ignoring invalid EPF transaction_date %r: %s", dt_raw, exc)

        mid = str(e.get("member_id") or "")
        if mid in unclosed_transferred_mids:
            # Already accounted for via downstream TRANSFER_IN
            continue

        tt = str(e.get("tx_type") or "")
        ee_d = d2(e.get("ee_deposit"))
        er_d = d2(e.get("er_deposit"))
        ee_w = d2(e.get("ee_withdrawal"))
        er_w = d2(e.get("er_withdrawal"))

        ee_net += ee_d - ee_w
        er_net += er_d - er_w

        if tt == "INTEREST":
            interest_total += ee_d + er_d
        elif tt == "CONTRIBUTION" and ee_d > 0:
            recent_ee_contribs.append(ee_d)
        elif tt == "WITHDRAWAL" and (ee_w + er_w) > 0:
            wdl_amount += ee_w + er_w
            wdl_count += 1
            if dt and fy_for_date(dt) == cur_fy:
                wdl_fy_count += 1

    total_bal = max(Decimal("0.00"), (ee_net + er_net).quantize(TWO_PLACES))

    # Estimate monthly wage from latest EE contribution (assuming standard 12% EE rate) if wages not declared
    wage_est: Optional[Decimal] = None
    if recent_ee_contribs:
        latest_ee = recent_ee_contribs[-1]
        wage_est = (latest_ee / Decimal("0.12")).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)

    return EpfBalanceSnapshot(
        ee_share=max(Decimal("0.00"), ee_net.quantize(TWO_PLACES)),
        er_epf_share=max(Decimal("0.00"), er_net.quantize(TWO_PLACES)),
        interest_earned=interest_total.quantize(TWO_PLACES),
        total_epf_balance=total_bal,
        previous_withdrawals_amount=wdl_amount.quantize(TWO_PLACES),
        previous_withdrawals_count=wdl_count,
        previous_withdrawals_in_current_fy=wdl_fy_count,
        monthly_wage_estimate=wage_est,
    )
