from __future__ import annotations

import re
from typing import Dict, Tuple


# Tuple: (normalized_name, category, is_non_cash_perq)
CanonicalMapping = Tuple[str, str, bool]


def _normalize_label_key(label: str) -> str:
    s = label.strip().lower()
    s = re.sub(r"[.\-_/()]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


_EARNING_MAPPINGS: Dict[str, CanonicalMapping] = {
    "basic": ("Basic Salary", "basic_salary", False),
    "basic salary": ("Basic Salary", "basic_salary", False),
    "basic arrears": ("Basic Arrears", "arrears", False),
    "h r a": ("House Rent Allowance", "hra", False),
    "hra": ("House Rent Allowance", "hra", False),
    "house rent allowance": ("House Rent Allowance", "hra", False),
    "hra arrears": ("HRA Arrears", "arrears", False),
    "special allowance": ("Special Allowance", "special_allowance", False),
    "sa arrears": ("Special Allowance Arrears", "arrears", False),
    "flexible benefit allowance": ("Flexible Benefit Allowance", "flexible_benefit_allowance", False),
    "flex point income": ("Flexible Benefit Allowance", "flexible_benefit_allowance", False),
    "conveyance": ("Conveyance Allowance", "conveyance_allowance", False),
    "conveyance allowance": ("Conveyance Allowance", "conveyance_allowance", False),
    "transport allowance": ("Transport Allowance", "transport_allowance", False),
    "medical allowance": ("Medical Allowance", "medical_allowance", False),
    "telephone allowance": ("Telephone Allowance", "communication_allowance", False),
    "professional membership": ("Professional Membership", "other_earnings", False),
    "leave travel allowance": ("Leave Travel Allowance", "leave_travel_allowance", False),
    "lta": ("Leave Travel Allowance", "leave_travel_allowance", False),
    "city compensatory allowance": ("City Compensatory Allowance", "city_compensatory_allowance", False),
    "communication allowance": ("Communication Allowance", "communication_allowance", False),
    "unclaimed telephone": ("Unclaimed Telephone Allowance", "communication_allowance", False),
    "food allowance": ("Food Allowance", "food_allowance", False),
    "unclaimed meal coupon": ("Unclaimed Meal Coupon", "food_allowance", False),
    "performance bonus": ("Performance Bonus", "performance_bonus", False),
    "special bonus": ("Special Bonus", "performance_bonus", False),
    "spot bonus": ("Spot Bonus", "performance_bonus", False),
    "corporate bonus h1": ("Corporate Bonus H1", "performance_bonus", False),
    "corporate bonus h2": ("Corporate Bonus H2", "performance_bonus", False),
    "annual bonus": ("Annual Bonus", "annual_bonus", False),
    "annual performance bonus": ("Annual Performance Bonus", "annual_bonus", False),
    "joining bonus": ("Joining Bonus", "joining_bonus", False),
    "joining/sign on bonus": ("Joining Bonus", "joining_bonus", False),
    "joining sign on bonus": ("Joining Bonus", "joining_bonus", False),
    "signing bonus": ("Signing Bonus", "joining_bonus", False),
    "retention bonus": ("Retention Bonus", "retention_bonus", False),
    "referral bonus": ("Referral Bonus", "referral_bonus", False),
    "incentives": ("Incentives", "incentives", False),
    "commission": ("Commission", "commission", False),
    "overtime": ("Overtime", "overtime", False),
    "arrears": ("Arrears", "arrears", False),
    "leave encashment": ("Leave Encashment", "leave_encashment", False),
    "gratuity": ("Gratuity", "gratuity", False),
    "domestic relo allowance": ("Domestic Relocation Allowance", "other_earnings", False),
    "pf benefit allowance": ("PF Benefit Allowance", "other_earnings", False),
    "wellbeing allowance": ("Wellbeing Allowance", "other_earnings", False),
    "covid stipend": ("COVID Stipend", "other_earnings", False),
    "exgratia": ("Ex-Gratia", "other_earnings", False),
    "global relo allowance bs": ("Global Relocation Allowance", "other_earnings", False),
    "meal gross up": ("Meal Perquisite Gross-Up", "employer_perquisites", True),
    "gross up catch up": ("Tax Gross-Up Catch Up", "employer_perquisites", True),
    "gift perq gp": ("Gift Perquisite", "employer_perquisites", True),
    "global relo allowance gp": ("Global Relocation Perquisite", "employer_perquisites", True),
}

_DEDUCTION_MAPPINGS: Dict[str, CanonicalMapping] = {
    "income tax": ("Income Tax / TDS", "income_tax", False),
    "income tax deduction": ("Income Tax / TDS", "income_tax", False),
    "tds": ("Income Tax / TDS", "income_tax", False),
    "provident fund pf": ("Employee EPF", "employee_epf", False),
    "provident fund deduction": ("Employee EPF", "employee_epf", False),
    "employee contribution to pf": ("Employee EPF", "employee_epf", False),
    "pf": ("Employee EPF", "employee_epf", False),
    "provident fund": ("Employee EPF", "employee_epf", False),
    "epf": ("Employee EPF", "employee_epf", False),
    "voluntary provident fund": ("Voluntary Provident Fund", "vpf", False),
    "employee v p f contribution": ("Voluntary Provident Fund", "vpf", False),
    "vpf": ("Voluntary Provident Fund", "vpf", False),
    "voluntary pf": ("Voluntary Provident Fund", "vpf", False),
    "profession tax": ("Professional Tax", "professional_tax", False),
    "professional tax": ("Professional Tax", "professional_tax", False),
    "labour welfare fund": ("Labour Welfare Fund", "other_recoveries", False),
    "labor welfare fund": ("Labour Welfare Fund", "other_recoveries", False),
    "labour welfare deduction": ("Labour Welfare Fund", "other_recoveries", False),
    "loan": ("Loan Recovery", "loan_recovery", False),
    "loan recovery": ("Loan Recovery", "loan_recovery", False),
    "salary advance": ("Salary Advance Recovery", "salary_advance_recovery", False),
    "salary advance recovery": ("Salary Advance Recovery", "salary_advance_recovery", False),
    "salary hold": ("Salary Hold / Release", "other_recoveries", False),
    "mediclaim insurance recovery": ("Insurance Premium Deduction", "insurance_deduction", False),
    "medical insurance": ("Insurance Premium Deduction", "insurance_deduction", False),
    "insurance": ("Insurance Premium Deduction", "insurance_deduction", False),
    "flex point deduction": ("Flexible Benefit Deduction", "other_recoveries", False),
    "donations": ("Donations", "other_recoveries", False),
    "espp": ("ESPP Contribution", "espp_deduction", False),
    "espp deduction": ("ESPP Contribution", "espp_deduction", False),
    "stock purchase plan": ("ESPP Contribution", "espp_deduction", False),
    "stock purchase plan refund": ("ESPP Refund", "espp_deduction", False),
    "other deduction": ("Other Deductions", "other_recoveries", False),
    "other deduction esop rsu": ("RSU/ESOP Tax Adjustment", "other_recoveries", False),
    "employee stock purchase": ("ESPP Contribution", "espp_deduction", False),
}

_EMPLOYER_CONTRIB_MAPPINGS: Dict[str, CanonicalMapping] = {
    "employer contribution to pf": ("Employer EPF Contribution", "employer_epf", False),
    "employer epf": ("Employer EPF Contribution", "employer_epf", False),
    "employer contribution to eps": ("Employer EPS Contribution", "employer_eps", False),
    "employer eps": ("Employer EPS Contribution", "employer_eps", False),
    "employer nps": ("Employer NPS Contribution", "employer_nps", False),
    "gratuity contribution": ("Gratuity Contribution", "employer_gratuity", False),
}


class SalaryComponentMapper:
    """Maps employer-specific payslip labels to canonical categories without dropping unknowns."""

    def __init__(self, custom_overrides: Dict[str, CanonicalMapping] | None = None) -> None:
        self._overrides: Dict[str, CanonicalMapping] = {}
        if custom_overrides:
            for k, v in custom_overrides.items():
                self._overrides[_normalize_label_key(k)] = v

    def map_component(
        self, label: str, component_type: str
    ) -> Tuple[str, str, bool, bool]:
        """Return (normalized_name, category, is_non_cash_perq, is_unknown)."""
        key = _normalize_label_key(label)
        if key in self._overrides:
            norm, cat, non_cash = self._overrides[key]
            return norm, cat, non_cash, False

        ctype = component_type.upper()
        if ctype == "EARNING":
            table = _EARNING_MAPPINGS
            unknown_cat = "unknown_earning"
        elif ctype == "DEDUCTION":
            table = _DEDUCTION_MAPPINGS
            unknown_cat = "unknown_deduction"
        elif ctype == "EMPLOYER_CONTRIBUTION":
            table = _EMPLOYER_CONTRIB_MAPPINGS
            unknown_cat = "unknown_employer_contribution"
        else:
            return label.strip(), "statutory_summary", False, False

        if key in table:
            norm, cat, non_cash = table[key]
            return norm, cat, non_cash, False

        # Preserve unknown label cleanly for user review
        return label.strip(), unknown_cat, False, True
