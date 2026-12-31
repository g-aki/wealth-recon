"""EPF Membership & EPS Pensionable Service History Calculator.

Aggregates multi-employer EPF accounts, handles transfer continuity, deduplicates
overlapping service intervals, detects employment gaps, and separates EPF
membership from EPS pensionable service (pre- and post-1 Sep 2014).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
import re
from typing import Any, Dict, List, Optional, Tuple

from app.privacy import mask_identifier


EPS_WAGE_CEILING_REVISION_DATE = date(2014, 9, 1)


def _to_date(val: Any) -> Optional[date]:
    if val is None:
        return None
    if isinstance(val, date) and not isinstance(val, datetime):
        return val
    if isinstance(val, datetime):
        return val.date()
    s = str(val).strip()
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def _merge_intervals(intervals: List[Tuple[date, date]]) -> List[Tuple[date, date]]:
    """Merge overlapping or adjacent [start, end] date intervals to avoid double-counting."""
    if not intervals:
        return []
    ordered = sorted(intervals, key=lambda x: (x[0], x[1]))
    merged: List[Tuple[date, date]] = [ordered[0]]
    for start, end in ordered[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    return merged


def _days_to_months(days: int) -> int:
    """Convert total days to completed whole months (30.4375 days/month approximation)."""
    if days <= 0:
        return 0
    return int(days // 30.4375)


def _months_between(start: date, end: date) -> int:
    if end < start:
        return 0
    months = (end.year - start.year) * 12 + (end.month - start.month)
    if end.day >= start.day:
        months += 1
    return max(0, months)


@dataclass
class EmployerServiceRecord:
    member_id: str
    company_name: str
    date_of_joining: Optional[date]
    date_of_exit: Optional[date]
    duration_days: int
    duration_months: int
    eps_applicable: bool
    eps_months: int
    transfer_status: str  # TRANSFERRED_OUT | ACTIVE | SETTLED | UNTRANSFERRED_CLOSED
    transferred_to_member_id: Optional[str]
    service_counted_months: int
    service_excluded_months: int
    exclusion_reason: Optional[str]
    doj_source: str  # EXTRACTED | INFERRED | DECLARED | UNAVAILABLE
    doe_source: str  # EXTRACTED | INFERRED | DECLARED | UNAVAILABLE


@dataclass
class EmploymentGap:
    from_member_id: str
    from_company: str
    to_member_id: str
    to_company: str
    gap_start: date
    gap_end: date
    gap_days: int


@dataclass
class ServiceTimelineResult:
    as_of_date: date
    total_epf_service_days: int
    total_epf_service_months: int
    total_epf_service_years: Decimal
    total_eps_service_days: int
    total_eps_service_months: int
    total_eps_service_years: Decimal
    eps_pre_2014_months: int
    eps_post_2014_months: int
    continuous_service_for_tax_months: int
    is_currently_employed: Optional[bool]
    last_exit_date: Optional[date]
    unemployment_months: Optional[int]
    timeline: List[EmployerServiceRecord] = field(default_factory=list)
    gaps: List[EmploymentGap] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    missing_information: List[str] = field(default_factory=list)


def calculate_service_history(
    entries: List[Dict[str, Any]],
    as_of_date: date,
    member_declarations: Optional[Dict[str, Any]] = None,
) -> ServiceTimelineResult:
    """Compute EPF membership and EPS pensionable service from passbook entries."""
    decls = member_declarations or {}
    warnings: List[str] = []
    missing_info: List[str] = []

    if not entries:
        return ServiceTimelineResult(
            as_of_date=as_of_date,
            total_epf_service_days=0,
            total_epf_service_months=0,
            total_epf_service_years=Decimal("0.00"),
            total_eps_service_days=0,
            total_eps_service_months=0,
            total_eps_service_years=Decimal("0.00"),
            eps_pre_2014_months=0,
            eps_post_2014_months=0,
            continuous_service_for_tax_months=0,
            is_currently_employed=decls.get("is_currently_employed"),
            last_exit_date=None,
            unemployment_months=None,
            missing_information=["No EPF passbook entries found."],
        )

    # Map Old Member ID -> Receiving Member ID from TRANSFER_IN particulars
    transfer_target: Dict[str, str] = {}
    for e in entries:
        if e.get("tx_type") == "TRANSFER_IN":
            m_old = re.search(r"Old\s*Member\s*Id[-\s]*:\s*([A-Z0-9/\-]+)", str(e.get("particulars", "")), re.I)
            if m_old:
                transfer_target[m_old.group(1).strip()] = str(e.get("member_id", ""))

    # Group entries by member_id
    by_mid: Dict[str, List[Dict[str, Any]]] = {}
    for e in entries:
        dt = _to_date(e.get("transaction_date"))
        if dt and dt > as_of_date:
            continue
        by_mid.setdefault(str(e["member_id"]), []).append(e)

    timeline: List[EmployerServiceRecord] = []
    epf_intervals: List[Tuple[date, date]] = []
    eps_intervals: List[Tuple[date, date]] = []
    transferred_epf_intervals: List[Tuple[date, date]] = []

    for mid, rows in by_mid.items():
        company = str(rows[0].get("company_name") or mid)
        contrib_dates = sorted(
            d
            for r in rows
            if r.get("tx_type") == "CONTRIBUTION"
            for d in [_to_date(r.get("transaction_date"))]
            if d is not None
        )
        all_dates = sorted(
            d for r in rows for d in [_to_date(r.get("transaction_date"))] if d is not None
        )
        out_dates = sorted(
            d
            for r in rows
            if r.get("tx_type") in ("TRANSFER_OUT", "WITHDRAWAL")
            for d in [_to_date(r.get("transaction_date"))]
            if d is not None
        )
        eps_contrib_dates = sorted(
            d
            for r in rows
            if r.get("tx_type") == "CONTRIBUTION" and float(r.get("eps_contribution") or 0) > 0
            for d in [_to_date(r.get("transaction_date"))]
            if d is not None
        )

        # Determine DOJ
        doj = _to_date(decls.get("employer_overrides", {}).get(mid, {}).get("date_of_joining"))
        doj_source = "DECLARED" if doj else "INFERRED"
        if not doj:
            doj = contrib_dates[0] if contrib_dates else (all_dates[0] if all_dates else None)
            if not doj:
                doj_source = "UNAVAILABLE"

        # Determine transfer status
        is_transferred_out = any(r.get("tx_type") == "TRANSFER_OUT" for r in rows) or (mid in transfer_target)
        is_settled = any(r.get("tx_type") == "WITHDRAWAL" for r in rows) and not is_transferred_out

        # Determine DOE
        doe = _to_date(decls.get("employer_overrides", {}).get(mid, {}).get("date_of_exit"))
        doe_source = "DECLARED" if doe else "INFERRED"
        if not doe:
            if is_transferred_out or is_settled:
                # Last contribution month is a better service end date than a much-later transfer date
                doe = contrib_dates[-1] if contrib_dates else (out_dates[-1] if out_dates else None)
            else:
                # Check if this is the latest active account vs an older dormant account
                latest_contrib = contrib_dates[-1] if contrib_dates else None
                if latest_contrib and (as_of_date - latest_contrib).days <= 90:
                    doe = as_of_date
                elif latest_contrib:
                    doe = latest_contrib
                    warnings.append(
                        f"{company} ({mask_identifier(mid) or mid}): No Date of Exit recorded; last contribution was {latest_contrib.isoformat()}."
                    )
                else:
                    doe_source = "UNAVAILABLE"

        if not doj or not doe or doe < doj:
            timeline.append(
                EmployerServiceRecord(
                    member_id=mid,
                    company_name=company,
                    date_of_joining=doj,
                    date_of_exit=doe,
                    duration_days=0,
                    duration_months=0,
                    eps_applicable=bool(eps_contrib_dates),
                    eps_months=0,
                    transfer_status="TRANSFERRED_OUT" if is_transferred_out else ("SETTLED" if is_settled else "ACTIVE"),
                    transferred_to_member_id=transfer_target.get(mid),
                    service_counted_months=0,
                    service_excluded_months=0,
                    exclusion_reason="Insufficient date records to compute duration.",
                    doj_source=doj_source,
                    doe_source=doe_source,
                )
            )
            missing_info.append(f"Missing or invalid joining/exit dates for {company} ({mask_identifier(mid) or mid}).")
            continue

        # Add 1 month (approx 30 days) when DOJ and DOE are both 1st-of-month contribution dates
        eff_end = doe
        dur_days = max(1, (eff_end - doj).days + 30)
        dur_months = _months_between(doj, eff_end)
        eps_applicable = bool(eps_contrib_dates)
        eps_months = len(set((d.year, d.month) for d in eps_contrib_dates)) if eps_applicable else 0

        transfer_status = (
            "TRANSFERRED_OUT"
            if is_transferred_out
            else ("SETTLED" if is_settled else "ACTIVE")
        )

        epf_intervals.append((doj, eff_end))
        if eps_applicable:
            eps_start = eps_contrib_dates[0]
            eps_end = eps_contrib_dates[-1]
            eps_intervals.append((eps_start, eps_end))

        # For 5-year tax continuity, include active account + transferred-out accounts
        if transfer_status in ("ACTIVE", "TRANSFERRED_OUT"):
            transferred_epf_intervals.append((doj, eff_end))

        timeline.append(
            EmployerServiceRecord(
                member_id=mid,
                company_name=company,
                date_of_joining=doj,
                date_of_exit=doe,
                duration_days=dur_days,
                duration_months=dur_months,
                eps_applicable=eps_applicable,
                eps_months=eps_months,
                transfer_status=transfer_status,
                transferred_to_member_id=transfer_target.get(mid),
                service_counted_months=dur_months,
                service_excluded_months=0,
                exclusion_reason=None,
                doj_source=doj_source,
                doe_source=doe_source,
            )
        )

    timeline.sort(key=lambda r: (r.date_of_joining or date.max, r.member_id))

    # Detect gaps > 45 days between consecutive non-overlapping employments
    gaps: List[EmploymentGap] = []
    valid_tl = [r for r in timeline if r.date_of_joining and r.date_of_exit]
    for i in range(len(valid_tl) - 1):
        cur = valid_tl[i]
        nxt = valid_tl[i + 1]
        assert cur.date_of_exit and nxt.date_of_joining
        gap_days = (nxt.date_of_joining - cur.date_of_exit).days
        if gap_days > 45:
            gaps.append(
                EmploymentGap(
                    from_member_id=cur.member_id,
                    from_company=cur.company_name,
                    to_member_id=nxt.member_id,
                    to_company=nxt.company_name,
                    gap_start=cur.date_of_exit,
                    gap_end=nxt.date_of_joining,
                    gap_days=gap_days,
                )
            )

    merged_epf = _merge_intervals(epf_intervals)
    total_epf_days = sum((e - s).days + 30 for s, e in merged_epf)
    total_epf_months = sum(_months_between(s, e) for s, e in merged_epf)

    merged_eps = _merge_intervals(eps_intervals)
    total_eps_days = sum((e - s).days + 30 for s, e in merged_eps)
    total_eps_months = sum(_months_between(s, e) for s, e in merged_eps)

    pre_2014_m = 0
    post_2014_m = 0
    for s, e in merged_eps:
        if e < EPS_WAGE_CEILING_REVISION_DATE:
            pre_2014_m += _months_between(s, e)
        elif s >= EPS_WAGE_CEILING_REVISION_DATE:
            post_2014_m += _months_between(s, e)
        else:
            pre_2014_m += _months_between(s, date(2014, 8, 31))
            post_2014_m += _months_between(EPS_WAGE_CEILING_REVISION_DATE, e)

    merged_tax = _merge_intervals(transferred_epf_intervals)
    tax_months = sum(_months_between(s, e) for s, e in merged_tax)

    # Employment status & unemployment duration
    is_employed = decls.get("is_currently_employed")
    last_exit = _to_date(decls.get("date_of_exit"))
    if last_exit is None and valid_tl:
        last_rec = max(valid_tl, key=lambda r: r.date_of_exit or date.min)
        if is_employed is None:
            # Infer employed if contribution within last 90 days
            if last_rec.date_of_exit and (as_of_date - last_rec.date_of_exit).days <= 90 and last_rec.transfer_status == "ACTIVE":
                is_employed = True
            else:
                last_exit = last_rec.date_of_exit

    unemployment_months: Optional[int] = None
    if is_employed is False and last_exit:
        unemployment_months = max(0, _months_between(last_exit, as_of_date) - 1)
    elif is_employed is True:
        unemployment_months = 0

    if is_employed is None:
        missing_info.append("Current employment status (employed vs unemployed) not confirmed by member.")

    return ServiceTimelineResult(
        as_of_date=as_of_date,
        total_epf_service_days=total_epf_days,
        total_epf_service_months=total_epf_months,
        total_epf_service_years=(Decimal(total_epf_months) / Decimal(12)).quantize(Decimal("0.01")),
        total_eps_service_days=total_eps_days,
        total_eps_service_months=total_eps_months,
        total_eps_service_years=(Decimal(total_eps_months) / Decimal(12)).quantize(Decimal("0.01")),
        eps_pre_2014_months=pre_2014_m,
        eps_post_2014_months=post_2014_m,
        continuous_service_for_tax_months=tax_months,
        is_currently_employed=is_employed,
        last_exit_date=last_exit,
        unemployment_months=unemployment_months,
        timeline=timeline,
        gaps=gaps,
        warnings=warnings,
        missing_information=missing_info,
    )
