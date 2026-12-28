from __future__ import annotations

from dataclasses import asdict
from decimal import Decimal
import hashlib
import json
import logging
from pathlib import Path
import re
import shutil
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

from app.parsers.salary import (
    DEFAULT_SALARY_REGISTRY,
    ParsedSalarySlip,
    SalaryComponent,
    SalaryComponentMapper,
    SalaryDocumentContext,
    SalaryValidator,
)


_PAY_PERIOD_RE = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


def validate_pay_period(
    pay_period: Any,
    month: Any = None,
    year: Any = None,
) -> Tuple[str, int, int]:
    """Validate and normalize a payslip pay_period as strict YYYY-MM (1990-2100)."""
    raw = str(pay_period or "").strip()
    m = _PAY_PERIOD_RE.fullmatch(raw)
    if not m:
        raise ValueError(
            f"Invalid or missing pay_period ({pay_period!r}). Expected YYYY-MM (e.g. 2025-04)."
        )
    yr = int(m.group(1))
    mo = int(m.group(2))
    if not (1990 <= yr <= 2100):
        raise ValueError(
            f"Pay period year out of supported bounds ({raw}). Expected year between 1990 and 2100."
        )
    if month is not None and str(month).strip() != "":
        if int(month) != mo:
            raise ValueError(
                f"payslip_month ({month}) does not match pay_period ({raw})."
            )
    if year is not None and str(year).strip() != "":
        if int(year) != yr:
            raise ValueError(
                f"payslip_year ({year}) does not match pay_period ({raw})."
            )
    return raw, mo, yr


def _find_duplicate_salary_record(
    conn,
    user_id: int,
    employer_name: str,
    pay_period: str,
    payslip_type: str = "REGULAR",
) -> Optional[Dict[str, Any]]:
    row = conn.execute(
        """
        SELECT r.id, r.pay_period, r.payslip_type, e.employer_name, sf.filename
        FROM salary_records r
        JOIN salary_employers e ON e.id = r.employer_id
        LEFT JOIN source_files sf ON sf.id = r.source_file_id
        WHERE r.user_id = ?
          AND LOWER(TRIM(e.employer_name)) = LOWER(TRIM(?))
          AND r.pay_period = ?
          AND UPPER(COALESCE(r.payslip_type, 'REGULAR')) = UPPER(?)
        LIMIT 1
        """,
        (user_id, employer_name, pay_period, payslip_type),
    ).fetchone()
    return dict(row) if row else None


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def _serialize_component(c: SalaryComponent) -> Dict[str, Any]:
    return {
        "original_label": c.original_label,
        "normalized_name": c.normalized_name,
        "category": c.category,
        "component_type": c.component_type,
        "amount": float(c.amount),
        "arrear_amount": float(c.arrear_amount) if c.arrear_amount is not None else None,
        "reference_amount": float(c.reference_amount) if c.reference_amount is not None else None,
        "ytd_amount": float(c.ytd_amount) if c.ytd_amount is not None else None,
        "currency": c.currency,
        "is_non_cash_perq": c.is_non_cash_perq,
        "is_unknown": c.is_unknown,
        "source_page": c.source_page,
        "extraction_method": c.extraction_method,
        "confidence": c.confidence,
    }


def _load_user_mapper(conn, user_id: int) -> SalaryComponentMapper:
    rows = conn.execute(
        "SELECT original_label, normalized_name, category, is_non_cash_perq FROM salary_component_mappings WHERE user_id = ?",
        (user_id,),
    ).fetchall()
    overrides = {
        r["original_label"]: (r["normalized_name"], r["category"], bool(r["is_non_cash_perq"]))
        for r in rows
    }
    return SalaryComponentMapper(custom_overrides=overrides)


