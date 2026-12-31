from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from app.balance_sheet import (
    create_balance_sheet_item,
    delete_balance_sheet_item,
    get_balance_sheet_summary,
    get_registry_metadata,
    list_balance_sheet_items,
    update_balance_sheet_item,
)
from app.privacy import mask_balance_sheet_item_for_output
from app.db import get_connection
from app.forecasting import (
    compute_portfolio_health_score,
    get_portfolio_stress_test,
    simulate_wealth_forecast,
)
from app.intelligence import (
    compute_tax_harvesting_simulation,
    get_portfolio_overlap,
    get_rebalance_analysis,
    save_allocation_targets,
    upsert_fund_disclosures,
)
from app.planning import (
    create_goal,
    delete_goal,
    dismiss_alert,
    export_custom_report_xlsx,
    generate_custom_report,
    get_nominee_audit,
    list_goals_with_projections,
    list_report_configs,
    refresh_and_list_alerts,
    save_report_config,
)
from app.wealth_history import (
    capture_portfolio_snapshot,
    get_performance_attribution,
    get_wealth_history,
)

router = APIRouter()


class BalanceSheetItemCreateRequest(BaseModel):
    sub_type: str
    name: str
    institution: Optional[str] = None
    account_or_policy_no: Optional[str] = None
    currency: str = "INR"
    principal_or_cost: float = 0.0
    current_value: float = 0.0
    outstanding_balance: float = 0.0
    interest_rate: Optional[float] = None
    start_date: Optional[str] = None
    maturity_date: Optional[str] = None
    emi_amount: Optional[float] = None
    coverage_amount: Optional[float] = None
    nominee_name: Optional[str] = None
    ownership_pct: float = 100.0
    metadata_json: Optional[Dict[str, Any]] = None
    notes: Optional[str] = None


@router.get("/api/balance-sheet/registry")
def balance_sheet_registry():
    return {"items": get_registry_metadata()}


@router.get("/api/balance-sheet/items")
def balance_sheet_items_list(
    user_id: int = Query(default=1),
    category: Optional[str] = Query(default=None),
):
    conn = get_connection()
    try:
        items = list_balance_sheet_items(conn, user_id=user_id, category=category)
        return {"items": [mask_balance_sheet_item_for_output(it) for it in items]}
    finally:
        conn.close()


