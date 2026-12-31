"""Phase 6: Financial Goals, Maturity Alerts, Nominee Audit & Custom Report Builder."""

from __future__ import annotations

from datetime import date, datetime
from io import BytesIO
import json
from typing import Any, Dict, List, Optional

import openpyxl

from app.balance_sheet import get_balance_sheet_summary, list_balance_sheet_items
from app.data_quality import list_data_quality_issues
from app.income_analytics import get_dividend_analytics
from app.wealth_history import get_performance_attribution


def _months_until(target_date_str: str, ref: Optional[date] = None) -> int:
    today = ref or date.today()
    try:
        td = datetime.strptime(target_date_str[:10], "%Y-%m-%d").date()
    except Exception:
        return 0
    return max(0, (td.year - today.year) * 12 + (td.month - today.month))


def _project_corpus(
    initial: float,
    monthly: float,
    annual_step_up_pct: float,
    annual_return_pct: float,
    months: int,
) -> float:
    if months <= 0:
        return initial
    r_m = (annual_return_pct / 100.0) / 12.0
    bal = initial
    cur_sip = monthly
    for m in range(1, months + 1):
        bal = bal * (1.0 + r_m) + cur_sip
        if m % 12 == 0 and annual_step_up_pct > 0:
            cur_sip *= 1.0 + (annual_step_up_pct / 100.0)
    return bal


def compute_goal_projection(goal: Dict[str, Any], ref: Optional[date] = None) -> Dict[str, Any]:
    """Project Conservative / Base / Optimistic corpus, inflation-adjusted target, and shortfall."""
    months = _months_until(str(goal.get("target_date") or ""), ref=ref)
    years = months / 12.0
    target_amt = float(goal.get("target_amount") or 0)
    raw_inf = goal.get("inflation_pct")
    inflation = (float(raw_inf) if raw_inf not in (None, "") else 6.0) / 100.0
    inflated_target = target_amt * ((1.0 + inflation) ** years) if years > 0 else target_amt

    initial = float(goal.get("allocated_corpus") or 0)
    monthly = float(goal.get("monthly_contribution") or 0)
    step_up = float(goal.get("annual_step_up_pct") or 0)
    raw_ret = goal.get("expected_return_pct")
    base_ret = float(raw_ret) if raw_ret not in (None, "") else 12.0

    cons_proj = _project_corpus(initial, monthly, step_up, max(0.0, base_ret - 3.0), months)
    base_proj = _project_corpus(initial, monthly, step_up, base_ret, months)
    opt_proj = _project_corpus(initial, monthly, step_up, base_ret + 2.0, months)

    shortfall = max(0.0, inflated_target - base_proj)
    # Approximate required monthly SIP for shortfall
    r_m = (base_ret / 100.0) / 12.0
    if months > 0 and shortfall > 0:
        if r_m > 0:
            fv_factor = (((1.0 + r_m) ** months) - 1.0) / r_m
            extra_sip = shortfall / fv_factor if fv_factor > 0 else shortfall / months
        else:
            extra_sip = shortfall / months
    else:
        extra_sip = 0.0

    progress_pct = min(100.0, (base_proj / inflated_target) * 100.0) if inflated_target > 0 else 100.0
    return {
        **goal,
        "months_remaining": months,
        "inflation_adjusted_target": round(inflated_target, 2),
        "projected_conservative": round(cons_proj, 2),
        "projected_base": round(base_proj, 2),
        "projected_optimistic": round(opt_proj, 2),
        "shortfall_base": round(shortfall, 2),
        "additional_monthly_sip_needed": round(extra_sip, 2),
        "projected_progress_pct": round(progress_pct, 2),
    }


def list_goals_with_projections(conn, user_id: int) -> Dict[str, Any]:
    rows = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM financial_goals WHERE user_id = ? ORDER BY target_date ASC, id DESC",
            (user_id,),
        ).fetchall()
    ]
    projected = [compute_goal_projection(g) for g in rows]
    total_allocated = sum(float(g.get("allocated_corpus") or 0) for g in rows)
    bs = get_balance_sheet_summary(conn, user_id)
    net_worth = float((bs.get("totals") or {}).get("net_worth_inr") or 0.0)

    return {
        "disclaimer": "Projections are estimates based on user-configured return and inflation assumptions, not guaranteed outcomes.",
        "summary": {
            "goals_count": len(projected),
            "total_allocated_corpus_inr": round(total_allocated, 2),
            "current_net_worth_inr": round(net_worth, 2),
            "over_allocated": total_allocated > net_worth and total_allocated > 0,
        },
        "items": projected,
    }


