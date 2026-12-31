"""Unified FIFO lot & realized capital-gains engine with approved corporate actions.

Single source of truth used by Indian capital gains, US realized gains, and
holding-horizon / tax-harvesting calculations so splits and bonuses flow consistently
across every page without mutating raw transactions.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.foundation import is_executed_order_status


@dataclass
class FifoLot:
    qty: Decimal
    unit_cost: Decimal
    buy_date: str
    fmv_2018_01_31: Optional[Decimal] = None
    is_bonus: bool = False
    share_source: Optional[str] = None
    fmv_at_purchase: Optional[Decimal] = None
    raw_tx: Optional[Dict[str, Any]] = None


@dataclass
class RealizedFifoEvent:
    key: Any
    buy_date: str
    sell_date: str
    qty: Decimal
    buy_unit_cost: Decimal
    sell_unit_price: Decimal
    fmv_2018_01_31: Optional[Decimal]
    is_bonus: bool
    share_source: Optional[str]
    fmv_at_purchase: Optional[Decimal]
    sell_tx: Dict[str, Any]


@dataclass
class UnmatchedFifoSell:
    key: Any
    sell_date: str
    unmatched_qty: Decimal
    sell_unit_price: Decimal
    sell_tx: Dict[str, Any]


def _action_matches_key(action: Dict[str, Any], tx_sample: Dict[str, Any], key: Any) -> bool:
    key_str = (key[-1] if isinstance(key, tuple) else key)
    key_u = str(key_str or "").strip().upper()
    tx_isin = str(tx_sample.get("isin") or "").strip().upper()
    tx_sym = str(tx_sample.get("symbol") or "").strip().upper()
    tx_name = str(tx_sample.get("instrument_name") or "").strip().upper()

    a_isin = str(action.get("isin") or "").strip().upper()
    a_sym = str(action.get("symbol") or "").strip().upper()
    a_name = str(action.get("instrument_name") or "").strip().upper()

    if a_isin and (a_isin == tx_isin or a_isin == key_u):
        return True
    if a_sym and (a_sym == tx_sym or a_sym == key_u):
        return True
    if a_name and (a_name == tx_name or a_name == key_u):
        return True
    return False


def _apply_action_to_queue(q: deque, action: Dict[str, Any], ex_date: str) -> None:
    atype = str(action.get("action_type") or "").strip().upper()
    num = Decimal(str(action.get("ratio_numerator") or 1))
    den = Decimal(str(action.get("ratio_denominator") or 1))
    if den <= 0:
        den = Decimal("1")

    if atype in ("SPLIT", "DEMERGER", "SPIN_OFF", "MERGER", "MF_MERGER"):
        factor = num / den
        if factor <= 0:
            return
        for lot in q:
            lot.qty = lot.qty * factor
            lot.unit_cost = lot.unit_cost / factor
            if lot.fmv_2018_01_31 is not None:
                lot.fmv_2018_01_31 = lot.fmv_2018_01_31 / factor
    elif atype == "BONUS":
        ratio = num / den
        if ratio <= 0:
            return
        bonus_qty = sum((lot.qty * ratio for lot in q), Decimal("0"))
        if bonus_qty > 0:
            # Per Indian tax law: bonus shares have NIL cost and holding period starts on allotment/ex-date
            q.append(
                FifoLot(
                    qty=bonus_qty,
                    unit_cost=Decimal("0"),
                    buy_date=ex_date,
                    is_bonus=True,
                )
            )
    elif atype == "DIVIDEND_REINVEST":
        if num > 0:
            q.append(
                FifoLot(
                    qty=num,
                    unit_cost=Decimal("0"),
                    buy_date=ex_date,
                )
            )
    elif atype == "BUYBACK":
        rem = num
        while rem > 0 and q:
            head = q[0]
            if head.qty <= rem:
                rem -= head.qty
                q.popleft()
            else:
                head.qty -= rem
                rem = Decimal("0")


def run_fifo_with_corporate_actions(
    transactions: List[Dict[str, Any]],
    corporate_actions: Optional[List[Dict[str, Any]]],
    key_fn: Callable[[Dict[str, Any]], Any],
    unit_cost_fn: Optional[Callable[[Dict[str, Any], Decimal, Decimal], Decimal]] = None,
) -> Tuple[Dict[Any, deque], List[RealizedFifoEvent], List[UnmatchedFifoSell]]:
    """Run FIFO matching across executed BUY/SELL rows with APPROVED corporate actions applied.

    Returns (remaining_lots_by_key, realized_events, unmatched_sells).
    Ex-date corporate actions are applied before same-day trades (market convention).
    """
    approved_actions = [
        a for a in (corporate_actions or []) if str(a.get("status") or "").upper() == "APPROVED"
    ]

    grouped_txs: Dict[Any, List[Dict[str, Any]]] = {}
    for tx in transactions:
        if not is_executed_order_status(tx.get("order_status")):
            continue
        key = key_fn(tx)
        if not key:
            continue
        grouped_txs.setdefault(key, []).append(tx)

    remaining_by_key: Dict[Any, deque] = {}
    realized_events: List[RealizedFifoEvent] = []
    unmatched_sells: List[UnmatchedFifoSell] = []

    for key, txs in grouped_txs.items():
        # Match approved actions to this instrument group
        sample = txs[0]
        matching_actions = [
            a for a in approved_actions if _action_matches_key(a, sample, key)
        ]

        # Timeline ordering: (iso_date, kind, tie_break_id, obj); 0=corporate_action, 1=tx
        timeline: List[Tuple[str, int, int, Dict[str, Any]]] = []
        for idx, a in enumerate(matching_actions):
            timeline.append((str(a.get("ex_date") or "")[:10], 0, idx, a))
        for idx, t in enumerate(txs):
            tx_id = int(t.get("id") or idx)
            timeline.append((str(t.get("execution_date") or "")[:10], 1, tx_id, t))
        timeline.sort(key=lambda item: (item[0], item[1], item[2]))

        q: deque = deque()
        for ev_date, kind, _, obj in timeline:
            if kind == 0:
                if q:
                    _apply_action_to_queue(q, obj, ev_date)
                continue

            qty = Decimal(str(obj.get("quantity") or 0))
            if qty <= 0:
                continue
            amt = Decimal(str(obj.get("gross_amount") or 0))
            tt = str(obj.get("transaction_type") or "").upper()

            if tt == "BUY":
                raw_unit = (amt / qty) if amt > 0 else Decimal(str(obj.get("unit_price") or 0))
                unit_cost = unit_cost_fn(obj, qty, amt) if unit_cost_fn else raw_unit
                fmv_2018_raw = obj.get("fmv_2018_01_31")
                fmv_2018 = Decimal(str(fmv_2018_raw)) if fmv_2018_raw not in (None, "") else None
                fmv_acq_raw = obj.get("fmv_at_purchase")
                fmv_acq = Decimal(str(fmv_acq_raw)) if fmv_acq_raw not in (None, "") else None
                q.append(
                    FifoLot(
                        qty=qty,
                        unit_cost=unit_cost,
                        buy_date=ev_date,
                        fmv_2018_01_31=fmv_2018,
                        share_source=obj.get("share_source"),
                        fmv_at_purchase=fmv_acq,
                        raw_tx=obj,
                    )
                )
            elif tt == "SELL":
                sell_price = (amt / qty) if amt > 0 else Decimal(str(obj.get("unit_price") or 0))
                rem = qty
                while rem > Decimal("0.000001") and q:
                    lot = q[0]
                    take = min(rem, lot.qty)
                    realized_events.append(
                        RealizedFifoEvent(
                            key=key,
                            buy_date=lot.buy_date,
                            sell_date=ev_date,
                            qty=take,
                            buy_unit_cost=lot.unit_cost,
                            sell_unit_price=sell_price,
                            fmv_2018_01_31=lot.fmv_2018_01_31,
                            is_bonus=lot.is_bonus,
                            share_source=lot.share_source,
                            fmv_at_purchase=lot.fmv_at_purchase,
                            sell_tx=obj,
                        )
                    )
                    lot.qty -= take
                    rem -= take
                    if lot.qty <= Decimal("0.000001"):
                        q.popleft()

                if rem > Decimal("0.0001"):
                    unmatched_sells.append(
                        UnmatchedFifoSell(
                            key=key,
                            sell_date=ev_date,
                            unmatched_qty=rem,
                            sell_unit_price=sell_price,
                            sell_tx=obj,
                        )
                    )

        remaining_by_key[key] = q

    return remaining_by_key, realized_events, unmatched_sells


def load_approved_corporate_actions(conn, user_id: int) -> List[Dict[str, Any]]:
    """Load APPROVED corporate actions for a user (empty list if table not present)."""
    try:
        rows = conn.execute(
            """
            SELECT * FROM corporate_actions
            WHERE user_id = ? AND status = 'APPROVED'
            ORDER BY ex_date ASC, id ASC
            """,
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    except Exception:
        return []