def preview_staged_salary_file(
    conn,
    file_path: Path,
    user_id: int,
) -> List[Dict[str, Any]]:
    """Parse and validate a staged (single- or multi-page) payslip PDF without committing to DB."""
    file_hash = _sha256(file_path)
    existing = conn.execute(
        "SELECT id, filename FROM source_files WHERE user_id = ? AND file_hash = ?",
        (user_id, file_hash),
    ).fetchone()
    if existing:
        return [{
            "filename": file_path.name,
            "file_hash": file_hash,
            "status": "DUPLICATE_DOCUMENT",
            "duplicate_of": existing["filename"],
            "issues": [
                {
                    "rule_id": "SAL_DUPLICATE_FILE",
                    "severity": "MEDIUM",
                    "title": "Duplicate payslip file",
                    "description": f"Already imported as {existing['filename']}.",
                }
            ],
        }]

    ctx = SalaryDocumentContext(file_path)
    slips = DEFAULT_SALARY_REGISTRY.parse_context_multi(ctx)
    mapper = _load_user_mapper(conn, user_id)
    out: List[Dict[str, Any]] = []
    seen_in_file: set[Tuple[str, str, str]] = set()

    for slip in slips:
        for comp in slip.earnings + slip.deductions + slip.employer_contributions:
            norm, cat, non_cash, unknown = mapper.map_component(comp.original_label, comp.component_type)
            comp.normalized_name = norm
            comp.category = cat
            comp.is_non_cash_perq = non_cash
            comp.is_unknown = unknown

        report = SalaryValidator().validate(slip)
        issues = [asdict(i) for i in report.issues]
        status = report.status
        meta = slip.metadata
        emp_name = (meta.employer_name or "").strip()
        p_type = (slip.payslip_type or "REGULAR").upper()
        if emp_name and meta.pay_period:
            dup_key = (emp_name.lower(), meta.pay_period, p_type)
            dup_rec = _find_duplicate_salary_record(conn, user_id, emp_name, meta.pay_period, p_type)
            if dup_rec or dup_key in seen_in_file:
                if dup_rec:
                    rec_label = dup_rec.get("filename") or f"record #{dup_rec['id']}"
                    src_desc = f"Already imported as {rec_label}"
                else:
                    src_desc = "Duplicate entry within the same uploaded file"
                issues.append({
                    "rule_id": "SAL_DUPLICATE_PERIOD",
                    "severity": "HIGH",
                    "title": "Duplicate employer and pay period",
                    "description": f"A {p_type} payslip for {emp_name} ({meta.pay_period}) already exists. {src_desc}.",
                })
                if status in ("PARSED_OK", "PARSED_WITH_WARNINGS"):
                    status = "REQUIRES_REVIEW"
            seen_in_file.add(dup_key)

        out.append({
            "filename": file_path.name,
            "file_hash": file_hash,
            "status": status,
            "parser_name": slip.parser_name,
            "parser_version": slip.parser_version,
            "format_id": slip.format_id,
            "payslip_type": slip.payslip_type,
            "metadata": {
                "employer_name": meta.employer_name,
                "employer_legal_entity": meta.employer_legal_entity,
                "payroll_provider": meta.payroll_provider,
                "designation": meta.designation,
                "department": meta.department,
                "location": meta.location,
                "date_of_joining": meta.date_of_joining,
                "pay_period": meta.pay_period,
                "payslip_month": meta.payslip_month,
                "payslip_year": meta.payslip_year,
                "paid_days": float(meta.paid_days) if meta.paid_days is not None else None,
                "working_days": float(meta.working_days) if meta.working_days is not None else None,
                "lop_days": float(meta.lop_days) if meta.lop_days is not None else None,
                "arrear_paid_days": float(meta.arrear_paid_days) if meta.arrear_paid_days is not None else None,
                "employee_id_masked": meta.employee_id_masked,
                "pan_masked": meta.pan_masked,
                "uan_masked": meta.uan_masked,
                "pf_number_masked": meta.pf_number_masked,
                "bank_name": meta.bank_name,
                "bank_account_masked": meta.bank_account_masked,
            },
            "total_earnings": float(slip.total_earnings) if slip.total_earnings is not None else 0.0,
            "total_deductions": float(slip.total_deductions) if slip.total_deductions is not None else 0.0,
            "net_salary": float(slip.net_salary) if slip.net_salary is not None else 0.0,
            "ytd_earnings": float(slip.ytd_earnings) if slip.ytd_earnings is not None else None,
            "ytd_deductions": float(slip.ytd_deductions) if slip.ytd_deductions is not None else None,
            "earnings": [_serialize_component(c) for c in slip.earnings],
            "deductions": [_serialize_component(c) for c in slip.deductions],
            "employer_contributions": [_serialize_component(c) for c in slip.employer_contributions],
            "statutory_summaries": [_serialize_component(c) for c in slip.statutory_summaries],
            "issues": issues,
        })
    return out