def create_goal(conn, user_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
    cur = conn.execute(
        """
        INSERT INTO financial_goals (
            user_id, name, category, target_amount, target_date,
            allocated_corpus, monthly_contribution, annual_step_up_pct,
            expected_return_pct, inflation_pct, earmarked_bucket, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user_id,
            payload["name"],
            payload.get("category", "WEALTH"),
            payload["target_amount"],
            payload["target_date"],
            payload.get("allocated_corpus", 0),
            payload.get("monthly_contribution", 0),
            payload.get("annual_step_up_pct", 0),
            payload.get("expected_return_pct", 12.0),
            payload.get("inflation_pct", 6.0),
            payload.get("earmarked_bucket"),
            payload.get("notes"),
        ),
    )
    row = conn.execute("SELECT * FROM financial_goals WHERE id = ?", (cur.lastrowid,)).fetchone()
    return compute_goal_projection(dict(row)) if row else {}


def delete_goal(conn, user_id: int, goal_id: int) -> bool:
    existing = conn.execute("SELECT id FROM financial_goals WHERE id = ? AND user_id = ?", (goal_id, user_id)).fetchone()
    if not existing:
        return False
    conn.execute("DELETE FROM financial_goals WHERE id = ? AND user_id = ?", (goal_id, user_id))
    return True


def refresh_and_list_alerts(conn, user_id: int, horizon_days: int = 90) -> List[Dict[str, Any]]:
    today = date.today()
    bs_items = list_balance_sheet_items(conn, user_id=user_id)
    for it in bs_items:
        m_raw = it.get("maturity_date")
        if not m_raw:
            continue
        m_dt = m_raw if isinstance(m_raw, date) else date.fromisoformat(str(m_raw)[:10])
        days_left = (m_dt - today).days
        if days_left <= horizon_days:
            sev = "HIGH" if days_left <= 15 else ("MEDIUM" if days_left <= 45 else "LOW")
            cat = "INSURANCE_EXPIRY" if it["category"] == "INSURANCE" else "MATURITY"
            akey = f"BS_MATURITY:{it['id']}:{m_dt.isoformat()}"
            title = (
                f"{it['name']} overdue ({m_dt.isoformat()})"
                if days_left < 0
                else f"{it['name']} due in {days_left} days ({m_dt.isoformat()})"
            )
            conn._conn.cursor().execute(
                """
                INSERT INTO in_app_alerts (user_id, alert_key, category, title, due_date, severity, status, source_entity, source_id)
                VALUES (%s, %s, %s, %s, %s, %s, 'OPEN', 'balance_sheet_items', %s)
                ON CONFLICT (user_id, alert_key) DO UPDATE SET
                    title = EXCLUDED.title,
                    severity = EXCLUDED.severity
                """,
                (user_id, akey, cat, title, m_dt.isoformat(), sev, str(it["id"])),
            )

    rows = conn.execute(
        "SELECT * FROM in_app_alerts WHERE user_id = ? ORDER BY CASE status WHEN 'OPEN' THEN 0 ELSE 1 END, due_date ASC NULLS LAST",
        (user_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def dismiss_alert(conn, user_id: int, alert_id: int) -> Optional[Dict[str, Any]]:
    existing = conn.execute("SELECT id FROM in_app_alerts WHERE id = ? AND user_id = ?", (alert_id, user_id)).fetchone()
    if not existing:
        return None
    conn.execute("UPDATE in_app_alerts SET status = 'DISMISSED' WHERE id = ? AND user_id = ?", (alert_id, user_id))
    row = conn.execute("SELECT * FROM in_app_alerts WHERE id = ?", (alert_id,)).fetchone()
    return dict(row) if row else None


def get_nominee_audit(conn, user_id: int) -> Dict[str, Any]:
    """Check nomination completeness across balance sheet items (informational only, not legal advice)."""
    items = list_balance_sheet_items(conn, user_id=user_id)
    missing: List[Dict[str, Any]] = []
    covered: List[Dict[str, Any]] = []
    for it in items:
        if it["category"] == "LIABILITY":
            continue
        nom = (it.get("nominee_name") or "").strip()
        rec = {
            "id": it["id"],
            "category": it["category"],
            "sub_type": it["sub_type"],
            "name": it["name"],
            "institution": it.get("institution"),
            "nominee_name": nom or None,
        }
        if nom:
            covered.append(rec)
        else:
            missing.append(rec)

    return {
        "disclaimer": "Nomination checklist is for informational tracking only and is not a substitute for legal succession advice.",
        "summary": {
            "checked_assets": len(covered) + len(missing),
            "with_nominee": len(covered),
            "missing_nominee": len(missing),
        },
        "missing_items": missing,
        "covered_items": covered,
    }


def list_report_configs(conn, user_id: int) -> List[Dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM saved_reports WHERE user_id = ? ORDER BY id DESC",
        (user_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def save_report_config(conn, user_id: int, name: str, sections: List[str], filters: Dict[str, Any]) -> Dict[str, Any]:
    cur = conn.execute(
        """
        INSERT INTO saved_reports (user_id, name, filters_json, sections_json)
        VALUES (?, ?, ?::jsonb, ?::jsonb)
        """,
        (user_id, name, json.dumps(filters, default=str), json.dumps(sections)),
    )
    row = conn.execute("SELECT * FROM saved_reports WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row) if row else {}


def generate_custom_report(conn, user_id: int, sections: List[str]) -> Dict[str, Any]:
    """Generate a structured multi-section personal wealth report reusing existing analytics."""
    report: Dict[str, Any] = {
        "generated_at": date.today().isoformat(),
        "user_id": user_id,
        "sections": {},
    }
    sec_set = set(sections)
    if "balance_sheet" in sec_set:
        report["sections"]["balance_sheet"] = get_balance_sheet_summary(conn, user_id)
    if "dividends" in sec_set:
        report["sections"]["dividends"] = get_dividend_analytics(conn, user_id)
    if "attribution" in sec_set:
        report["sections"]["attribution"] = get_performance_attribution(conn, user_id)
    if "goals" in sec_set:
        report["sections"]["goals"] = list_goals_with_projections(conn, user_id)
    if "nominee_audit" in sec_set:
        report["sections"]["nominee_audit"] = get_nominee_audit(conn, user_id)
    if "data_quality" in sec_set:
        report["sections"]["data_quality"] = {"items": list_data_quality_issues(conn, user_id)}
    return report


def export_custom_report_xlsx(conn, user_id: int, sections: List[str]) -> bytes:
    """Export selected wealth report sections to an Excel (.xlsx) workbook."""
    report = generate_custom_report(conn, user_id=user_id, sections=sections)
    wb = openpyxl.Workbook()
    # Remove default sheet after creating at least one sheet
    default_ws = wb.active

    sec_data = report.get("sections", {})
    if "balance_sheet" in sec_data:
        ws = wb.create_sheet("Balance Sheet")
        totals = sec_data["balance_sheet"].get("totals") or {}
        ws.append(["Metric", "Amount (INR)"])
        for k, v in totals.items():
            if isinstance(v, (int, float)):
                ws.append([k, v])
        ws.append([])
        ws.append(["Category", "Sub-Type", "Name", "Institution", "Current Value", "Outstanding", "Maturity"])
        for it in sec_data["balance_sheet"].get("items") or []:
            ws.append([it.get("category"), it.get("sub_type"), it.get("name"), it.get("institution"), it.get("current_value"), it.get("outstanding_balance"), str(it.get("maturity_date") or "")])

    if "attribution" in sec_data:
        ws = wb.create_sheet("Attribution")
        ws.append(["Component", "Category", "Amount (INR)"])
        for c in sec_data["attribution"].get("components") or []:
            ws.append([c.get("component"), c.get("category"), c.get("amount_inr")])

    if "dividends" in sec_data:
        ws = wb.create_sheet("Dividends")
        ws.append(["Financial Year", "Gross (INR)", "Tax Withheld (INR)", "Net (INR)"])
        for fy in sec_data["dividends"].get("by_financial_year") or []:
            ws.append([fy.get("financial_year"), fy.get("gross_inr"), fy.get("tax_withheld_inr"), fy.get("net_inr")])

    if "goals" in sec_data:
        ws = wb.create_sheet("Goals")
        ws.append(["Name", "Category", "Target Date", "Inflated Target", "Projected Base", "Shortfall"])
        for g in sec_data["goals"].get("items") or []:
            ws.append([g.get("name"), g.get("category"), str(g.get("target_date") or ""), g.get("inflation_adjusted_target"), g.get("projected_base"), g.get("shortfall_base")])

    if "nominee_audit" in sec_data:
        ws = wb.create_sheet("Nominee Audit")
        ws.append(["Status", "Category", "Name", "Nominee"])
        for m in sec_data["nominee_audit"].get("missing_items") or []:
            ws.append(["MISSING", m.get("category"), m.get("name"), ""])
        for c in sec_data["nominee_audit"].get("covered_items") or []:
            ws.append(["COVERED", c.get("category"), c.get("name"), c.get("nominee_name")])

    if "data_quality" in sec_data:
        ws = wb.create_sheet("Data Quality")
        ws.append(["Severity", "Category", "Title", "Status"])
        for dq in sec_data["data_quality"].get("items") or []:
            ws.append([dq.get("severity"), dq.get("category"), dq.get("title"), dq.get("status")])

    if len(wb.sheetnames) > 1 and default_ws is not None:
        wb.remove(default_ws)

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
