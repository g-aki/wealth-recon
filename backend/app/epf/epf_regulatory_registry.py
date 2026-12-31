"""Central EPF / EPS / Income-Tax Regulatory Rules Registry with effective date versioning.

Never treats Proposed or Board-Approved (unnotified) rules as operative.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from typing import Any, Dict, List, Optional


class RuleStatus(str, Enum):
    PROPOSED = "PROPOSED"
    BOARD_APPROVED_NOT_NOTIFIED = "BOARD_APPROVED_NOT_NOTIFIED"
    NOTIFIED = "NOTIFIED"
    EFFECTIVE = "EFFECTIVE"
    SUPERSEDED = "SUPERSEDED"


@dataclass(frozen=True)
class RegulatoryRule:
    rule_id: str
    category: str  # PARTIAL_ESSENTIAL | PARTIAL_HOUSING | PARTIAL_SPECIAL | FINAL_SETTLEMENT | EPS_WITHDRAWAL | EPS_PENSION | TAX
    legal_provision: str
    summary: str
    source_url: str
    notification_number: Optional[str]
    announcement_date: Optional[date]
    notification_date: Optional[date]
    effective_from: Optional[date]
    effective_to: Optional[date]
    status: RuleStatus
    conditions: List[str] = field(default_factory=list)
    parameters: Dict[str, Any] = field(default_factory=dict)

    def is_operative_on(self, as_of: date) -> bool:
        """True only if legally notified/effective on `as_of`."""
        if self.status not in (RuleStatus.EFFECTIVE, RuleStatus.SUPERSEDED):
            return False
        if self.effective_from and as_of < self.effective_from:
            return False
        if self.effective_to and as_of > self.effective_to:
            return False
        return True


REGULATORY_RULES: List[RegulatoryRule] = [
    # --- Historical EPF Scheme 1952 Partial Withdrawal Rules (pre-Oct 2025) ---
    RegulatoryRule(
        rule_id="EPF_1952_PARA_68J_ILLNESS",
        category="PARTIAL_ESSENTIAL",
        legal_provision="EPF Scheme, 1952 — Para 68J (Illness)",
        summary="Advance for medical treatment / hospitalisation of member or family.",
        source_url="https://www.epfindia.gov.in/site_docs/PDFs/Downloads_PDFs/EPFScheme.pdf",
        notification_number="G.S.R. 68J",
        announcement_date=None,
        notification_date=None,
        effective_from=date(1952, 11, 1),
        effective_to=date(2025, 10, 12),
        status=RuleStatus.SUPERSEDED,
        conditions=[
            "No minimum service period required.",
            "Hospitalisation for >= 1 month or specified major surgical/critical illness.",
        ],
        parameters={
            "purpose": "medical",
            "min_service_months": 0,
            "max_count": None,
            "max_wages_months": 6,
            "balance_basis": "ee_plus_interest",
            "min_retention_pct": 0.0,
        },
    ),
    RegulatoryRule(
        rule_id="EPF_1952_PARA_68K_MARRIAGE_EDU",
        category="PARTIAL_ESSENTIAL",
        legal_provision="EPF Scheme, 1952 — Para 68K (Marriage / Post-Matric Education)",
        summary="Advance up to 50% of employee share with interest for marriage or post-matriculation education.",
        source_url="https://www.epfindia.gov.in/site_docs/PDFs/Downloads_PDFs/EPFScheme.pdf",
        notification_number="G.S.R. 68K",
        announcement_date=None,
        notification_date=None,
        effective_from=date(1952, 11, 1),
        effective_to=date(2025, 10, 12),
        status=RuleStatus.SUPERSEDED,
        conditions=[
            "Minimum 7 years (84 months) of EPF membership.",
            "Maximum 3 withdrawals total across marriage and education.",
        ],
        parameters={
            "purpose": "marriage_or_education",
            "min_service_months": 84,
            "max_count": 3,
            "max_share_pct": 50.0,
            "balance_basis": "ee_plus_interest",
            "min_retention_pct": 0.0,
        },
    ),
    RegulatoryRule(
        rule_id="EPF_1952_PARA_68B_HOUSING",
        category="PARTIAL_HOUSING",
        legal_provision="EPF Scheme, 1952 — Para 68B / 68BB (Housing Purchase / Construction / Loan)",
        summary="Advance for purchase/construction of house/flat/site or housing loan repayment.",
        source_url="https://www.epfindia.gov.in/site_docs/PDFs/Downloads_PDFs/EPFScheme.pdf",
        notification_number="G.S.R. 68B",
        announcement_date=None,
        notification_date=None,
        effective_from=date(1952, 11, 1),
        effective_to=date(2025, 10, 12),
        status=RuleStatus.SUPERSEDED,
        conditions=[
            "Minimum 5 years (60 months) of EPF membership (10 years for Para 68BB loan repayment).",
            "Once in a lifetime for purchase/construction.",
        ],
        parameters={
            "min_service_months": 60,
            "max_count": 1,
            "max_wages_months_flat": 36,
            "max_wages_months_site": 24,
            "max_share_pct": 90.0,
            "min_retention_pct": 0.0,
        },
    ),
    RegulatoryRule(
        rule_id="EPF_1952_PARA_68HH_UNEMPLOYMENT",
        category="PARTIAL_SPECIAL",
        legal_provision="EPF Scheme, 1952 — Para 68HH (Non-refundable advance on >1 month unemployment)",
        summary="Up to 75% of total EPF balance after 1 month of continuous unemployment.",
        source_url="https://www.epfindia.gov.in/site_docs/PDFs/Downloads_PDFs/EPFScheme.pdf",
        notification_number="G.S.R. 68HH",
        announcement_date=date(2018, 12, 6),
        notification_date=date(2018, 12, 6),
        effective_from=date(2018, 12, 6),
        effective_to=date(2025, 10, 12),
        status=RuleStatus.SUPERSEDED,
        conditions=[
            "Member unemployed for > 1 month continuously.",
            "Maximum 75% of total EPF balance (EE + ER + interest).",
        ],
        parameters={
            "min_unemployment_months": 1,
            "max_share_pct": 75.0,
            "balance_basis": "total_epf",
        },
    ),
    RegulatoryRule(
        rule_id="EPF_1952_PARA_69_FINAL_SETTLEMENT",
        category="FINAL_SETTLEMENT",
        legal_provision="EPF Scheme, 1952 — Para 69 (Full EPF Settlement — 2-month waiting period)",
        summary="Full EPF settlement upon retirement at 55+ or after 2 months of continuous unemployment.",
        source_url="https://www.epfindia.gov.in/site_docs/PDFs/Downloads_PDFs/EPFScheme.pdf",
        notification_number="Para 69",
        announcement_date=None,
        notification_date=None,
        effective_from=date(1952, 11, 1),
        effective_to=date(2025, 10, 12),
        status=RuleStatus.SUPERSEDED,
        conditions=[
            "Retirement on attaining age 55 or permanent migration/incapacity, OR",
            "Continuous unemployment for >= 2 months without joining another EPFO establishment.",
        ],
        parameters={
            "retirement_age": 55,
            "unemployment_waiting_months": 2,
        },
    ),
    RegulatoryRule(
        rule_id="EPS_1995_WITHDRAWAL_PRE_2024",
        category="EPS_WITHDRAWAL",
        legal_provision="EPS 1995 — Para 14 (Form 10C Withdrawal Benefit, Pre-June 2024)",
        summary="Legacy lump-sum EPS withdrawal benefit for 6 months to < 10 years service using completed years.",
        source_url="https://www.epfindia.gov.in/site_docs/PDFs/Downloads_PDFs/EPS95.pdf",
        notification_number="G.S.R. 748(E)",
        announcement_date=date(1995, 11, 16),
        notification_date=date(1995, 11, 16),
        effective_from=date(1995, 11, 16),
        effective_to=date(2024, 6, 13),
        status=RuleStatus.SUPERSEDED,
        conditions=[
            "Eligible pensionable service >= 6 months and < 10 years (120 months).",
            "Continuous unemployment for >= 2 months (or attaining age 58).",
            "Table D benefit rounded by completed years (6+ months rounded up).",
        ],
        parameters={
            "min_service_months": 6,
            "max_service_months_exclusive": 120,
            "unemployment_waiting_months": 2,
            "table_d_basis": "LEGACY_ROUNDED_YEARS",
        },
    ),
    RegulatoryRule(
        rule_id="EPS_2024_WITHDRAWAL_GSR_326E",
        category="EPS_WITHDRAWAL",
        legal_provision="EPS 1995 Amendment, June 2024 — G.S.R. 326(E) (Month-wise Table D)",
        summary="Lump-sum EPS withdrawal benefit extended to < 6 months service using completed months.",
        source_url="https://pib.gov.in/PressReleasePage.aspx?PRID=2029381",
        notification_number="G.S.R. 326(E)",
        announcement_date=date(2024, 6, 14),
        notification_date=date(2024, 6, 14),
        effective_from=date(2024, 6, 14),
        effective_to=date(2025, 10, 12),
        status=RuleStatus.SUPERSEDED,
        conditions=[
            "Eligible pensionable service >= 1 completed month and < 10 years (120 months).",
            "Continuous unemployment for >= 2 months (or attaining age 58).",
            "Table D multiplier based on exact completed months (e.g. 1m=0.08, 29m=2.40, 108m+=9.33).",
        ],
        parameters={
            "min_service_months": 1,
            "max_service_months_exclusive": 120,
            "unemployment_waiting_months": 2,
            "table_d_basis": "COMPLETED_MONTHS_GSR_326E_2024",
        },
    ),

    # --- October 2025 Simplified EPFO Rules ---
    RegulatoryRule(
        rule_id="EPF_2025_PARTIAL_SIMPLIFIED",
        category="PARTIAL_ESSENTIAL",
        legal_provision="EPF Scheme Amendment, Oct 2025 — Simplified Partial Withdrawal (Essential, Housing, Special)",
        summary="Standardised 12-month minimum service; 25% minimum balance retention; consolidated categories.",
        source_url="https://pib.gov.in/",
        notification_number="G.S.R. 525(E) (EPF Scheme 2026; CBT decision 13 Oct 2025)",
        announcement_date=date(2025, 10, 13),
        notification_date=date(2026, 6, 29),
        effective_from=date(2025, 10, 13),
        effective_to=None,
        status=RuleStatus.EFFECTIVE,
        conditions=[
            "Minimum 12 months of EPF membership.",
            "Minimum 25% of total EPF balance must remain retained in the account.",
            "Essential Needs: Education (up to 10 times), Marriage (up to 5 times), Illness (up to 3 times/yr or per rules).",
            "Housing Needs: Up to 5 times under reported EPF Scheme 2026 provisions.",
            "Special Circumstances: Up to 2 times in a financial year without requiring a specific reason.",
        ],
        parameters={
            "min_service_months": 12,
            "min_retention_pct": 25.0,
            "max_withdrawable_pct": 75.0,
            "education_max_count": 10,
            "marriage_max_count": 5,
            "housing_max_count": 5,
            "special_max_per_fy": 2,
            "balance_basis": "total_epf",
            "gazette_notification_date": "2026-06-29",
            "cbt_board_decision_date": "2025-10-13",
        },
    ),
    RegulatoryRule(
        rule_id="EPF_2025_FINAL_SETTLEMENT_12M",
        category="FINAL_SETTLEMENT",
        legal_provision="EPF Scheme Amendment, Oct 2025 — Premature Final Settlement Waiting Period (12 Months)",
        summary="Premature full EPF settlement requires 12 months of continuous unemployment (up from 2 months).",
        source_url="https://pib.gov.in/",
        notification_number="EPFO-OCT-2025-AMEND",
        announcement_date=date(2025, 10, 13),
        notification_date=date(2025, 10, 13),
        effective_from=date(2025, 10, 13),
        effective_to=None,
        status=RuleStatus.EFFECTIVE,
        conditions=[
            "Retirement at age 55+ or permanent incapacity/migration, OR",
            "Continuous unemployment for >= 12 months without joining an EPFO-covered establishment.",
        ],
        parameters={
            "retirement_age": 55,
            "unemployment_waiting_months": 12,
        },
    ),
    RegulatoryRule(
        rule_id="EPS_2025_WITHDRAWAL_36M",
        category="EPS_WITHDRAWAL",
        legal_provision="EPS 1995 Amendment, Oct 2025 — EPS Withdrawal Benefit (Form 10C, 36 Months)",
        summary="Lump-sum EPS withdrawal benefit requires < 10 years service and 36 months of unemployment.",
        source_url="https://pib.gov.in/",
        notification_number="EPFO-OCT-2025-AMEND",
        announcement_date=date(2025, 10, 13),
        notification_date=date(2025, 10, 13),
        effective_from=date(2025, 10, 13),
        effective_to=None,
        status=RuleStatus.EFFECTIVE,
        conditions=[
            "Eligible pensionable service >= 1 completed month and < 10 years (120 months) per G.S.R. 326(E), dated 14 June 2024.",
            "Continuous unemployment for >= 36 months (or attaining age 58 with < 10 years service).",
            "Members with >= 10 years pensionable service are not eligible for lump-sum withdrawal (Scheme Certificate / Pension applies).",
        ],
        parameters={
            "min_service_months": 1,
            "max_service_months_exclusive": 120,
            "unemployment_waiting_months": 36,
            "table_d_basis": "COMPLETED_MONTHS_GSR_326E_2024",
        },
    ),
    RegulatoryRule(
        rule_id="EPS_1995_PENSION_FORMULA",
        category="EPS_PENSION",
        legal_provision="Employees' Pension Scheme, 1995 — Para 12 (Monthly Pension Form 10D)",
        summary="Monthly pension = (Pensionable Salary * Pensionable Service) / 70; normal age 58, early from 50.",
        source_url="https://www.epfindia.gov.in/site_docs/PDFs/Downloads_PDFs/EPS95.pdf",
        notification_number="G.S.R. 748(E)",
        announcement_date=date(1995, 11, 16),
        notification_date=date(1995, 11, 16),
        effective_from=date(1995, 11, 16),
        effective_to=None,
        status=RuleStatus.EFFECTIVE,
        conditions=[
            "Minimum 10 years (120 months) of eligible pensionable service.",
            "Normal pension at age 58; early reduced pension (4% reduction per year below 58) between ages 50 and 57.",
            "2 years bonus weightage if pensionable service >= 20 years.",
            "Minimum monthly pension floor: ₹1,000/month.",
        ],
        parameters={
            "min_service_months": 120,
            "normal_pension_age": 58,
            "early_pension_age": 50,
            "early_reduction_pct_per_year": 4.0,
            "bonus_years_threshold": 20,
            "bonus_years": 2,
            "min_monthly_pension": 1000.0,
            "wage_ceiling_pre_2014": 6500.0,
            "wage_ceiling_post_2014": 15000.0,
        },
    ),
    RegulatoryRule(
        rule_id="IT_ACT_SEC_192A_EPF_TDS",
        category="TAX",
        legal_provision="Income-tax Act, 1961 — Section 192A & Rule 8 of Part A of Fourth Schedule",
        summary="EPF withdrawal before 5 years continuous service is taxable; TDS @ 10% (with PAN) if >= ₹50,000.",
        source_url="https://incometaxindia.gov.in/",
        notification_number="Section 192A",
        announcement_date=None,
        notification_date=None,
        effective_from=date(2015, 6, 1),
        effective_to=None,
        status=RuleStatus.EFFECTIVE,
        conditions=[
            "Exempt if aggregate continuous service (including transferred prior EPF accounts) >= 5 years (60 months), OR termination due to ill health/employer closure/beyond control.",
            "If < 5 years continuous service: TDS @ 10% with PAN (maximum marginal rate if PAN unavailable, per Finance Act 2023 amendment reducing non-PAN rate to 20% from 30%).",
            "TDS threshold: ₹50,000.",
            "Form 15G/15H can avoid TDS if total income is below taxable limit, though taxability itself depends on total income.",
        ],
        parameters={
            "continuous_service_exempt_months": 60,
            "tds_threshold": 50000.0,
            "tds_rate_with_pan": 10.0,
            "tds_rate_without_pan": 20.0,
        },
    ),

    # --- November 2026 CBT Board-Approved Proposals (NOT YET GAZETTE NOTIFIED) ---
    RegulatoryRule(
        rule_id="EPF_2026_CBT_PROPOSAL_10PCT_2M",
        category="FINAL_SETTLEMENT",
        legal_provision="EPFO CBT Meeting Proposal, Nov 2026 (Pending Gazette Notification)",
        summary="CBT approved reducing minimum retained balance from 25% to 10% and final settlement waiting period from 12 months to 2 months.",
        source_url="https://pib.gov.in/",
        notification_number=None,
        announcement_date=date(2026, 11, 1),
        notification_date=None,
        effective_from=None,
        effective_to=None,
        status=RuleStatus.BOARD_APPROVED_NOT_NOTIFIED,
        conditions=[
            "Approved by CBT in Nov 2026; awaiting official Gazette notification before becoming legally operative.",
        ],
        parameters={
            "proposed_min_retention_pct": 10.0,
            "proposed_unemployment_waiting_months": 2,
        },
    ),
]


def get_operative_rules(as_of: date, category: Optional[str] = None) -> List[RegulatoryRule]:
    """Return all legally operative rules on `as_of` (optionally filtered by category)."""
    return [
        r
        for r in REGULATORY_RULES
        if r.is_operative_on(as_of) and (category is None or r.category == category)
    ]


def get_operative_rule(as_of: date, category: str) -> Optional[RegulatoryRule]:
    """Return the primary operative rule for `category` on `as_of`."""
    matches = get_operative_rules(as_of, category=category)
    if not matches:
        return None
    # Prefer EFFECTIVE over SUPERSEDED if both somehow overlap on boundary date
    matches.sort(key=lambda r: (0 if r.status == RuleStatus.EFFECTIVE else 1, -(r.effective_from.toordinal() if r.effective_from else 0)))
    return matches[0]


def get_pending_amendments() -> List[RegulatoryRule]:
    """Return Board-approved or proposed rules not yet legally notified."""
    return [
        r
        for r in REGULATORY_RULES
        if r.status in (RuleStatus.BOARD_APPROVED_NOT_NOTIFIED, RuleStatus.PROPOSED)
    ]