def commit_approved_salary_files(
    conn,
    user_id: int,
    staging_dir: Path,
    dest_dir: Path,
    approved_items: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Persist user-approved (and optionally edited) salary records & components."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    results: List[Dict[str, Any]] = []
    batch_sources: Dict[str, tuple[int, str]] = {}
    validated_items: List[Tuple[Dict[str, Any], str, str, int, int, str, str]] = []
    seen_batch_keys: set[Tuple[str, str, str]] = set()

    # Validate pay periods and duplicate (employer, pay_period, payslip_type) before moving any file.
    for item in approved_items:
        fname = Path(item.get("filename") or "").name
        meta = item.get("metadata") or {}
        pay_period, month, year = validate_pay_period(
            meta.get("pay_period"),
            meta.get("payslip_month"),
            meta.get("payslip_year"),
        )
        employer_name = (meta.get("employer_name") or "Unknown Employer").strip()
        payslip_type = (item.get("payslip_type") or "REGULAR").upper()
        allow_dup = bool(item.get("allow_duplicate", False))
        dup_key = (employer_name.lower(), pay_period, payslip_type)
        if not allow_dup:
            dup_rec = _find_duplicate_salary_record(conn, user_id, employer_name, pay_period, payslip_type)
            if dup_rec:
                raise ValueError(
                    f"Duplicate {payslip_type} payslip for {employer_name} ({pay_period}) already exists."
                )
            if dup_key in seen_batch_keys:
                raise ValueError(
                    f"Duplicate {payslip_type} payslip for {employer_name} ({pay_period}) in this commit batch."
                )
        seen_batch_keys.add(dup_key)
        validated_items.append((item, fname, pay_period, month, year, employer_name, payslip_type))

    for item, fname, pay_period, month, year, employer_name, payslip_type in validated_items:
        all_comps = (
            list(item.get("earnings") or [])
            + list(item.get("deductions") or [])
            + list(item.get("employer_contributions") or [])
            + list(item.get("statutory_summaries") or [])
        )

        if fname in batch_sources:
            source_file_id, final_name = batch_sources[fname]
        else:
            staged_path = staging_dir / fname
            if not staged_path.exists():
                results.append({"filename": fname, "status": "error", "error": "Staged file not found"})
                continue

            file_hash = _sha256(staged_path)
            dup = conn.execute(
                "SELECT id FROM source_files WHERE user_id = ? AND file_hash = ?",
                (user_id, file_hash),
            ).fetchone()
            if dup:
                results.append({"filename": fname, "status": "skipped_duplicate"})
                continue

            final_path = dest_dir / fname
            if final_path.exists():
                final_path = dest_dir / f"{file_hash[:8]}_{fname}"
            shutil.move(str(staged_path), str(final_path))
            final_name = final_path.name

            sf_cur = conn.execute(
                """
                INSERT INTO source_files (user_id, filename, file_path, statement_type, file_hash, rows_parsed)
                VALUES (?, ?, ?, 'salary_payslip', ?, ?)
                """,
                (user_id, final_name, str(final_path), file_hash, len(all_comps)),
            )
            source_file_id = sf_cur.lastrowid
            batch_sources[fname] = (source_file_id, final_name)

        meta = item.get("metadata") or {}

        # Upsert salary_employers
        emp_row = conn.execute(
            "SELECT id FROM salary_employers WHERE user_id = ? AND employer_name = ?",
            (user_id, employer_name),
        ).fetchone()
        if emp_row:
            employer_id = emp_row["id"]
        else:
            emp_cur = conn.execute(
                """
                INSERT INTO salary_employers (user_id, employer_name, legal_entity, payroll_provider, doj)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    employer_name,
                    meta.get("employer_legal_entity"),
                    meta.get("payroll_provider"),
                    meta.get("date_of_joining"),
                ),
            )
            employer_id = emp_cur.lastrowid

        er_total = sum(
            Decimal(str(c.get("amount") or 0))
            for c in (item.get("employer_contributions") or [])
        )
        issues = item.get("issues") or []
        edit_history = item.get("edit_history") or []

        rec_cur = conn.execute(
            """
            INSERT INTO salary_records (
                user_id, employer_id, source_file_id, pay_period, payslip_month, payslip_year,
                payslip_type, designation, department, location,
                paid_days, working_days, lop_days, arrear_paid_days,
                employee_id_masked, pan_masked, uan_masked, pf_number_masked,
                bank_name, bank_account_masked,
                total_earnings, total_deductions, net_salary, employer_contributions_total,
                ytd_earnings, ytd_deductions,
                parser_name, parser_version, format_id, parse_status, approval_status,
                warnings_json, edit_history_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'APPROVED', ?, ?)
            """,
            (
                user_id,
                employer_id,
                source_file_id,
                pay_period,
                month,
                year,
                payslip_type,
                meta.get("designation"),
                meta.get("department"),
                meta.get("location"),
                meta.get("paid_days"),
                meta.get("working_days"),
                meta.get("lop_days"),
                meta.get("arrear_paid_days"),
                meta.get("employee_id_masked"),
                meta.get("pan_masked"),
                meta.get("uan_masked"),
                meta.get("pf_number_masked"),
                meta.get("bank_name"),
                meta.get("bank_account_masked"),
                item.get("total_earnings") or 0,
                item.get("total_deductions") or 0,
                item.get("net_salary") or 0,
                float(er_total),
                item.get("ytd_earnings"),
                item.get("ytd_deductions"),
                item.get("parser_name") or "manual",
                item.get("parser_version") or "1.0.0",
                item.get("format_id") or "manual",
                item.get("status") or "PARSED_OK",
                json.dumps(issues),
                json.dumps(edit_history),
            ),
        )
        record_id = rec_cur.lastrowid

        for c in all_comps:
            conn.execute(
                """
                INSERT INTO salary_components (
                    user_id, salary_record_id, original_label, normalized_name, category,
                    component_type, amount, arrear_amount, reference_amount, ytd_amount,
                    currency, is_non_cash_perq, is_unknown, source_page, extraction_method, confidence
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    record_id,
                    c.get("original_label") or "",
                    c.get("normalized_name") or c.get("original_label") or "",
                    c.get("category") or "unknown_earning",
                    c.get("component_type") or "EARNING",
                    c.get("amount") or 0,
                    c.get("arrear_amount"),
                    c.get("reference_amount"),
                    c.get("ytd_amount"),
                    c.get("currency") or "INR",
                    bool(c.get("is_non_cash_perq", False)),
                    bool(c.get("is_unknown", False)),
                    int(c.get("source_page") or 1),
                    c.get("extraction_method") or "pdfplumber_table",
                    float(c.get("confidence") or 1.0),
                ),
            )

        results.append({
            "filename": final_name,
            "status": "imported",
            "salary_record_id": record_id,
            "pay_period": pay_period,
            "employer_name": employer_name,
        })

    return results


def list_salary_records(conn, user_id: int) -> Dict[str, Any]:
    employers = conn.execute(
        "SELECT id, employer_name, legal_entity, doj FROM salary_employers WHERE user_id = ? ORDER BY employer_name",
        (user_id,),
    ).fetchall()
    records = conn.execute(
        """
        SELECT r.*, e.employer_name, sf.filename
        FROM salary_records r
        JOIN salary_employers e ON e.id = r.employer_id
        LEFT JOIN source_files sf ON sf.id = r.source_file_id
        WHERE r.user_id = ?
        ORDER BY r.payslip_year DESC, r.payslip_month DESC, r.id DESC
        """,
        (user_id,),
    ).fetchall()
    return {"employers": employers, "records": records}


def get_salary_record_detail(conn, user_id: int, record_id: int) -> Optional[Dict[str, Any]]:
    rec = conn.execute(
        """
        SELECT r.*, e.employer_name, e.legal_entity, sf.filename
        FROM salary_records r
        JOIN salary_employers e ON e.id = r.employer_id
        LEFT JOIN source_files sf ON sf.id = r.source_file_id
        WHERE r.user_id = ? AND r.id = ?
        """,
        (user_id, record_id),
    ).fetchone()
    if not rec:
        return None
    comps = conn.execute(
        "SELECT * FROM salary_components WHERE user_id = ? AND salary_record_id = ? ORDER BY component_type, id",
        (user_id, record_id),
    ).fetchall()
    rec["components"] = comps
    return rec


def remove_managed_file(file_path_str: str, data_dir: Path) -> bool:
    """Safely delete a stored file only if it resolves inside <data_dir>/users/."""
    if not file_path_str:
        return False
    try:
        users_root = (data_dir / "users").resolve()
        target = Path(file_path_str).resolve()
        if users_root not in target.parents:
            logger.warning("Refusing to delete file outside managed users directory: %s", target)
            return False
        if target.is_file():
            target.unlink()
            return True
    except OSError as exc:
        logger.warning("Failed to delete orphaned salary file %s: %s", file_path_str, exc)
    return False


def delete_salary_record(
    conn,
    user_id: int,
    record_id: int,
    orphaned_paths: Optional[List[str]] = None,
) -> bool:
    row = conn.execute(
        "SELECT id, source_file_id FROM salary_records WHERE user_id = ? AND id = ?",
        (user_id, record_id),
    ).fetchone()
    if not row:
        return False
    conn.execute("DELETE FROM salary_records WHERE id = ? AND user_id = ?", (record_id, user_id))
    sf_id = row["source_file_id"]
    if sf_id:
        rem = conn.execute(
            "SELECT COUNT(*) AS cnt FROM salary_records WHERE source_file_id = ?",
            (sf_id,),
        ).fetchone()
        if rem and rem["cnt"] == 0:
            sf_row = conn.execute(
                "SELECT file_path FROM source_files WHERE id = ? AND user_id = ?",
                (sf_id, user_id),
            ).fetchone()
            conn.execute("DELETE FROM source_files WHERE id = ? AND user_id = ?", (sf_id, user_id))
            if sf_row and sf_row["file_path"] and orphaned_paths is not None:
                other_ref = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM source_files WHERE file_path = ?",
                    (sf_row["file_path"],),
                ).fetchone()
                if not other_ref or other_ref["cnt"] == 0:
                    orphaned_paths.append(sf_row["file_path"])
    return True


