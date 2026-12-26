"""Master EPF Withdrawal Eligibility Engine Orchestrator."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from app.epf.epf_final_settlement import calculate_final_settlement
from app.epf.epf_partial_withdrawal import calculate_partial_withdrawal
from app.epf.epf_regulatory_registry import get_pending_amendments
from app.epf.epf_service_calculator import calculate_service_history
from app.epf.epf_tax_calculator import calculate_epf_tax
from app.epf.epf_withdrawal_rules import compute_epf_balances
from app.epf.eps_pension import calculate_eps_pension
from app.privacy import mask_identifier
from app.epf.eps_withdrawal import calculate_eps_withdrawal


def evaluate_epf_eligibility(
    entries: List[Dict[str, Any]],
    as_of_date: Optional[date] = None,
    member_declarations: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    calc_date = as_of_date or date.today()
    decls = member_declarations or {}

    service = calculate_service_history(entries, calc_date, decls)
    bal = compute_epf_balances(entries, calc_date)

    partial = calculate_partial_withdrawal(service, bal, calc_date, decls)
    final_settle = calculate_final_settlement(service, bal, calc_date, decls)
    eps_wdl = calculate_eps_withdrawal(service, bal, calc_date, decls)
    eps_pen = calculate_eps_pension(service, bal, calc_date, decls)

    # Evaluate tax on the highest currently eligible lump-sum EPF route
    taxable_base = (
        final_settle.eligible_amount
        if final_settle.eligible_amount > 0
        else partial.eligible_amount
    )
    tax = calculate_epf_tax(service, taxable_base, calc_date, decls)

    all_missing = list(
        dict.fromkeys(
            service.missing_information
            + partial.missing_information
            + final_settle.missing_information
            + eps_wdl.missing_information
            + eps_pen.missing_information
            + tax.missing_information
        )
    )

    pending = [
        {
            "rule_id": p.rule_id,
            "legal_provision": p.legal_provision,
            "summary": p.summary,
            "status": p.status.value,
            "announcement_date": p.announcement_date.isoformat() if p.announcement_date else None,
        }
        for p in get_pending_amendments()
    ]

    return {
        "calculation_date": calc_date.isoformat(),
        "disclaimer": (
            "Estimated eligibility and withdrawal amounts based on uploaded passbooks and member declarations, "
            "subject to final EPFO verification."
        ),
        "balances": {
            "ee_share": float(bal.ee_share),
            "er_epf_share": float(bal.er_epf_share),
            "interest_earned": float(bal.interest_earned),
            "total_epf_balance": float(bal.total_epf_balance),
            "previous_withdrawals_amount": float(bal.previous_withdrawals_amount),
            "monthly_wage_estimate": float(bal.monthly_wage_estimate) if bal.monthly_wage_estimate else None,
        },
        "service_summary": {
            "total_epf_service_months": service.total_epf_service_months,
            "total_epf_service_years": float(service.total_epf_service_years),
            "total_eps_service_months": service.total_eps_service_months,
            "total_eps_service_years": float(service.total_eps_service_years),
            "eps_pre_2014_months": service.eps_pre_2014_months,
            "eps_post_2014_months": service.eps_post_2014_months,
            "continuous_service_for_tax_months": service.continuous_service_for_tax_months,
            "is_currently_employed": service.is_currently_employed,
            "last_exit_date": service.last_exit_date.isoformat() if service.last_exit_date else None,
            "unemployment_months": service.unemployment_months,
            "timeline": [
                {
                    "member_id": mask_identifier(r.member_id) or "",
                    "company_name": r.company_name,
                    "date_of_joining": r.date_of_joining.isoformat() if r.date_of_joining else None,
                    "date_of_exit": r.date_of_exit.isoformat() if r.date_of_exit else None,
                    "duration_months": r.duration_months,
                    "eps_applicable": r.eps_applicable,
                    "eps_months": r.eps_months,
                    "transfer_status": r.transfer_status,
                    "transferred_to_member_id": mask_identifier(r.transferred_to_member_id),
                    "doj_source": r.doj_source,
                    "doe_source": r.doe_source,
                }
                for r in service.timeline
            ],
            "gaps": [
                {
                    "from_company": g.from_company,
                    "to_company": g.to_company,
                    "gap_start": g.gap_start.isoformat(),
                    "gap_end": g.gap_end.isoformat(),
                    "gap_days": g.gap_days,
                }
                for g in service.gaps
            ],
        },
        "cards": {
            "partial_withdrawal": partial.to_dict(),
            "final_settlement": final_settle.to_dict(),
            "eps_withdrawal": eps_wdl.to_dict(),
            "eps_pension": eps_pen.to_dict(),
            "tax_implications": tax.to_dict(),
        },
        "missing_information": all_missing,
        "pending_amendments": pending,
    }
