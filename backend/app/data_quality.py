"""Phase 2B: Unified Anomaly & Data-Quality Detection Engine."""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

from app.analytics import get_cashflow_reconciliation, get_epf_summary
from app.compare import get_statement_timeline_coverage

logger = logging.getLogger(__name__)

VALID_DQ_STATUSES = {"OPEN", "ACKNOWLEDGED", "RESOLVED"}


def _upsert_issue(conn, user_id: int, issue: Dict[str, Any]) -> None:
    conn._conn.cursor().execute(
        """
        INSERT INTO data_quality_issues (
            user_id, issue_key, rule_id, severity, category, title, description,
            affected_entity, affected_id, supporting_evidence, suggested_resolution, status
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, 'OPEN')
        ON CONFLICT (user_id, issue_key) DO UPDATE SET
            severity = EXCLUDED.severity,
            title = EXCLUDED.title,
            description = EXCLUDED.description,
            supporting_evidence = EXCLUDED.supporting_evidence,
            suggested_resolution = EXCLUDED.suggested_resolution,
            status = CASE
                WHEN data_quality_issues.status IN ('ACKNOWLEDGED', 'RESOLVED') THEN data_quality_issues.status
                ELSE 'OPEN'
            END,
            updated_at = NOW()
        """,
        (
            user_id,
            issue["issue_key"],
            issue["rule_id"],
            issue["severity"],
            issue["category"],
            issue["title"],
            issue["description"],
            issue.get("affected_entity"),
            issue.get("affected_id"),
            json.dumps(issue.get("supporting_evidence") or {}, default=str),
            issue.get("suggested_resolution"),
        ),
    )


def detect_data_quality_issues(conn, user_id: int) -> List[Dict[str, Any]]:
    """Run deterministic anomaly & data-quality rules without modifying source records."""
    issues: List[Dict[str, Any]] = []

    # 1. Invalid quantities or negative prices in holdings/transactions
    bad_holdings = conn.execute(
        """
        SELECT id, source_system, instrument_name, quantity
        FROM consolidated_holdings
        WHERE user_id = ? AND quantity <= 0
        """,
        (user_id,),
    ).fetchall()
    for r in bad_holdings:
        issues.append(
            {
                "issue_key": f"DQ_INVALID_HOLDING_QTY:{r['id']}",
                "rule_id": "DQ_INVALID_QTY_OR_PRICE",
                "severity": "HIGH",
                "category": "HOLDINGS",
                "title": f"Non-positive holding quantity: {r['instrument_name']}",
                "description": f"{r['source_system']} holding has quantity {r['quantity']}.",
                "affected_entity": "consolidated_holdings",
                "affected_id": str(r["id"]),
                "supporting_evidence": dict(r),
                "suggested_resolution": "Inspect source statement or re-import updated holdings snapshot.",
            }
        )

    # 2. Unmapped / UNKNOWN_SYMBOL holdings or US lots
    unknown_us = conn.execute(
        """
        SELECT id, broker_platform, instrument_name, symbol
        FROM us_stock_lots
        WHERE user_id = ? AND (symbol = 'UNKNOWN_SYMBOL' OR COALESCE(TRIM(symbol), '') = '')
        """,
        (user_id,),
    ).fetchall()
    for r in unknown_us:
        issues.append(
            {
                "issue_key": f"DQ_UNKNOWN_US_SYMBOL:{r['id']}",
                "rule_id": "DQ_UNMAPPED_SYMBOL",
                "severity": "HIGH",
                "category": "US_STOCKS",
                "title": f"Missing ticker symbol for {r['instrument_name']}",
                "description": f"US lot from {r['broker_platform']} has placeholder symbol '{r['symbol']}'.",
                "affected_entity": "us_stock_lots",
                "affected_id": str(r["id"]),
                "supporting_evidence": dict(r),
                "suggested_resolution": "Re-upload via Preview & Review and supply the ticker symbol override.",
            }
        )

    # 3. Potential duplicate transactions (same source, instrument, date, type, qty, amount)
    dup_txs = conn.execute(
        """
        SELECT source_system, instrument_name, execution_date, transaction_type,
               quantity, gross_amount, COUNT(*) AS cnt
        FROM consolidated_transactions
        WHERE user_id = ?
        GROUP BY source_system, instrument_name, execution_date, transaction_type, quantity, gross_amount
        HAVING COUNT(*) > 1
        """,
        (user_id,),
    ).fetchall()
    for r in dup_txs:
        issues.append(
            {
                "issue_key": f"DQ_DUP_TX:{r['source_system']}:{r['instrument_name']}:{r['execution_date']}:{r['transaction_type']}:{r['quantity']}",
                "rule_id": "DQ_DUPLICATE_TX",
                "severity": "MEDIUM",
                "category": "TRANSACTIONS",
                "title": f"Potential duplicate {r['transaction_type']} on {r['execution_date']}",
                "description": f"{r['cnt']} identical {r['source_system']} transactions for {r['instrument_name']} (qty {r['quantity']}, amt {r['gross_amount']}).",
                "affected_entity": "consolidated_transactions",
                "affected_id": f"{r['source_system']}:{r['execution_date']}",
                "supporting_evidence": dict(r),
                "suggested_resolution": "Verify if multiple lots executed at the same price or if overlapping statements were imported.",
            }
        )

    return issues