def save_component_mapping(
    conn,
    user_id: int,
    original_label: str,
    component_type: str,
    normalized_name: str,
    category: str,
    is_non_cash_perq: bool = False,
) -> Dict[str, Any]:
    """Persist a user-defined component mapping so future uploads auto-map this label."""
    existing = conn.execute(
        """
        SELECT id FROM salary_component_mappings
        WHERE user_id = ? AND original_label = ? AND component_type = ?
        """,
        (user_id, original_label, component_type.upper()),
    ).fetchone()
    if existing:
        conn.execute(
            """
            UPDATE salary_component_mappings
            SET normalized_name = ?, category = ?, is_non_cash_perq = ?
            WHERE id = ?
            """,
            (normalized_name, category, is_non_cash_perq, existing["id"]),
        )
        mapping_id = existing["id"]
    else:
        cur = conn.execute(
            """
            INSERT INTO salary_component_mappings (
                user_id, original_label, component_type, normalized_name, category, is_non_cash_perq
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (user_id, original_label, component_type.upper(), normalized_name, category, is_non_cash_perq),
        )
        mapping_id = cur.lastrowid
    return {
        "id": mapping_id,
        "original_label": original_label,
        "component_type": component_type.upper(),
        "normalized_name": normalized_name,
        "category": category,
        "is_non_cash_perq": is_non_cash_perq,
    }


def reprocess_salary_record(conn, user_id: int, record_id: int) -> Optional[Dict[str, Any]]:
    """Re-parse an existing salary record from its stored PDF using the latest parser version."""
    rec = conn.execute(
        """
        SELECT r.*, sf.file_path
        FROM salary_records r
        LEFT JOIN source_files sf ON sf.id = r.source_file_id
        WHERE r.user_id = ? AND r.id = ?
        """,
        (user_id, record_id),
    ).fetchone()
    if not rec:
        return None
    fpath = Path(rec.get("file_path") or "")
    if not fpath.exists():
        raise FileNotFoundError(f"Source PDF not found at {fpath}")

    ctx = SalaryDocumentContext(fpath)
    slips = DEFAULT_SALARY_REGISTRY.parse_context_multi(ctx)
    # Match the slip for the same pay_period if multi-page
    target_slip = next(
        (s for s in slips if s.metadata.pay_period == rec["pay_period"]),
        slips[0],
    )
    mapper = _load_user_mapper(conn, user_id)
    for comp in target_slip.earnings + target_slip.deductions + target_slip.employer_contributions:
        norm, cat, non_cash, unknown = mapper.map_component(comp.original_label, comp.component_type)
        comp.normalized_name = norm
        comp.category = cat
        comp.is_non_cash_perq = non_cash
        comp.is_unknown = unknown

    report = SalaryValidator().validate(target_slip)
    er_total = sum((c.amount for c in target_slip.employer_contributions), Decimal("0.00"))

    try:
        hist = json.loads(rec.get("edit_history_json") or "[]") if isinstance(rec.get("edit_history_json"), str) else list(rec.get("edit_history_json") or [])
    except Exception as exc:
        logger.warning("Invalid edit_history_json on salary record %s; resetting history list: %s", rec.get("id"), exc)
        hist = []
    hist.append({"action": "reprocess", "parser_name": target_slip.parser_name, "parser_version": target_slip.parser_version})

    conn.execute(
        """
        UPDATE salary_records
        SET total_earnings = ?, total_deductions = ?, net_salary = ?, employer_contributions_total = ?,
            parser_name = ?, parser_version = ?, format_id = ?, parse_status = ?,
            warnings_json = ?, edit_history_json = ?, updated_at = NOW()
        WHERE id = ? AND user_id = ?
        """,
        (
            float(target_slip.total_earnings or 0),
            float(target_slip.total_deductions or 0),
            float(target_slip.net_salary or 0),
            float(er_total),
            target_slip.parser_name,
            target_slip.parser_version,
            target_slip.format_id,
            report.status,
            json.dumps([asdict(i) for i in report.issues]),
            json.dumps(hist),
            record_id,
            user_id,
        ),
    )
    conn.execute("DELETE FROM salary_components WHERE salary_record_id = ? AND user_id = ?", (record_id, user_id))
    all_comps = target_slip.earnings + target_slip.deductions + target_slip.employer_contributions + target_slip.statutory_summaries
    for c in all_comps:
        conn.execute(
            """
            INSERT INTO salary_components (
                user_id, salary_record_id, original_label, normalized_name, category,
                component_type, amount, arrear_amount, reference_amount, ytd_amount,
                currency, is_non_cash_perq, is_unknown, source_page, extraction_method, confidence
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                record_id,
                c.original_label,
                c.normalized_name,
                c.category,
                c.component_type,
                float(c.amount),
                float(c.arrear_amount) if c.arrear_amount is not None else None,
                float(c.reference_amount) if c.reference_amount is not None else None,
                float(c.ytd_amount) if c.ytd_amount is not None else None,
                c.currency,
                c.is_non_cash_perq,
                c.is_unknown,
                c.source_page,
                c.extraction_method,
                c.confidence,
            ),
        )
    return {"salary_record_id": record_id, "parse_status": report.status, "parser_version": target_slip.parser_version}


