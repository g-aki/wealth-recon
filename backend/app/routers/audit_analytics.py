from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.analytics import (
    get_cashflow_reconciliation,
    get_indian_capital_gains,
    get_xirr_analysis,
)
from app.compare import (
    compare_mf_sources,
    get_cdsl_cas_reconciliation,
    get_groww_stocks_audit,
    get_holding_horizon_analysis,
    get_linked_mf_transactions,
    get_paytm_mf_audit,
    get_paytm_reconciliation,
    get_statement_timeline_coverage,
)
from app.corporate_actions import (
    bulk_create_corporate_actions,
    compute_corporate_action_reconciliation,
    create_corporate_action,
    list_corporate_actions,
    update_corporate_action_status,
)
from app.data_quality import (
    get_data_completeness_summary,
    list_data_quality_issues,
    run_data_quality_scan,
    update_data_quality_issue,
)
from app.db import get_connection
from app.income_analytics import get_dividend_analytics, get_stock_comp_analytics

router = APIRouter()


@router.get("/api/compare/mf")
def get_mf_comparison(user_id: int = Query(default=1)):
    return compare_mf_sources(user_id=user_id)


@router.get("/api/transactions/linked-mf")
def linked_mf_transactions(user_id: int = Query(default=1)):
    return get_linked_mf_transactions(user_id=user_id)


@router.get("/api/audit/timeline-coverage")
def timeline_coverage(user_id: int = Query(default=1)):
    return get_statement_timeline_coverage(user_id=user_id)


@router.get("/api/audit/paytm-reconciliation")
def paytm_reconciliation(user_id: int = Query(default=1)):
    return get_paytm_reconciliation(user_id=user_id)


@router.get("/api/audit/groww-stocks")
def groww_stocks_audit(user_id: int = Query(default=1)):
    return get_groww_stocks_audit(user_id=user_id)


@router.get("/api/audit/paytm-mf")
def paytm_mf_audit(user_id: int = Query(default=1)):
    return get_paytm_mf_audit(user_id=user_id)


@router.get("/api/analytics/holding-horizon")
def holding_horizon_analysis(user_id: int = Query(default=1)):
    return get_holding_horizon_analysis(user_id=user_id)


@router.get("/api/analytics/xirr")
def xirr_analysis(user_id: int = Query(default=1)):
    return get_xirr_analysis(user_id=user_id)


@router.get("/api/analytics/indian-capital-gains")
def indian_capital_gains(user_id: int = Query(default=1)):
    return get_indian_capital_gains(user_id=user_id)


@router.get("/api/audit/cashflow-reconciliation")
def cashflow_reconciliation(user_id: int = Query(default=1)):
    return get_cashflow_reconciliation(user_id=user_id)


@router.get("/api/audit/cdsl-cas")
def cdsl_cas_audit(user_id: int = Query(default=1), as_of_date: Optional[str] = Query(default=None)):
    return get_cdsl_cas_reconciliation(user_id=user_id, as_of_date=as_of_date)


@router.get("/api/analytics/dividends")
def dividends_analytics(user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        return get_dividend_analytics(conn, user_id=user_id)
    finally:
        conn.close()


@router.get("/api/analytics/stock-comp")
def stock_comp_analytics(user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        return get_stock_comp_analytics(conn, user_id=user_id)
    finally:
        conn.close()


class CorporateActionCreateRequest(BaseModel):
    instrument_id: Optional[int] = None
    symbol: Optional[str] = None
    isin: Optional[str] = None
    instrument_name: str
    action_type: str
    ex_date: str
    record_date: Optional[str] = None
    ratio_numerator: float = 1.0
    ratio_denominator: float = 1.0
    new_symbol: Optional[str] = None
    new_isin: Optional[str] = None
    cash_component: float = 0.0
    status: str = "APPROVED"
    source: str = "MANUAL"
    notes: Optional[str] = None


class CorporateActionStatusRequest(BaseModel):
    status: str
    notes: Optional[str] = None


class DataQualityUpdateRequest(BaseModel):
    status: str
    resolution_notes: Optional[str] = None


class CorporateActionBulkRequest(BaseModel):
    actions: List[CorporateActionCreateRequest]


@router.get("/api/corporate-actions")
def get_corporate_actions(
    user_id: int = Query(default=1),
    status: Optional[str] = Query(default=None),
):
    conn = get_connection()
    try:
        return {"items": list_corporate_actions(conn, user_id=user_id, status=status)}
    finally:
        conn.close()


@router.post("/api/corporate-actions")
def add_corporate_action(req: CorporateActionCreateRequest, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        try:
            row = create_corporate_action(conn, user_id=user_id, payload=req.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        conn.commit()
        return {"item": row}
    finally:
        conn.close()


@router.post("/api/corporate-actions/bulk")
def add_corporate_actions_bulk(req: CorporateActionBulkRequest, user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        try:
            rows = bulk_create_corporate_actions(conn, user_id=user_id, items=[a.model_dump() for a in req.actions])
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        conn.commit()
        return {"created": len(rows), "items": rows}
    finally:
        conn.close()


@router.patch("/api/corporate-actions/{action_id}")
def patch_corporate_action(
    action_id: int,
    req: CorporateActionStatusRequest,
    user_id: int = Query(default=1),
):
    conn = get_connection()
    try:
        try:
            row = update_corporate_action_status(conn, user_id=user_id, action_id=action_id, status=req.status, notes=req.notes)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if not row:
            raise HTTPException(status_code=404, detail="Corporate action not found")
        conn.commit()
        return {"item": row}
    finally:
        conn.close()


@router.get("/api/corporate-actions/reconciliation")
def corporate_actions_reconciliation(user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        return compute_corporate_action_reconciliation(conn, user_id=user_id)
    finally:
        conn.close()


@router.get("/api/data-quality/issues")
def get_data_quality_issues(
    user_id: int = Query(default=1),
    status: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
):
    conn = get_connection()
    try:
        return {"items": list_data_quality_issues(conn, user_id=user_id, status=status, severity=severity)}
    finally:
        conn.close()


@router.get("/api/data-quality/completeness")
def get_data_completeness(user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        return get_data_completeness_summary(conn, user_id=user_id)
    finally:
        conn.close()


@router.post("/api/data-quality/scan")
def trigger_data_quality_scan(user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        result = run_data_quality_scan(conn, user_id=user_id)
        conn.commit()
        return result
    finally:
        conn.close()


@router.patch("/api/data-quality/issues/{issue_id}")
def patch_data_quality_issue(
    issue_id: int,
    req: DataQualityUpdateRequest,
    user_id: int = Query(default=1),
):
    conn = get_connection()
    try:
        try:
            row = update_data_quality_issue(
                conn, user_id=user_id, issue_id=issue_id, status=req.status, resolution_notes=req.resolution_notes
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if not row:
            raise HTTPException(status_code=404, detail="Data-quality issue not found")
        conn.commit()
        return {"item": row}
    finally:
        conn.close()
