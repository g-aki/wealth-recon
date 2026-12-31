"""Phase 3: Pluggable Balance Sheet Asset/Liability Registry & Net Worth Summary."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from app.foundation import get_consolidated_summary
from app.privacy import is_masked_identifier


# Pluggable Registry: add new asset, liability, or protection types declaratively.
ITEM_REGISTRY: Dict[str, Dict[str, str]] = {
    # Fixed Income
    "BANK_FD": {"category": "FIXED_INCOME", "kind": "ASSET", "label": "Bank Fixed Deposit"},
    "CORPORATE_FD": {"category": "FIXED_INCOME", "kind": "ASSET", "label": "Corporate Fixed Deposit"},
    "GOVT_BOND": {"category": "FIXED_INCOME", "kind": "ASSET", "label": "Government Bond"},
    "CORPORATE_BOND": {"category": "FIXED_INCOME", "kind": "ASSET", "label": "Corporate Bond"},
    # Retirement (EPF remains in dedicated epf_passbook_entries / app/epf/)
    "PPF": {"category": "RETIREMENT", "kind": "ASSET", "label": "Public Provident Fund (PPF)"},
    "SSY": {"category": "RETIREMENT", "kind": "ASSET", "label": "Sukanya Samriddhi Yojana (SSY)"},
    "NPS": {"category": "RETIREMENT", "kind": "ASSET", "label": "National Pension System (NPS)"},
    # Liabilities & Loans
    "HOME_LOAN": {"category": "LIABILITY", "kind": "LIABILITY", "label": "Home Loan"},
    "PERSONAL_LOAN": {"category": "LIABILITY", "kind": "LIABILITY", "label": "Personal Loan"},
    "VEHICLE_LOAN": {"category": "LIABILITY", "kind": "LIABILITY", "label": "Vehicle Loan"},
    "EDUCATION_LOAN": {"category": "LIABILITY", "kind": "LIABILITY", "label": "Education Loan"},
    "LAS": {"category": "LIABILITY", "kind": "LIABILITY", "label": "Loan Against Securities"},
    "CREDIT_CARD": {"category": "LIABILITY", "kind": "LIABILITY", "label": "Credit Card Outstanding"},
    "OTHER_LIABILITY": {"category": "LIABILITY", "kind": "LIABILITY", "label": "Other Liability"},
    # Insurance (Protection coverage is NOT treated as wealth; only surrender/investment value is)
    "TERM_INSURANCE": {"category": "INSURANCE", "kind": "PROTECTION", "label": "Term Life Insurance"},
    "HEALTH_INSURANCE": {"category": "INSURANCE", "kind": "PROTECTION", "label": "Health Insurance"},
    "ENDOWMENT": {"category": "INSURANCE", "kind": "ASSET_OR_PROTECTION", "label": "Endowment Policy"},
    "ULIP": {"category": "INSURANCE", "kind": "ASSET_OR_PROTECTION", "label": "ULIP"},
    "VEHICLE_INSURANCE": {"category": "INSURANCE", "kind": "PROTECTION", "label": "Vehicle Insurance"},
    "PROPERTY_INSURANCE": {"category": "INSURANCE", "kind": "PROTECTION", "label": "Property Insurance"},
    # Real Estate & Gold
    "REAL_ESTATE": {"category": "REAL_ESTATE", "kind": "ASSET", "label": "Real Estate Property"},
    "PHYSICAL_GOLD": {"category": "GOLD", "kind": "ASSET", "label": "Physical Gold"},
    "GOLD_ETF": {"category": "GOLD", "kind": "ASSET", "label": "Gold ETF"},
    "SGB": {"category": "GOLD", "kind": "ASSET", "label": "Sovereign Gold Bond (SGB)"},
}


def get_registry_metadata() -> List[Dict[str, str]]:
    return [{"sub_type": k, **v} for k, v in ITEM_REGISTRY.items()]


def list_balance_sheet_items(
    conn,
    user_id: int,
    category: Optional[str] = None,
) -> List[Dict[str, Any]]:
    query = "SELECT * FROM balance_sheet_items WHERE user_id = ?"
    params: List[Any] = [user_id]
    if category and category != "All":
        query += " AND category = ?"
        params.append(category.upper())
    query += " ORDER BY category ASC, sub_type ASC, id DESC"
    return [dict(r) for r in conn.execute(query, params).fetchall()]


def create_balance_sheet_item(conn, user_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
    sub_type = str(payload.get("sub_type", "")).upper()
    if sub_type not in ITEM_REGISTRY:
        raise ValueError(f"Unsupported balance sheet sub_type: {sub_type}")
    reg = ITEM_REGISTRY[sub_type]
    category = reg["category"]

    cur = conn.execute(
        """
        INSERT INTO balance_sheet_items (
            user_id, category, sub_type, name, institution, account_or_policy_no,
            currency, principal_or_cost, current_value, outstanding_balance,
            interest_rate, start_date, maturity_date, emi_amount, coverage_amount,
            nominee_name, ownership_pct, metadata_json, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?::jsonb, ?)
        """,
        (
            user_id,
            category,
            sub_type,
            payload["name"],
            payload.get("institution"),
            payload.get("account_or_policy_no"),
            payload.get("currency", "INR"),
            payload.get("principal_or_cost", 0),
            payload.get("current_value", 0),
            payload.get("outstanding_balance", 0),
            payload.get("interest_rate"),
            payload.get("start_date") or None,
            payload.get("maturity_date") or None,
            payload.get("emi_amount"),
            payload.get("coverage_amount"),
            payload.get("nominee_name"),
            payload.get("ownership_pct", 100.0),
            json.dumps(payload.get("metadata_json") or {}, default=str),
            payload.get("notes"),
        ),
    )
    row = conn.execute("SELECT * FROM balance_sheet_items WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row) if row else {}


def update_balance_sheet_item(
    conn,
    user_id: int,
    item_id: int,
    payload: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    existing = conn.execute(
        "SELECT * FROM balance_sheet_items WHERE id = ? AND user_id = ?",
        (item_id, user_id),
    ).fetchone()
    if not existing:
        return None
    allowed_fields = {
        "name",
        "institution",
        "account_or_policy_no",
        "current_value",
        "principal_or_cost",
        "outstanding_balance",
        "interest_rate",
        "start_date",
        "maturity_date",
        "emi_amount",
        "coverage_amount",
        "nominee_name",
        "ownership_pct",
        "notes",
    }
    sets: List[str] = []
    params: List[Any] = []
    for k, v in payload.items():
        if k in allowed_fields:
            # Never overwrite a raw stored account/policy number with a masked value echoed by the UI
            if k == "account_or_policy_no" and isinstance(v, str) and is_masked_identifier(v):
                continue
            sets.append(f"{k} = ?")
            params.append(v)
    if sets:
        sets.append("updated_at = NOW()")
        params.extend([item_id, user_id])
        conn.execute(
            f"UPDATE balance_sheet_items SET {', '.join(sets)} WHERE id = ? AND user_id = ?",
            params,
        )
    row = conn.execute("SELECT * FROM balance_sheet_items WHERE id = ?", (item_id,)).fetchone()
    return dict(row) if row else None


def delete_balance_sheet_item(conn, user_id: int, item_id: int) -> bool:
    existing = conn.execute(
        "SELECT id FROM balance_sheet_items WHERE id = ? AND user_id = ?",
        (item_id, user_id),
    ).fetchone()
    if not existing:
        return False
    conn.execute("DELETE FROM balance_sheet_items WHERE id = ? AND user_id = ?", (item_id, user_id))
    return True


def compute_balance_sheet_totals(
    items: List[Dict[str, Any]],
    market_gross_assets_inr: float = 0.0,
) -> Dict[str, Any]:
    """Pure Net Worth formula: Gross Assets - Outstanding Liabilities = Net Worth.

    Insurance protection coverage is tracked separately and never added to asset wealth;
    only explicit surrender/investment `current_value` on ENDOWMENT/ULIP items is included.
    """
    bs_assets = 0.0
    liabilities = 0.0
    insurance_coverage = 0.0
    by_category: Dict[str, float] = {}

    for it in items:
        sub_type = str(it.get("sub_type", "")).upper()
        reg = ITEM_REGISTRY.get(sub_type, {})
        kind = reg.get("kind", "ASSET")
        cat = str(it.get("category", reg.get("category", "OTHER")))
        ownership = float(it.get("ownership_pct") if it.get("ownership_pct") is not None else 100.0) / 100.0

        if kind == "LIABILITY":
            bal = float(it.get("outstanding_balance") or 0) * ownership
            liabilities += bal
            by_category[cat] = round(by_category.get(cat, 0.0) + bal, 2)
        elif kind == "PROTECTION":
            insurance_coverage += float(it.get("coverage_amount") or 0)
        elif kind == "ASSET_OR_PROTECTION":
            insurance_coverage += float(it.get("coverage_amount") or 0)
            surrender_val = float(it.get("current_value") or 0) * ownership
            bs_assets += surrender_val
            by_category[cat] = round(by_category.get(cat, 0.0) + surrender_val, 2)
        else:
            val = float(it.get("current_value") or it.get("principal_or_cost") or 0) * ownership
            bs_assets += val
            by_category[cat] = round(by_category.get(cat, 0.0) + val, 2)

    gross_assets = round(market_gross_assets_inr + bs_assets, 2)
    total_liabilities = round(liabilities, 2)
    net_worth = round(gross_assets - total_liabilities, 2)
    return {
        "market_and_epf_assets_inr": round(market_gross_assets_inr, 2),
        "balance_sheet_assets_inr": round(bs_assets, 2),
        "gross_assets_inr": gross_assets,
        "total_liabilities_inr": total_liabilities,
        "net_worth_inr": net_worth,
        "insurance_coverage_inr": round(insurance_coverage, 2),
        "by_category": by_category,
    }


def get_balance_sheet_summary(conn, user_id: int) -> Dict[str, Any]:
    items = list_balance_sheet_items(conn, user_id=user_id)
    base_summary = get_consolidated_summary(conn, [user_id])
    market_and_epf = float((base_summary.get("totals") or {}).get("grand_total_inr") or 0.0)
    totals = compute_balance_sheet_totals(items, market_gross_assets_inr=market_and_epf)
    return {
        "user_id": user_id,
        "totals": totals,
        "items": items,
    }
