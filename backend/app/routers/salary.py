import re
import shutil
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from app.db import get_active_data_dir, get_connection
from app.ingest import DATA_DIR
from app.routers.users_ingest import get_user_slug
from app.salary.analytics import get_salary_analytics
from app.salary.insights import get_salary_insights, update_salary_anomaly_status
from app.salary.reconciliation import get_salary_bank_reconciliation
from app.salary.reports import export_salary_csv, export_salary_excel
from app.salary.rsu_reconciliation import get_salary_rsu_reconciliation
from app.salary.service import (
    backfill_employer_pf_from_epf,
    commit_approved_salary_files,
    delete_salary_record,
    get_salary_record_detail,
    list_salary_records,
    preview_staged_salary_file,
    remove_managed_file,
    reprocess_salary_record,
    save_component_mapping,
)

router = APIRouter()


class SalaryCommitRequest(BaseModel):
    batch_id: str
    approved_files: List[Dict[str, Any]]


@router.post("/api/users/{user_id}/salary/upload/preview")
async def preview_salary_upload(user_id: int, files: List[UploadFile] = File(...)):
    slug = get_user_slug(user_id)
    batch_id = uuid.uuid4().hex
    staging_dir = get_active_data_dir(DATA_DIR) / "users" / slug / "_staging" / batch_id
    staging_dir.mkdir(parents=True, exist_ok=True)

    conn = get_connection()
    try:
        items: List[Dict[str, Any]] = []
        for up in files:
            fname = Path(up.filename or "payslip.pdf").name
            if Path(fname).suffix.lower() != ".pdf":
                items.append({
                    "filename": fname,
                    "status": "UNSUPPORTED_FORMAT",
                    "issues": [{"rule_id": "SAL_FILE_TYPE", "severity": "HIGH", "title": "Unsupported file type", "description": "Expected a .pdf payslip file."}],
                })
                continue
            target = staging_dir / fname
            target.write_bytes(await up.read())
            try:
                items.extend(preview_staged_salary_file(conn, target, user_id=user_id))
            except Exception as exc:
                target.unlink(missing_ok=True)
                items.append({
                    "filename": fname,
                    "status": "REQUIRES_REVIEW",
                    "issues": [{"rule_id": "SAL_PARSE_ERROR", "severity": "HIGH", "title": "Parse error", "description": str(exc)}],
                })
        return {"batch_id": batch_id, "user_id": user_id, "files": items}
    finally:
        conn.close()


@router.post("/api/users/{user_id}/salary/upload/commit")
def commit_salary_upload(user_id: int, req: SalaryCommitRequest):
    if not re.fullmatch(r"[a-fA-F0-9]{16,64}", req.batch_id):
        raise HTTPException(status_code=400, detail="Invalid batch_id")
    slug = get_user_slug(user_id)
    staging_dir = get_active_data_dir(DATA_DIR) / "users" / slug / "_staging" / req.batch_id
    if not staging_dir.exists():
        raise HTTPException(status_code=404, detail="Staging batch not found or expired")
    dest_dir = get_active_data_dir(DATA_DIR) / "users" / slug / "Salary"

    conn = get_connection()
    try:
        try:
            results = commit_approved_salary_files(
                conn,
                user_id=user_id,
                staging_dir=staging_dir,
                dest_dir=dest_dir,
                approved_items=req.approved_files,
            )
        except ValueError as exc:
            conn.rollback()
            raise HTTPException(status_code=400, detail=str(exc))
        conn.commit()
        shutil.rmtree(staging_dir, ignore_errors=True)
        return {"user_id": user_id, "results": results}
    finally:
        conn.close()


@router.delete("/api/users/{user_id}/salary/upload/preview/{batch_id}")
def discard_salary_preview(user_id: int, batch_id: str):
    if not re.fullmatch(r"[a-fA-F0-9]{16,64}", batch_id):
        raise HTTPException(status_code=400, detail="Invalid batch_id")
    slug = get_user_slug(user_id)
    staging_dir = get_active_data_dir(DATA_DIR) / "users" / slug / "_staging" / batch_id
    shutil.rmtree(staging_dir, ignore_errors=True)
    return {"discarded": True}


@router.get("/api/users/{user_id}/salary/records")
def get_salary_records(user_id: int):
    conn = get_connection()
    try:
        return list_salary_records(conn, user_id=user_id)
    finally:
        conn.close()


@router.get("/api/users/{user_id}/salary/analytics")
def salary_analytics(
    user_id: int,
    employer_id: Optional[int] = Query(default=None),
    fy: Optional[str] = Query(default=None),
    year: Optional[int] = Query(default=None),
    start_period: Optional[str] = Query(default=None),
    end_period: Optional[str] = Query(default=None),
):
    conn = get_connection()
    try:
        return get_salary_analytics(
            conn,
            user_id=user_id,
            employer_id=employer_id,
            fy=fy,
            year=year,
            start_period=start_period,
            end_period=end_period,
        )
    finally:
        conn.close()


@router.get("/api/users/{user_id}/salary/reconciliation")
def salary_reconciliation(
    user_id: int,
    employer_id: Optional[int] = Query(default=None),
    fy: Optional[str] = Query(default=None),
    year: Optional[int] = Query(default=None),
    start_period: Optional[str] = Query(default=None),
    end_period: Optional[str] = Query(default=None),
):
    conn = get_connection()
    try:
        return get_salary_bank_reconciliation(
            conn,
            user_id=user_id,
            employer_id=employer_id,
            fy=fy,
            year=year,
            start_period=start_period,
            end_period=end_period,
        )
    finally:
        conn.close()