def run_data_quality_scan(conn, user_id: int) -> Dict[str, Any]:
    """Run direct SQL anomaly rules + existing compare/analytics coverage checks and persist to data_quality_issues."""
    issues = detect_data_quality_issues(conn, user_id=user_id)

    # 4. Reuse timeline-coverage gaps
    excluded_categories: set[str] = {"SALARY"}
    try:
        tl = get_statement_timeline_coverage(user_id=user_id)
        timeline_gaps: List[Dict[str, Any]] = []
        for section_key in ("paytm_eq_tradebook", "paytm_fund_ledger"):
            section = tl.get(section_key) or {}
            timeline_gaps.extend(section.get("missing_gaps") or [])
        for bank in tl.get("bank_statements") or []:
            timeline_gaps.extend(bank.get("missing_gaps") or [])

        for gap in timeline_gaps:
            source = str(gap.get("statement_type") or gap.get("source") or "Unknown")
            gap_start = gap.get("gap_start")
            gap_end = gap.get("gap_end")
            period = (
                f"{gap_start} to {gap_end}"
                if (gap_start and gap_end)
                else str(gap.get("period") or "Unknown")
            )
            days_missing = gap.get("days_missing")
            unmatched_cnt = gap.get("unmatched_settlements_count")
            desc = (
                f"Missing {days_missing} day(s) of coverage ({period})"
                + (f"; {unmatched_cnt} unmatched settlement(s) in gap." if unmatched_cnt else ".")
                if days_missing is not None
                else str(gap.get("reason") or "Missing statement coverage detected.")
            )
            issues.append(
                {
                    "issue_key": f"DQ_TIMELINE_GAP:{source}:{period}",
                    "rule_id": "DQ_TIMELINE_GAP",
                    "severity": "MEDIUM",
                    "category": "TIMELINE",
                    "title": f"Missing statement period: {source} ({period})",
                    "description": desc,
                    "affected_entity": "source_files",
                    "affected_id": source,
                    "supporting_evidence": gap,
                    "suggested_resolution": "Upload the missing statement period for complete FIFO & cashflow coverage.",
                }
            )
    except Exception as exc:
        excluded_categories.add("TIMELINE")
        logger.warning("Data-quality timeline gap check failed for user %s: %s", user_id, exc)

    # 5. Reuse 3-way cashflow unmatched bank transfers
    try:
        cf = get_cashflow_reconciliation(user_id=user_id)
        for item in cf.get("transfer_items") or []:
            if item.get("status") == "UNMATCHED":
                bank_name = str(item.get("bank_name") or "Bank")
                platform = str(item.get("platform") or "Broker")
                tx_date = str(item.get("date") or "")
                direction = str(item.get("direction") or "")
                amount = item.get("amount")
                issues.append(
                    {
                        "issue_key": f"DQ_UNMATCHED_CF:{bank_name}:{platform}:{tx_date}:{direction}:{amount}",
                        "rule_id": "DQ_UNMATCHED_BANK_CASHFLOW",
                        "severity": "LOW",
                        "category": "CASHFLOW",
                        "title": f"Unmatched bank transfer ({platform})",
                        "description": f"Bank transfer ({bank_name}, {direction}) of {amount} on {tx_date} has no matching broker ledger/holding entry.",
                        "affected_entity": "bank_transactions",
                        "affected_id": f"{bank_name}:{tx_date}:{amount}",
                        "supporting_evidence": item,
                        "suggested_resolution": "Upload the corresponding broker fund ledger or mark as non-investment transfer.",
                    }
                )
    except Exception as exc:
        excluded_categories.add("CASHFLOW")
        logger.warning("Data-quality cashflow check failed for user %s: %s", user_id, exc)

    # 6. Reuse EPF missing FYs
    try:
        epf = get_epf_summary(user_id=user_id)
        transfer_audit = epf.get("transfer_audit") or {}
        for fy_item in transfer_audit.get("missing_fys") or []:
            if isinstance(fy_item, dict):
                fy_label = str(fy_item.get("expected_fy") or "Unknown")
                member_id = str(fy_item.get("member_id") or "")
                company_name = str(fy_item.get("company_name") or "")
                issue_key = f"DQ_EPF_MISSING_FY:{member_id}:{fy_label}"
                desc = f"EPF passbook coverage is missing financial year {fy_label}" + (
                    f" for {company_name}." if company_name else "."
                )
                evidence = fy_item
            else:
                fy_label = str(fy_item)
                issue_key = f"DQ_EPF_MISSING_FY:{fy_label}"
                desc = f"EPF passbook coverage is missing financial year {fy_label}."
                evidence = {"financial_year": fy_label}
            issues.append(
                {
                    "issue_key": issue_key,
                    "rule_id": "DQ_EPF_MISSING_FY",
                    "severity": "MEDIUM",
                    "category": "EPF",
                    "title": f"Missing EPF passbook FY: {fy_label}",
                    "description": desc,
                    "affected_entity": "epf_passbook_entries",
                    "affected_id": fy_label,
                    "supporting_evidence": evidence,
                    "suggested_resolution": "Download and upload the EPF passbook for this financial year.",
                }
            )
    except Exception as exc:
        excluded_categories.add("EPF")
        logger.warning("Data-quality EPF missing-FY check failed for user %s: %s", user_id, exc)

    detected_keys = {iss["issue_key"] for iss in issues}
    for iss in issues:
        _upsert_issue(conn, user_id, iss)

    # Auto-close previously open/acknowledged issues that are no longer detected.
    # Never touch SALARY rows (managed by salary/insights.py) or categories whose check failed.
    excl_cats = sorted(excluded_categories)
    cat_placeholders = ",".join("?" for _ in excl_cats)
    if detected_keys:
        key_placeholders = ",".join("?" for _ in detected_keys)
        conn.execute(
            f"""
            UPDATE data_quality_issues
            SET status = 'RESOLVED',
                resolution_notes = COALESCE(resolution_notes, 'Auto-resolved: no longer detected by scan'),
                updated_at = NOW()
            WHERE user_id = ?
              AND status IN ('OPEN', 'ACKNOWLEDGED')
              AND category NOT IN ({cat_placeholders})
              AND issue_key NOT IN ({key_placeholders})
            """,
            [user_id, *excl_cats, *sorted(detected_keys)],
        )
    else:
        conn.execute(
            f"""
            UPDATE data_quality_issues
            SET status = 'RESOLVED',
                resolution_notes = COALESCE(resolution_notes, 'Auto-resolved: no longer detected by scan'),
                updated_at = NOW()
            WHERE user_id = ?
              AND status IN ('OPEN', 'ACKNOWLEDGED')
              AND category NOT IN ({cat_placeholders})
            """,
            [user_id, *excl_cats],
        )

    return {
        "scanned_count": len(issues),
        "items": list_data_quality_issues(conn, user_id=user_id),
    }


