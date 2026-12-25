"""Phase 2A: Corporate Action Master, Approval Workflow, and Derived Reconciliation Layer."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional


VALID_ACTION_TYPES = {
    "SPLIT",
    "BONUS",
    "RIGHTS",
    "MERGER",
    "DEMERGER",
    "SPIN_OFF",
    "BUYBACK",
    "DELISTING",
    "SYMBOL_CHANGE",
    "ISIN_CHANGE",
    "MF_MERGER",
    "DIVIDEND_REINVEST",
}

VALID_STATUSES = {"PENDING_APPROVAL", "APPROVED", "REJECTED"}


def list_corporate_actions(
    conn,
    user_id: int,
    status: Optional[str] = None,
) -> List[Dict[str, Any]]:
    query = "SELECT * FROM corporate_actions WHERE user_id = ?"
    params: List[Any] = [user_id]
    if status and status != "All":
        query += " AND status = ?"
        params.append(status)
    query += " ORDER BY ex_date DESC, id DESC"
    return [dict(r) for r in conn.execute(query, params).fetchall()]


def create_corporate_action(conn, user_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
    action_type = str(payload.get("action_type", "")).upper()
    if action_type not in VALID_ACTION_TYPES:
        raise ValueError(f"Unsupported action_type: {action_type}")
    status = str(payload.get("status", "APPROVED")).upper()
    if status not in VALID_STATUSES:
        raise ValueError(f"Invalid status: {status}")

    cur = conn.execute(
        """
        INSERT INTO corporate_actions (
            user_id, instrument_id, symbol, isin, instrument_name, action_type,
            ex_date, record_date, ratio_numerator, ratio_denominator,
            new_symbol, new_isin, cash_component, status, source, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user_id,
            payload.get("instrument_id"),
            payload.get("symbol"),
            payload.get("isin"),
            payload["instrument_name"],
            action_type,
            payload["ex_date"],
            payload.get("record_date") or None,
            payload.get("ratio_numerator", 1),
            payload.get("ratio_denominator", 1),
            payload.get("new_symbol") or None,
            payload.get("new_isin") or None,
            payload.get("cash_component", 0),
            status,
            payload.get("source", "MANUAL"),
            payload.get("notes") or None,
        ),
    )
    row = conn.execute("SELECT * FROM corporate_actions WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row) if row else {}


def bulk_create_corporate_actions(
    conn,
    user_id: int,
    items: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    created: List[Dict[str, Any]] = []
    for item in items:
        created.append(create_corporate_action(conn, user_id=user_id, payload=item))
    return created


def update_corporate_action_status(
    conn,
    user_id: int,
    action_id: int,
    status: str,
    notes: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    norm_status = status.upper()
    if norm_status not in VALID_STATUSES:
        raise ValueError(f"Invalid status: {status}")
    existing = conn.execute(
        "SELECT id FROM corporate_actions WHERE id = ? AND user_id = ?",
        (action_id, user_id),
    ).fetchone()
    if not existing:
        return None
    if notes is not None:
        conn.execute(
            "UPDATE corporate_actions SET status = ?, notes = ? WHERE id = ? AND user_id = ?",
            (norm_status, notes, action_id, user_id),
        )
    else:
        conn.execute(
            "UPDATE corporate_actions SET status = ? WHERE id = ? AND user_id = ?",
            (norm_status, action_id, user_id),
        )
    row = conn.execute("SELECT * FROM corporate_actions WHERE id = ?", (action_id,)).fetchone()
    return dict(row) if row else None


def apply_actions_to_transactions(
    transactions: List[Dict[str, Any]],
    actions: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Pure calculation: compute corporate-action-adjusted quantity & cost basis without mutating raw transactions."""
    approved = [a for a in actions if a.get("status") == "APPROVED"]
    approved.sort(key=lambda a: str(a.get("ex_date", "")))

    events_by_key: Dict[str, List[Dict[str, Any]]] = {}
    for tx in transactions:
        key = (tx.get("isin") or tx.get("symbol") or tx.get("instrument_name") or "").upper()
        if not key:
            continue
        events_by_key.setdefault(key, []).append(tx)

    results: List[Dict[str, Any]] = []
    for key, txs in sorted(events_by_key.items()):
        sorted_txs = sorted(txs, key=lambda t: str(t.get("execution_date", "")))
        matching_actions = [
            a
            for a in approved
            if (a.get("isin") and a["isin"].upper() == key)
            or (a.get("symbol") and a["symbol"].upper() == key)
            or (a.get("instrument_name", "").upper() == key)
        ]

        raw_qty = Decimal("0")
        adj_qty = Decimal("0")
        cost_basis = Decimal("0")

        # Merge chronological timeline of transactions and corporate actions
        timeline: List[tuple[str, int, Dict[str, Any]]] = []
        for t in sorted_txs:
            timeline.append((str(t.get("execution_date", "")), 0, t))
        for a in matching_actions:
            timeline.append((str(a.get("ex_date", "")), 1, a))
        timeline.sort(key=lambda item: (item[0], item[1]))

        applied_log: List[Dict[str, Any]] = []
        for _, kind, obj in timeline:
            if kind == 0:
                q = Decimal(str(obj.get("quantity") or 0))
                amt = Decimal(str(obj.get("gross_amount") or 0))
                ttype = str(obj.get("transaction_type") or "").upper()
                if ttype == "BUY":
                    raw_qty += q
                    adj_qty += q
                    cost_basis += amt
                elif ttype == "SELL":
                    if adj_qty > 0 and q > 0:
                        sell_ratio = min(Decimal("1"), q / adj_qty)
                        cost_basis -= cost_basis * sell_ratio
                    raw_qty -= q
                    adj_qty -= q
            else:
                atype = str(obj.get("action_type") or "").upper()
                num = Decimal(str(obj.get("ratio_numerator") or 1))
                den = Decimal(str(obj.get("ratio_denominator") or 1))
                if den <= 0:
                    den = Decimal("1")
                before_qty = adj_qty
                if atype in ("SPLIT", "DEMERGER", "SPIN_OFF", "MERGER", "MF_MERGER"):
                    adj_qty = adj_qty * (num / den)
                elif atype == "BONUS":
                    # Bonus ratio num:den (e.g., 1:1 means +1 share per 1 held => factor 1 + num/den)
                    adj_qty = adj_qty * (Decimal("1") + (num / den))
                elif atype == "BUYBACK":
                    adj_qty = max(Decimal("0"), adj_qty - num)
                elif atype == "DIVIDEND_REINVEST":
                    adj_qty += num

                applied_log.append(
                    {
                        "action_id": obj.get("id"),
                        "action_type": atype,
                        "ex_date": str(obj.get("ex_date", "")),
                        "qty_before": float(before_qty.quantize(Decimal("0.000001"))),
                        "qty_after": float(adj_qty.quantize(Decimal("0.000001"))),
                    }
                )

        if matching_actions:
            results.append(
                {
                    "instrument_key": key,
                    "instrument_name": sorted_txs[-1].get("instrument_name", key),
                    "raw_net_qty": float(raw_qty.quantize(Decimal("0.000001"))),
                    "adjusted_net_qty": float(adj_qty.quantize(Decimal("0.000001"))),
                    "adjusted_cost_basis": float(cost_basis.quantize(Decimal("0.01"))),
                    "applied_actions": applied_log,
                }
            )

    return {
        "adjusted_positions": results,
        "summary": {
            "approved_actions_count": len(approved),
            "affected_instruments_count": len(results),
        },
    }


def compute_corporate_action_reconciliation(conn, user_id: int) -> Dict[str, Any]:
    """Compare corporate-action-adjusted quantities against reported holdings without mutating raw data."""
    actions = list_corporate_actions(conn, user_id=user_id)
    txs = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM consolidated_transactions WHERE user_id = ? ORDER BY execution_date ASC, id ASC",
            (user_id,),
        ).fetchall()
    ]
    holdings = [
        dict(r)
        for r in conn.execute(
            """
            SELECT isin, symbol, instrument_name, SUM(quantity) AS total_qty
            FROM consolidated_holdings
            WHERE user_id = ? AND source_system IN ('Groww', 'Paytm_PDF', 'Zerodha')
            GROUP BY isin, symbol, instrument_name
            """,
            (user_id,),
        ).fetchall()
    ]

    reported_by_key: Dict[str, float] = {}
    for h in holdings:
        k = (h.get("isin") or h.get("symbol") or h.get("instrument_name") or "").upper()
        if k:
            reported_by_key[k] = reported_by_key.get(k, 0.0) + float(h.get("total_qty") or 0)

    calc = apply_actions_to_transactions(txs, actions)
    matched = 0
    variances = 0
    for pos in calc["adjusted_positions"]:
        rep = reported_by_key.get(pos["instrument_key"], 0.0)
        diff = round(rep - pos["adjusted_net_qty"], 6)
        pos["reported_qty"] = round(rep, 6)
        pos["variance"] = diff
        if abs(diff) <= 0.01:
            pos["reconciliation_status"] = "MATCHED"
            matched += 1
        else:
            pos["reconciliation_status"] = "VARIANCE"
            variances += 1

    calc["summary"]["matched_count"] = matched
    calc["summary"]["variance_count"] = variances
    return calc
