"""Dated Indian Capital-Gains Tax-Rule Table & Helpers.

Models the major statutory regimes including:
- Pre-23 July 2024 vs Post-23 July 2024 (Finance (No. 2) Act, 2024) rate & holding-period splits
- s.50AA specified mutual funds / debt funds bought on or after 1 Apr 2023 (always STCG)
- Listed bonds (12 months) vs Unlisted bonds/debentures sold on/after 23 Jul 2024 (always STCG)
- Gold ETFs & Gold MFs (transitional s.50AA treatment before 1 Apr 2025, 12m/24m LTCG from 1 Apr 2025)
- s.112A grandfathering for equity/equity-MF acquired on or before 31 Jan 2018
- Rule 115 FX date (last day of the month preceding the month of transfer) for foreign shares
- ESPP cost basis step-up to FMV already taxed as salary perquisite

Rates are illustrative statutory base rates (excluding surcharge, cess, and individual slab overrides).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Dict, Optional, Tuple


JULY_2024_BUDGET_DATE = date(2024, 7, 23)
APRIL_2023_S50AA_DATE = date(2023, 4, 1)
APRIL_2025_GOLD_AMEND_DATE = date(2025, 4, 1)
GRANDFATHERING_CUTOFF_DATE = date(2018, 1, 31)

DEFAULT_SLAB_RATE_PCT = Decimal("30.0")


@dataclass(frozen=True)
class CapitalGainsRule:
    rule_id: str
    tax_asset_type: str
    regime_label: str
    effective_from: date
    effective_to: Optional[date]
    ltcg_threshold_days: Optional[int]  # None => ALWAYS STCG (s.50AA / unlisted bond)
    stcg_rate_pct: Decimal
    ltcg_rate_pct: Optional[Decimal]
    s112a_exemption_inr: Decimal
    notes: str


CAPITAL_GAINS_RULES: Tuple[CapitalGainsRule, ...] = (
    # --- Listed Equity & Equity Mutual Funds ---
    CapitalGainsRule(
        rule_id="IN_EQ_PRE_2024_07_23",
        tax_asset_type="IN_LISTED_EQUITY",
        regime_label="PRE_2024_07_23",
        effective_from=date(2018, 4, 1),
        effective_to=date(2024, 7, 22),
        ltcg_threshold_days=365,
        stcg_rate_pct=Decimal("15.0"),
        ltcg_rate_pct=Decimal("10.0"),
        s112a_exemption_inr=Decimal("100000.00"),
        notes="s.111A STCG 15%, s.112A LTCG 10% above ₹1,00,000 exemption (>12 months).",
    ),
    CapitalGainsRule(
        rule_id="IN_EQ_POST_2024_07_23",
        tax_asset_type="IN_LISTED_EQUITY",
        regime_label="POST_2024_07_23",
        effective_from=JULY_2024_BUDGET_DATE,
        effective_to=None,
        ltcg_threshold_days=365,
        stcg_rate_pct=Decimal("20.0"),
        ltcg_rate_pct=Decimal("12.5"),
        s112a_exemption_inr=Decimal("125000.00"),
        notes="Finance (No. 2) Act 2024: s.111A STCG 20%, s.112A LTCG 12.5% above ₹1,25,000 exemption (>12 months).",
    ),
    CapitalGainsRule(
        rule_id="IN_EQ_MF_PRE_2024_07_23",
        tax_asset_type="IN_EQUITY_MF",
        regime_label="PRE_2024_07_23",
        effective_from=date(2018, 4, 1),
        effective_to=date(2024, 7, 22),
        ltcg_threshold_days=365,
        stcg_rate_pct=Decimal("15.0"),
        ltcg_rate_pct=Decimal("10.0"),
        s112a_exemption_inr=Decimal("100000.00"),
        notes="Equity-oriented MF: s.111A STCG 15%, s.112A LTCG 10% above ₹1,00,000 (>12 months).",
    ),
    CapitalGainsRule(
        rule_id="IN_EQ_MF_POST_2024_07_23",
        tax_asset_type="IN_EQUITY_MF",
        regime_label="POST_2024_07_23",
        effective_from=JULY_2024_BUDGET_DATE,
        effective_to=None,
        ltcg_threshold_days=365,
        stcg_rate_pct=Decimal("20.0"),
        ltcg_rate_pct=Decimal("12.5"),
        s112a_exemption_inr=Decimal("125000.00"),
        notes="Finance (No. 2) Act 2024: Equity-oriented MF STCG 20%, LTCG 12.5% above ₹1,25,000 (>12 months).",
    ),
    # --- Hybrid MF (default equity-oriented treatment unless conservative hybrid mapped to IN_DEBT_MF) ---
    CapitalGainsRule(
        rule_id="IN_HYBRID_MF_PRE_2024_07_23",
        tax_asset_type="IN_HYBRID_MF",
        regime_label="PRE_2024_07_23",
        effective_from=date(2018, 4, 1),
        effective_to=date(2024, 7, 22),
        ltcg_threshold_days=730,
        stcg_rate_pct=DEFAULT_SLAB_RATE_PCT,
        ltcg_rate_pct=Decimal("20.0"),
        s112a_exemption_inr=Decimal("0.00"),
        notes="Non-classified hybrid MF (verify >=65% equity status for s.112A).",
    ),
    CapitalGainsRule(
        rule_id="IN_HYBRID_MF_POST_2024_07_23",
        tax_asset_type="IN_HYBRID_MF",
        regime_label="POST_2024_07_23",
        effective_from=JULY_2024_BUDGET_DATE,
        effective_to=None,
        ltcg_threshold_days=730,
        stcg_rate_pct=DEFAULT_SLAB_RATE_PCT,
        ltcg_rate_pct=Decimal("12.5"),
        s112a_exemption_inr=Decimal("0.00"),
        notes="Non-classified hybrid MF (>24 months LTCG 12.5%; confirm AMC equity allocation).",
    ),
    # --- Listed Bonds / Debentures ---
    CapitalGainsRule(
        rule_id="IN_LISTED_BOND_PRE_2024_07_23",
        tax_asset_type="IN_LISTED_BOND",
        regime_label="PRE_2024_07_23",
        effective_from=date(2018, 4, 1),
        effective_to=date(2024, 7, 22),
        ltcg_threshold_days=365,
        stcg_rate_pct=DEFAULT_SLAB_RATE_PCT,
        ltcg_rate_pct=Decimal("10.0"),
        s112a_exemption_inr=Decimal("0.00"),
        notes="Listed bonds/debentures: LTCG > 12 months @ 10% without indexation.",
    ),
    CapitalGainsRule(
        rule_id="IN_LISTED_BOND_POST_2024_07_23",
        tax_asset_type="IN_LISTED_BOND",
        regime_label="POST_2024_07_23",
        effective_from=JULY_2024_BUDGET_DATE,
        effective_to=None,
        ltcg_threshold_days=365,
        stcg_rate_pct=DEFAULT_SLAB_RATE_PCT,
        ltcg_rate_pct=Decimal("12.5"),
        s112a_exemption_inr=Decimal("0.00"),
        notes="Listed bonds/debentures: LTCG > 12 months @ 12.5% without indexation.",
    ),
    # --- Unlisted Bonds / Debentures ---
    CapitalGainsRule(
        rule_id="IN_UNLISTED_BOND_PRE_2024_07_23",
        tax_asset_type="IN_UNLISTED_BOND",
        regime_label="PRE_2024_07_23",
        effective_from=date(2018, 4, 1),
        effective_to=date(2024, 7, 22),
        ltcg_threshold_days=1095,
        stcg_rate_pct=DEFAULT_SLAB_RATE_PCT,
        ltcg_rate_pct=Decimal("20.0"),
        s112a_exemption_inr=Decimal("0.00"),
        notes="Unlisted bonds before 23 Jul 2024: LTCG > 36 months @ 20%.",
    ),
    CapitalGainsRule(
        rule_id="IN_UNLISTED_BOND_POST_2024_07_23",
        tax_asset_type="IN_UNLISTED_BOND",
        regime_label="POST_2024_07_23",
        effective_from=JULY_2024_BUDGET_DATE,
        effective_to=None,
        ltcg_threshold_days=None,
        stcg_rate_pct=DEFAULT_SLAB_RATE_PCT,
        ltcg_rate_pct=None,
        s112a_exemption_inr=Decimal("0.00"),
        notes="s.50AA: Unlisted bonds/debentures transferred on/after 23 Jul 2024 are always STCG at slab rate.",
    ),
    # --- Debt Mutual Funds (legacy pre-Apr 2023 handled explicitly in resolve_capital_gains_rule) ---
    CapitalGainsRule(
        rule_id="IN_DEBT_MF_S50AA",
        tax_asset_type="IN_DEBT_MF",
        regime_label="S50AA_ALWAYS_STCG",
        effective_from=APRIL_2023_S50AA_DATE,
        effective_to=None,
        ltcg_threshold_days=None,
        stcg_rate_pct=DEFAULT_SLAB_RATE_PCT,
        ltcg_rate_pct=None,
        s112a_exemption_inr=Decimal("0.00"),
        notes="s.50AA: Debt mutual funds acquired on or after 1 Apr 2023 are always STCG at slab rate.",
    ),
    # --- Gold ETFs & Gold Mutual Funds ---
    CapitalGainsRule(
        rule_id="IN_GOLD_ETF_POST_2025_04_01",
        tax_asset_type="IN_GOLD_ETF",
        regime_label="POST_2025_04_01",
        effective_from=APRIL_2025_GOLD_AMEND_DATE,
        effective_to=None,
        ltcg_threshold_days=365,
        stcg_rate_pct=DEFAULT_SLAB_RATE_PCT,
        ltcg_rate_pct=Decimal("12.5"),
        s112a_exemption_inr=Decimal("0.00"),
        notes="Gold ETF transferred on/after 1 Apr 2025: LTCG > 12 months @ 12.5%.",
    ),
    CapitalGainsRule(
        rule_id="IN_GOLD_MF_POST_2025_04_01",
        tax_asset_type="IN_GOLD_MF",
        regime_label="POST_2025_04_01",
        effective_from=APRIL_2025_GOLD_AMEND_DATE,
        effective_to=None,
        ltcg_threshold_days=730,
        stcg_rate_pct=DEFAULT_SLAB_RATE_PCT,
        ltcg_rate_pct=Decimal("12.5"),
        s112a_exemption_inr=Decimal("0.00"),
        notes="Gold MF/FoF transferred on/after 1 Apr 2025: LTCG > 24 months @ 12.5%.",
    ),
    # --- Foreign / US Equity ---
    CapitalGainsRule(
        rule_id="US_EQ_PRE_2024_07_23",
        tax_asset_type="US_EQUITY",
        regime_label="PRE_2024_07_23",
        effective_from=date(2018, 4, 1),
        effective_to=date(2024, 7, 22),
        ltcg_threshold_days=730,
        stcg_rate_pct=DEFAULT_SLAB_RATE_PCT,
        ltcg_rate_pct=Decimal("20.0"),
        s112a_exemption_inr=Decimal("0.00"),
        notes="Foreign equity before 23 Jul 2024: LTCG > 24 months @ 20% (with indexation, no s.112A exemption).",
    ),
    CapitalGainsRule(
        rule_id="US_EQ_POST_2024_07_23",
        tax_asset_type="US_EQUITY",
        regime_label="POST_2024_07_23",
        effective_from=JULY_2024_BUDGET_DATE,
        effective_to=None,
        ltcg_threshold_days=730,
        stcg_rate_pct=DEFAULT_SLAB_RATE_PCT,
        ltcg_rate_pct=Decimal("12.5"),
        s112a_exemption_inr=Decimal("0.00"),
        notes="Foreign equity from 23 Jul 2024: LTCG > 24 months @ 12.5% (no indexation, no s.112A exemption).",
    ),
)


def resolve_capital_gains_rule(
    tax_asset_type: str,
    buy_date: date,
    sell_date: date,
) -> CapitalGainsRule:
    """Select the operative dated tax rule for (tax_asset_type, buy_date, sell_date)."""
    # Special statutory case: Debt MF bought BEFORE 1 Apr 2023 is NOT under s.50AA
    if tax_asset_type == "IN_DEBT_MF" and buy_date < APRIL_2023_S50AA_DATE:
        if sell_date >= JULY_2024_BUDGET_DATE:
            return CapitalGainsRule(
                rule_id="IN_DEBT_MF_LEGACY_POST_2024_07_23",
                tax_asset_type="IN_DEBT_MF",
                regime_label="POST_2024_07_23",
                effective_from=JULY_2024_BUDGET_DATE,
                effective_to=None,
                ltcg_threshold_days=730,
                stcg_rate_pct=DEFAULT_SLAB_RATE_PCT,
                ltcg_rate_pct=Decimal("12.5"),
                s112a_exemption_inr=Decimal("0.00"),
                notes="Legacy debt MF (acquired before 1 Apr 2023) sold on/after 23 Jul 2024: LTCG > 24 months @ 12.5%.",
            )
        return CapitalGainsRule(
            rule_id="IN_DEBT_MF_LEGACY_PRE_2024_07_23",
            tax_asset_type="IN_DEBT_MF",
            regime_label="PRE_2024_07_23",
            effective_from=date(2018, 4, 1),
            effective_to=date(2024, 7, 22),
            ltcg_threshold_days=1095,
            stcg_rate_pct=DEFAULT_SLAB_RATE_PCT,
            ltcg_rate_pct=Decimal("20.0"),
            s112a_exemption_inr=Decimal("0.00"),
            notes="Legacy debt MF (acquired before 1 Apr 2023) sold before 23 Jul 2024: LTCG > 36 months @ 20% with indexation.",
        )

    # Gold ETF/MF acquired on/after 1 Apr 2023 and sold BEFORE 1 Apr 2025 fell under s.50AA
    if tax_asset_type in ("IN_GOLD_ETF", "IN_GOLD_MF") and sell_date < APRIL_2025_GOLD_AMEND_DATE:
        if buy_date >= APRIL_2023_S50AA_DATE:
            return CapitalGainsRule(
                rule_id="IN_GOLD_S50AA_TRANSITIONAL",
                tax_asset_type=tax_asset_type,
                regime_label="S50AA_ALWAYS_STCG",
                effective_from=APRIL_2023_S50AA_DATE,
                effective_to=date(2025, 3, 31),
                ltcg_threshold_days=None,
                stcg_rate_pct=DEFAULT_SLAB_RATE_PCT,
                ltcg_rate_pct=None,
                s112a_exemption_inr=Decimal("0.00"),
                notes="Gold MF/ETF acquired on/after 1 Apr 2023 and sold before 1 Apr 2025: taxed as STCG under s.50AA.",
            )
        return CapitalGainsRule(
            rule_id="IN_GOLD_LEGACY_PRE_2025_04_01",
            tax_asset_type=tax_asset_type,
            regime_label="PRE_2025_04_01",
            effective_from=date(2018, 4, 1),
            effective_to=date(2025, 3, 31),
            ltcg_threshold_days=1095 if sell_date < JULY_2024_BUDGET_DATE else 730,
            stcg_rate_pct=DEFAULT_SLAB_RATE_PCT,
            ltcg_rate_pct=Decimal("20.0") if sell_date < JULY_2024_BUDGET_DATE else Decimal("12.5"),
            s112a_exemption_inr=Decimal("0.00"),
            notes="Legacy Gold MF/ETF acquired before 1 Apr 2023 and sold before 1 Apr 2025.",
        )

    for rule in CAPITAL_GAINS_RULES:
        if rule.tax_asset_type != tax_asset_type:
            continue
        if sell_date >= rule.effective_from and (rule.effective_to is None or sell_date <= rule.effective_to):
            return rule

    # Fallback to equity post-Jul-2024 rule
    return resolve_capital_gains_rule("IN_LISTED_EQUITY", buy_date, max(sell_date, JULY_2024_BUDGET_DATE))


def classify_term_and_rate(
    tax_asset_type: str,
    buy_date: date,
    sell_date: date,
    slab_rate_pct: Optional[Decimal] = None,
) -> Dict[str, Any]:
    """Return holding days, term ('STCG'/'LTCG'), applicable rate %, and rule metadata."""
    rule = resolve_capital_gains_rule(tax_asset_type, buy_date, sell_date)
    holding_days = (sell_date - buy_date).days

    if rule.ltcg_threshold_days is None:
        term = "STCG"
    else:
        term = "LTCG" if holding_days > rule.ltcg_threshold_days else "STCG"

    if term == "LTCG" and rule.ltcg_rate_pct is not None:
        rate_pct = rule.ltcg_rate_pct
    else:
        rate_pct = (
            slab_rate_pct
            if (slab_rate_pct is not None and rule.stcg_rate_pct == DEFAULT_SLAB_RATE_PCT)
            else rule.stcg_rate_pct
        )

    return {
        "term": term,
        "holding_days": holding_days,
        "rate_pct": float(rate_pct),
        "rule_id": rule.rule_id,
        "regime": rule.regime_label,
        "ltcg_threshold_days": rule.ltcg_threshold_days,
        "s112a_exemption_inr": float(rule.s112a_exemption_inr),
    }


def apply_s112a_grandfathering(
    actual_cost_per_unit: Decimal,
    fmv_2018_01_31: Optional[Decimal],
    sale_price_per_unit: Decimal,
    buy_date: date,
    tax_asset_type: str,
) -> Tuple[Decimal, bool, bool]:
    """Apply s.112A grandfathering for equity / equity MF acquired on or before 31 Jan 2018.

    Returns (cost_per_unit_for_ltcg, grandfathering_applied, grandfathering_fmv_missing).
    """
    if tax_asset_type not in ("IN_LISTED_EQUITY", "IN_EQUITY_MF"):
        return actual_cost_per_unit, False, False
    if buy_date > GRANDFATHERING_CUTOFF_DATE:
        return actual_cost_per_unit, False, False
    if fmv_2018_01_31 is None:
        return actual_cost_per_unit, False, True

    capped_fmv = min(fmv_2018_01_31, sale_price_per_unit)
    stepped_cost = max(actual_cost_per_unit, capped_fmv)
    return stepped_cost, True, False


def rule115_fx_date(transfer_date: date) -> date:
    """Return the last day of the month preceding the month of transfer (Income-tax Rule 115)."""
    first_of_month = transfer_date.replace(day=1)
    return first_of_month - timedelta(days=1)


def compute_espp_tax_cost_basis(
    purchase_price_usd: Decimal,
    fmv_at_purchase_usd: Optional[Decimal] = None,
    taxed_as_perquisite: bool = True,
) -> Decimal:
    """For ESPP lots where the discount was taxed as salary perquisite, cost basis is FMV at purchase."""
    if taxed_as_perquisite and fmv_at_purchase_usd is not None and fmv_at_purchase_usd > 0:
        return fmv_at_purchase_usd
    return purchase_price_usd
