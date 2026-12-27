"""Phase 2B: Unified Anomaly & Data-Quality Detection Engine."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from app.analytics import get_cashflow_reconciliation, get_epf_summary
from app.compare import get_statement_timeline_coverage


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
                WHEN data_quality_issues.status = 'ACKNOWLEDGED' THEN 'ACKNOWLEDGED'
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
    try:
        tl = get_statement_timeline_coverage(user_id=user_id)
        for gap in tl.get("missing_gaps", []):
            issues.append(
                {
                    "issue_key": f"DQ_TIMELINE_GAP:{gap.get('source')}:{gap.get('period')}",
                    "rule_id": "DQ_TIMELINE_GAP",
                    "severity": "MEDIUM",
                    "category": "TIMELINE",
                    "title": f"Missing statement period: {gap.get('source')} ({gap.get('period')})",
                    "description": str(gap.get("reason") or "Missing statement coverage detected."),
                    "affected_entity": "source_files",
                    "affected_id": str(gap.get("source")),
                    "supporting_evidence": gap,
                    "suggested_resolution": "Upload the missing statement period for complete FIFO & cashflow coverage.",
                }
            )
    except Exception:
        pass

    # 5. Reuse 3-way cashflow unmatched bank transfers
    try:
        cf = get_cashflow_reconciliation(user_id=user_id)
        for item in cf.get("items", []):
            if item.get("status") == "UNMATCHED":
                issues.append(
                    {
                        "issue_key": f"DQ_UNMATCHED_CF:{item.get('bank_tx_id') or item.get('date')}:{item.get('amount')}",
                        "rule_id": "DQ_UNMATCHED_BANK_CASHFLOW",
                        "severity": "LOW",
                        "category": "CASHFLOW",
                        "title": f"Unmatched bank transfer ({item.get('platform', 'Broker')})",
                        "description": f"Bank transfer of {item.get('amount')} on {item.get('date')} has no matching broker ledger/holding entry.",
                        "affected_entity": "bank_transactions",
                        "affected_id": str(item.get("bank_tx_id") or item.get("date")),
                        "supporting_evidence": item,
                        "suggested_resolution": "Upload the corresponding broker fund ledger or mark as non-investment transfer.",
                    }
                )
    except Exception:
        pass

    # 6. Reuse EPF missing FYs
    try:
        epf = get_epf_summary(user_id=user_id)
        for fy in epf.get("missing_fys", []):
            issues.append(
                {
                    "issue_key": f"DQ_EPF_MISSING_FY:{fy}",
                    "rule_id": "DQ_EPF_MISSING_FY",
                    "severity": "MEDIUM",
                    "category": "EPF",
                    "title": f"Missing EPF passbook FY: {fy}",
                    "description": f"EPF passbook coverage is missing financial year {fy}.",
                    "affected_entity": "epf_passbook_entries",
                    "affected_id": str(fy),
                    "supporting_evidence": {"financial_year": fy},
                    "suggested_resolution": "Download and upload the EPF passbook for this financial year.",
                }
            )
    except Exception:
        pass

    for iss in issues:
        _upsert_issue(conn, user_id, iss)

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
        "SELECT COUNT(*) AS cnt FROM corporate_actions WHERE user_id = ? AND status = 'PENDING'",
        (user_id,),
    ).fetchone()
    pending_ca = int(pending_ca_row["cnt"]) if pending_ca_row else 0

    us_row = conn.execute(
        "SELECT COUNT(*) AS cnt FROM us_stock_lots WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    fx_row = conn.execute("SELECT COUNT(*) AS cnt FROM fx_rates").fetchone()
    missing_fx = bool((us_row and int(us_row["cnt"]) > 0) and (not fx_row or int(fx_row["cnt"]) == 0))

    status = "COMPLETE" if (open_count == 0 and pending_ca == 0 and not missing_fx) else "ATTENTION_NEEDED"
    return {
        "completeness_status": status,
        "open_issues_count": open_count,
        "acknowledged_issues_count": ack_count,
        "resolved_issues_count": resolved_count,
        "open_by_category": by_category,
        "pending_corporate_actions_count": pending_ca,
        "missing_fx_rates": missing_fx,
    }