@router.get("/api/users/{user_id}/salary/rsu-reconciliation")
def salary_rsu_reconciliation(
    user_id: int,
    employer_id: Optional[int] = Query(default=None),
    fy: Optional[str] = Query(default=None),
    year: Optional[int] = Query(default=None),
    start_period: Optional[str] = Query(default=None),
    end_period: Optional[str] = Query(default=None),
):
    conn = get_connection()
    try:
        return get_salary_rsu_reconciliation(
            conn,
            user_id=user_id,
            employer_id=employer_id,
            fy=fy,
            year=year,
            start_period=start_period,
            end_period=end_period,
        )
    finally:
        conn.close()


@router.get("/api/users/{user_id}/salary/insights")
def salary_insights(
    user_id: int,
    employer_id: Optional[int] = Query(default=None),
    fy: Optional[str] = Query(default=None),
    year: Optional[int] = Query(default=None),
    start_period: Optional[str] = Query(default=None),
    end_period: Optional[str] = Query(default=None),
):
    conn = get_connection()
    try:
        return get_salary_insights(
            conn,
            user_id=user_id,
            employer_id=employer_id,
            fy=fy,
            year=year,
            start_period=start_period,
            end_period=end_period,
        )
    finally:
        conn.close()


class SalaryMappingRequest(BaseModel):
    original_label: str
    component_type: str
    normalized_name: str
    category: str
    is_non_cash_perq: bool = False


@router.post("/api/users/{user_id}/salary/mappings")
def create_salary_mapping(user_id: int, req: SalaryMappingRequest):
    conn = get_connection()
    try:
        res = save_component_mapping(
            conn,
            user_id=user_id,
            original_label=req.original_label,
            component_type=req.component_type,
            normalized_name=req.normalized_name,
            category=req.category,
            is_non_cash_perq=req.is_non_cash_perq,
        )
        conn.commit()
        return res
    finally:
        conn.close()


class SalaryAnomalyStatusRequest(BaseModel):
    issue_key: str
    rule_id: str
    severity: str = "MEDIUM"
    title: str
    description: str = ""
    status: str
    resolution_notes: Optional[str] = None


@router.post("/api/users/{user_id}/salary/anomalies/status")
def set_salary_anomaly_status(user_id: int, req: SalaryAnomalyStatusRequest):
    conn = get_connection()
    try:
        res = update_salary_anomaly_status(
            conn,
            user_id=user_id,
            issue_key=req.issue_key,
            rule_id=req.rule_id,
            severity=req.severity,
            title=req.title,
            description=req.description,
            status=req.status,
            resolution_notes=req.resolution_notes,
        )
        conn.commit()
        return res
    finally:
        conn.close()


@router.get("/api/users/{user_id}/salary/export")
def salary_export(
    user_id: int,
    format: str = Query(default="csv"),
    employer_id: Optional[int] = Query(default=None),
    fy: Optional[str] = Query(default=None),
):
    conn = get_connection()
    try:
        records = conn.execute(
            """
            SELECT r.*, e.employer_name
            FROM salary_records r
            JOIN salary_employers e ON e.id = r.employer_id
            WHERE r.user_id = ?
            ORDER BY r.payslip_year ASC, r.payslip_month ASC, r.id ASC
            """,
            (user_id,),
        ).fetchall()
        if format.lower() == "xlsx":
            components = conn.execute(
                "SELECT * FROM salary_components WHERE user_id = ? ORDER BY id ASC",
                (user_id,),
            ).fetchall()
            xlsx_bytes = export_salary_excel(records, components, employer_id=employer_id, fy=fy)
            return Response(
                content=xlsx_bytes,
                media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                headers={"Content-Disposition": 'attachment; filename="salary_report.xlsx"'},
            )
        csv_text = export_salary_csv(records, employer_id=employer_id, fy=fy)
        return Response(
            content=csv_text,
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="salary_report.csv"'},
        )
    finally:
        conn.close()


@router.get("/api/users/{user_id}/salary/records/{record_id}")
def get_salary_record(user_id: int, record_id: int):
    conn = get_connection()
    try:
        detail = get_salary_record_detail(conn, user_id=user_id, record_id=record_id)
        if not detail:
            raise HTTPException(status_code=404, detail="Salary record not found")
        return detail
    finally:
        conn.close()


@router.delete("/api/users/{user_id}/salary/records/{record_id}")
def remove_salary_record(user_id: int, record_id: int):
    conn = get_connection()
    orphaned_paths: List[str] = []
    try:
        deleted = delete_salary_record(
            conn,
            user_id=user_id,
            record_id=record_id,
            orphaned_paths=orphaned_paths,
        )
        if not deleted:
            raise HTTPException(status_code=404, detail="Salary record not found")
        conn.commit()
    finally:
        conn.close()
    removed_files = sum(1 for p in orphaned_paths if remove_managed_file(p, get_active_data_dir(DATA_DIR)))
    return {"deleted": True, "deleted_files": removed_files}


@router.post("/api/users/{user_id}/salary/records/{record_id}/reprocess")
def reprocess_salary(user_id: int, record_id: int):
    conn = get_connection()
    try:
        res = reprocess_salary_record(conn, user_id=user_id, record_id=record_id)
        if not res:
            raise HTTPException(status_code=404, detail="Salary record not found")
        conn.commit()
        return res
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    finally:
        conn.close()


@router.post("/api/users/{user_id}/salary/backfill-epf")
def backfill_salary_epf(user_id: int, min_fy_start_year: int = Query(default=2023)):
    conn = get_connection()
    try:
        res = backfill_employer_pf_from_epf(conn, user_id=user_id, min_fy_start_year=min_fy_start_year)
        conn.commit()
        return res
    finally:
        conn.close()