def _normalize_wage_month(wage_month: Optional[str], tx_date: Optional[str]) -> Optional[str]:
    from datetime import datetime

    wm = (wage_month or "").strip()
    if wm:
        for fmt in ("%b-%Y", "%b %Y", "%m-%Y", "%Y-%m", "%m/%Y", "%B-%Y", "%B %Y"):
            try:
                dt = datetime.strptime(wm, fmt)
                return f"{dt.year:04d}-{dt.month:02d}"
            except ValueError:
                continue
    if tx_date and len(str(tx_date)) >= 7:
        return str(tx_date)[:7]
    return None


def backfill_employer_pf_from_epf(
    conn,
    user_id: int,
    min_fy_start_year: int = 2023,
) -> Dict[str, Any]:
    """Backfill missing Employer PF on salary_records (from FY 2023-24+) using epf_passbook_entries."""
    epf_rows = conn.execute(
        """
        SELECT member_id, wage_month, transaction_date, tx_type, er_deposit, eps_contribution
        FROM epf_passbook_entries
        WHERE user_id = ?
        """,
        (user_id,),
    ).fetchall()

    seen_epf: set = set()
    epf_by_month: Dict[str, Dict[str, float]] = {}
    for row in epf_rows:
        if str(row.get("tx_type") or "CONTRIBUTION").upper() != "CONTRIBUTION":
            continue
        er = float(row.get("er_deposit") or 0)
        eps = float(row.get("eps_contribution") or 0)
        if er + eps <= 0:
            continue
        ym = _normalize_wage_month(row.get("wage_month"), row.get("transaction_date"))
        if not ym:
            continue
        dedup_key = (
            str(row.get("member_id") or ""),
            ym,
            str(row.get("transaction_date") or "")[:10],
            round(er, 2),
            round(eps, 2),
        )
        if dedup_key in seen_epf:
            continue
        seen_epf.add(dedup_key)
        b = epf_by_month.setdefault(ym, {"er": 0.0, "eps": 0.0})
        b["er"] += er
        b["eps"] += eps

    records = conn.execute(
        """
        SELECT id, pay_period, payslip_year, payslip_month, employer_contributions_total, edit_history_json
        FROM salary_records
        WHERE user_id = ?
        """,
        (user_id,),
    ).fetchall()

    updated_count = 0
    for r in records:
        yr = int(r.get("payslip_year") or 0)
        mo = int(r.get("payslip_month") or 0)
        if not yr or not mo:
            continue
        fy_start = yr if mo >= 4 else yr - 1
        if fy_start < min_fy_start_year:
            continue
        try:
            hist = json.loads(r.get("edit_history_json") or "[]") if isinstance(r.get("edit_history_json"), str) else list(r.get("edit_history_json") or [])
        except Exception as exc:
            logger.warning("Invalid edit_history_json on salary record %s during EPF backfill: %s", r.get("id"), exc)
            hist = []
        was_backfilled = any(isinstance(h, dict) and h.get("action") == "epf_backfill" for h in hist)
        if float(r.get("employer_contributions_total") or 0) > 0 and not was_backfilled:
            continue

        period = str(r.get("pay_period") or f"{yr:04d}-{mo:02d}")
        epf_vals = epf_by_month.get(period)
        if not epf_vals:
            continue

        er_val = round(epf_vals["er"], 2)
        eps_val = round(epf_vals["eps"], 2)
        total_er = round(er_val + eps_val, 2)
        if total_er <= 0:
            continue

        hist.append({
            "action": "epf_backfill",
            "source": "epf_passbook_entries",
            "er_deposit": er_val,
            "eps_contribution": eps_val,
        })

        conn.execute(
            """
            UPDATE salary_records
            SET employer_contributions_total = ?, edit_history_json = ?, updated_at = NOW()
            WHERE id = ? AND user_id = ?
            """,
            (total_er, json.dumps(hist), r["id"], user_id),
        )
        # Remove any prior backfilled components for idempotency
        conn.execute(
            """
            DELETE FROM salary_components
            WHERE salary_record_id = ? AND user_id = ? AND extraction_method = 'epf_passbook_backfill'
            """,
            (r["id"], user_id),
        )
        if er_val > 0:
            conn.execute(
                """
                INSERT INTO salary_components (
                    user_id, salary_record_id, original_label, normalized_name, category,
                    component_type, amount, currency, is_non_cash_perq, is_unknown,
                    source_page, extraction_method, confidence
                )
                VALUES (?, ?, 'Employer EPF (EPF Passbook)', 'Employer EPF Contribution', 'employer_epf',
                        'EMPLOYER_CONTRIBUTION', ?, 'INR', FALSE, FALSE, 1, 'epf_passbook_backfill', 1.0)
                """,
                (user_id, r["id"], er_val),
            )
        if eps_val > 0:
            conn.execute(
                """
                INSERT INTO salary_components (
                    user_id, salary_record_id, original_label, normalized_name, category,
                    component_type, amount, currency, is_non_cash_perq, is_unknown,
                    source_page, extraction_method, confidence
                )
                VALUES (?, ?, 'Employer EPS (EPF Passbook)', 'Employer EPS Contribution', 'employer_eps',
                        'EMPLOYER_CONTRIBUTION', ?, 'INR', FALSE, FALSE, 1, 'epf_passbook_backfill', 1.0)
                """,
                (user_id, r["id"], eps_val),
            )
        updated_count += 1

    return {"updated_records": updated_count, "epf_months_available": len(epf_by_month)}