@router.post("/api/balance-sheet/items")
def balance_sheet_item_create(req: BalanceSheetItemCreateRequest, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        try:
            row = create_balance_sheet_item(conn, user_id=user_id, payload=req.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        conn.commit()
        return {"item": mask_balance_sheet_item_for_output(row)}
    finally:
        conn.close()


@router.delete("/api/balance-sheet/items/{item_id}")
def balance_sheet_item_delete(item_id: int, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        deleted = delete_balance_sheet_item(conn, user_id=user_id, item_id=item_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Balance sheet item not found")
        conn.commit()
        return {"deleted": item_id}
    finally:
        conn.close()


@router.patch("/api/balance-sheet/items/{item_id}")
def balance_sheet_item_update(item_id: int, payload: Dict[str, Any], user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        row = update_balance_sheet_item(conn, user_id=user_id, item_id=item_id, payload=payload)
        if not row:
            raise HTTPException(status_code=404, detail="Balance sheet item not found")
        conn.commit()
        return {"item": mask_balance_sheet_item_for_output(row)}
    finally:
        conn.close()


@router.post("/api/balance-sheet/items/{item_id}/reveal")
def balance_sheet_item_reveal(item_id: int, user_id: int = Query(default=1)):
    """Explicitly reveal the unmasked account_or_policy_no for a single balance sheet item."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT id, account_or_policy_no FROM balance_sheet_items WHERE id = ? AND user_id = ?",
            (item_id, user_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Balance sheet item not found")
        return JSONResponse(
            content={"id": row["id"], "account_or_policy_no": row["account_or_policy_no"]},
            headers={"Cache-Control": "no-store"},
        )
    finally:
        conn.close()


@router.get("/api/balance-sheet/summary")
def balance_sheet_summary(user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        summary = get_balance_sheet_summary(conn, user_id=user_id)
        summary["items"] = [mask_balance_sheet_item_for_output(it) for it in summary.get("items", [])]
        return summary
    finally:
        conn.close()


@router.get("/api/wealth/history")
def wealth_history(
    user_id: int = Query(default=1),
    months: int = Query(default=12, ge=3, le=240),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
):
    conn = get_connection()
    try:
        return get_wealth_history(conn, user_id=user_id, months=months, start_date=start_date, end_date=end_date)
    finally:
        conn.close()


@router.post("/api/wealth/snapshots/capture")
def wealth_snapshot_capture(
    user_id: int = Query(default=1),
    granularity: str = Query(default="MONTHLY"),
):
    conn = get_connection()
    try:
        try:
            row = capture_portfolio_snapshot(conn, user_id=user_id, granularity=granularity)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        conn.commit()
        return {"snapshot": row}
    finally:
        conn.close()


@router.get("/api/analytics/attribution")
def wealth_attribution(user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        return get_performance_attribution(conn, user_id=user_id)
    finally:
        conn.close()


class FundDisclosureItem(BaseModel):
    fund_name: str
    fund_isin: Optional[str] = None
    disclosure_date: str
    stock_name: str
    stock_isin: Optional[str] = None
    stock_symbol: Optional[str] = None
    sector: Optional[str] = None
    weight_pct: float


class FundDisclosureUploadRequest(BaseModel):
    disclosures: List[FundDisclosureItem]


class RebalanceTargetsRequest(BaseModel):
    targets: Dict[str, float]


@router.post("/api/intelligence/disclosures")
def upload_fund_disclosures(req: FundDisclosureUploadRequest, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        count = upsert_fund_disclosures(conn, user_id=user_id, items=[d.model_dump() for d in req.disclosures])
        conn.commit()
        return {"upserted": count}
    finally:
        conn.close()


@router.get("/api/intelligence/overlap")
def portfolio_overlap(user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        return get_portfolio_overlap(conn, user_id=user_id)
    finally:
        conn.close()


@router.get("/api/intelligence/tax-simulation")
def tax_simulation(user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        return compute_tax_harvesting_simulation(conn, user_id=user_id)
    finally:
        conn.close()


@router.get("/api/intelligence/rebalance")
def rebalance_plan(
    user_id: int = Query(default=1),
    mode: str = Query(default="FRESH_INVESTMENT"),
):
    conn = get_connection()
    try:
        try:
            return get_rebalance_analysis(conn, user_id=user_id, mode=mode)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    finally:
        conn.close()


@router.post("/api/intelligence/rebalance/targets")
def update_rebalance_targets(req: RebalanceTargetsRequest, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        try:
            saved = save_allocation_targets(conn, user_id=user_id, targets=req.targets)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        conn.commit()
        return {"targets": saved}
    finally:
        conn.close()


class GoalCreateRequest(BaseModel):
    name: str
    category: str = "WEALTH"
    target_amount: float
    target_date: str
    allocated_corpus: float = 0.0
    monthly_contribution: float = 0.0
    annual_step_up_pct: float = 0.0
    expected_return_pct: float = 12.0
    inflation_pct: float = 6.0
    earmarked_bucket: Optional[str] = None
    notes: Optional[str] = None


class ReportConfigRequest(BaseModel):
    name: str
    sections: List[str]
    filters: Dict[str, Any] = {}


class ReportGenerateRequest(BaseModel):
    sections: List[str]


@router.get("/api/planning/goals")
def planning_goals_list(user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        return list_goals_with_projections(conn, user_id=user_id)
    finally:
        conn.close()


@router.post("/api/planning/goals")
def planning_goals_create(req: GoalCreateRequest, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        row = create_goal(conn, user_id=user_id, payload=req.model_dump())
        conn.commit()
        return {"item": row}
    finally:
        conn.close()


@router.delete("/api/planning/goals/{goal_id}")
def planning_goals_delete(goal_id: int, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        if not delete_goal(conn, user_id=user_id, goal_id=goal_id):
            raise HTTPException(status_code=404, detail="Goal not found")
        conn.commit()
        return {"deleted": goal_id}
    finally:
        conn.close()


@router.get("/api/planning/alerts")
def planning_alerts_list(user_id: int = Query(default=1), horizon_days: int = Query(default=90)):
    conn = get_connection()
    try:
        items = refresh_and_list_alerts(conn, user_id=user_id, horizon_days=horizon_days)
        conn.commit()
        return {"items": items}
    finally:
        conn.close()


@router.patch("/api/planning/alerts/{alert_id}")
def planning_alerts_dismiss(alert_id: int, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        row = dismiss_alert(conn, user_id=user_id, alert_id=alert_id)
        if not row:
            raise HTTPException(status_code=404, detail="Alert not found")
        conn.commit()
        return {"item": row}
    finally:
        conn.close()


@router.get("/api/planning/nominee-audit")
def planning_nominee_audit(user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        return get_nominee_audit(conn, user_id=user_id)
    finally:
        conn.close()


@router.get("/api/reports/configs")
def report_configs_list(user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        return {"items": list_report_configs(conn, user_id=user_id)}
    finally:
        conn.close()


@router.post("/api/reports/configs")
def report_configs_save(req: ReportConfigRequest, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        row = save_report_config(conn, user_id=user_id, name=req.name, sections=req.sections, filters=req.filters)
        conn.commit()
        return {"item": row}
    finally:
        conn.close()


@router.post("/api/reports/generate")
def report_generate(req: ReportGenerateRequest, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        return generate_custom_report(conn, user_id=user_id, sections=req.sections)
    finally:
        conn.close()


@router.post("/api/reports/export")
def report_export_xlsx(req: ReportGenerateRequest, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        xlsx_bytes = export_custom_report_xlsx(conn, user_id=user_id, sections=req.sections)
        return Response(
            content=xlsx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=wealth_recon_report.xlsx"},
        )
    finally:
        conn.close()


class ForecastSimulateRequest(BaseModel):
    starting_corpus_inr: Optional[float] = None
    monthly_contribution_inr: float = 50000.0
    annual_step_up_pct: float = 5.0
    expected_return_pct: float = 11.0
    inflation_pct: float = 6.0
    current_age: int = 35
    retirement_age: int = 55
    life_expectancy: int = 85
    current_annual_expenses_inr: float = 1200000.0
    safe_withdrawal_rate_pct: float = 4.0


class StressTestRequest(BaseModel):
    equity_shock_pct: float = -30.0
    us_fx_shock_pct: float = -10.0
    debt_shock_pct: float = -5.0
    gold_shock_pct: float = 5.0
    concentrated_symbol: Optional[str] = None
    concentrated_shock_pct: float = 0.0


@router.post("/api/forecasting/simulate")
def forecasting_simulate(req: ForecastSimulateRequest, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        start_corpus = req.starting_corpus_inr
        if start_corpus is None:
            bs = get_balance_sheet_summary(conn, user_id=user_id)
            start_corpus = float((bs.get("totals") or {}).get("net_worth_inr") or 0.0)
        return simulate_wealth_forecast(
            starting_corpus_inr=start_corpus,
            monthly_contribution_inr=req.monthly_contribution_inr,
            annual_step_up_pct=req.annual_step_up_pct,
            expected_return_pct=req.expected_return_pct,
            inflation_pct=req.inflation_pct,
            current_age=req.current_age,
            retirement_age=req.retirement_age,
            life_expectancy=req.life_expectancy,
            current_annual_expenses_inr=req.current_annual_expenses_inr,
            safe_withdrawal_rate_pct=req.safe_withdrawal_rate_pct,
        )
    finally:
        conn.close()


@router.post("/api/forecasting/stress-test")
def forecasting_stress_test(req: StressTestRequest, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        return get_portfolio_stress_test(
            conn,
            user_id=user_id,
            equity_shock_pct=req.equity_shock_pct,
            us_fx_shock_pct=req.us_fx_shock_pct,
            debt_shock_pct=req.debt_shock_pct,
            gold_shock_pct=req.gold_shock_pct,
            concentrated_symbol=req.concentrated_symbol,
            concentrated_shock_pct=req.concentrated_shock_pct,
        )
    finally:
        conn.close()


@router.get("/api/analytics/health-score")
def analytics_health_score(user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        return compute_portfolio_health_score(conn, user_id=user_id)
    finally:
        conn.close()