def list_data_quality_issues(
    conn,
    user_id: int,
    status: Optional[str] = None,
    severity: Optional[str] = None,
) -> List[Dict[str, Any]]:
    query = "SELECT * FROM data_quality_issues WHERE user_id = ?"
    params: List[Any] = [user_id]
    if status and status != "All":
        query += " AND status = ?"
        params.append(status.upper())
    if severity and severity != "All":
        query += " AND severity = ?"
        params.append(severity.upper())
    query += " ORDER BY CASE severity WHEN 'HIGH' THEN 1 WHEN 'MEDIUM' THEN 2 ELSE 3 END, id DESC"
    return [dict(r) for r in conn.execute(query, params).fetchall()]


def update_data_quality_issue(
    conn,
    user_id: int,
    issue_id: int,
    status: str,
    resolution_notes: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    norm = status.upper()
    if norm not in VALID_DQ_STATUSES:
        raise ValueError(f"Invalid data-quality status: {status}")
    existing = conn.execute(
        "SELECT id FROM data_quality_issues WHERE id = ? AND user_id = ?",
        (issue_id, user_id),
    ).fetchone()
    if not existing:
        return None
    conn.execute(
        """
        UPDATE data_quality_issues
        SET status = ?, resolution_notes = COALESCE(?, resolution_notes), updated_at = NOW()
        WHERE id = ? AND user_id = ?
        """,
        (norm, resolution_notes, issue_id, user_id),
    )
    row = conn.execute("SELECT * FROM data_quality_issues WHERE id = ?", (issue_id,)).fetchone()
    return dict(row) if row else None


def get_data_completeness_summary(conn, user_id: int) -> Dict[str, Any]:
    """Summarize open data-quality gaps, pending corporate actions, and FX rate availability."""
    rows = conn.execute(
        "SELECT status, category, severity FROM data_quality_issues WHERE user_id = ?",
        (user_id,),
    ).fetchall()

    open_count = 0
    ack_count = 0
    resolved_count = 0
    by_category: Dict[str, int] = {}
    for r in rows:
        st = str(r.get("status") or "OPEN").upper()
        if st == "OPEN":
            open_count += 1
            cat = str(r.get("category") or "OTHER")
            by_category[cat] = by_category.get(cat, 0) + 1
        elif st == "ACKNOWLEDGED":
            ack_count += 1
        elif st == "RESOLVED":
            resolved_count += 1

    pending_ca_row = conn.execute(
        "SELECT COUNT(*) AS cnt FROM corporate_actions WHERE user_id = ? AND status = 'PENDING_APPROVAL'",
        (user_id,),
    ).fetchone()
    pending_ca = int(pending_ca_row["cnt"]) if pending_ca_row else 0

    us_row = conn.execute(
        "SELECT COUNT(*) AS cnt FROM us_stock_lots WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    fx_row = conn.execute("SELECT COUNT(*) AS cnt FROM fx_rates").fetchone()
    missing_fx = bool((us_row and int(us_row["cnt"]) > 0) and (not fx_row or int(fx_row["cnt"]) == 0))

    has_scanned = len(rows) > 0
    if not has_scanned and pending_ca == 0 and not missing_fx:
        status = "NOT_SCANNED"
    elif open_count == 0 and pending_ca == 0 and not missing_fx:
        status = "COMPLETE"
    else:
        status = "ATTENTION_NEEDED"
    return {
        "completeness_status": status,
        "has_scanned": has_scanned,
        "open_issues_count": open_count,
        "acknowledged_issues_count": ack_count,
        "resolved_issues_count": resolved_count,
        "open_by_category": by_category,
        "pending_corporate_actions_count": pending_ca,
        "missing_fx_rates": missing_fx,
    }
