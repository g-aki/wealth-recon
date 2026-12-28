from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.db import get_connection
from app.foundation import (
    get_consolidated_summary,
    list_historical_prices,
    list_instruments,
    load_current_holdings,
    resolve_user_ids,
    sync_instruments_from_holdings,
    upsert_historical_prices,
)

router = APIRouter()


@router.get("/api/dashboard/summary")
def dashboard_summary(user_id: int = Query(default=1)):
    conn = get_connection()
    try:
        holdings, using_cdsl_cas_fallback, cdsl_cas_as_of_date = load_current_holdings(conn, user_id)
        tx_counts_by_source = {
            r["source_system"]: r["cnt"]
            for r in conn.execute(
                "SELECT source_system, COUNT(*) AS cnt FROM consolidated_transactions WHERE user_id = ? AND market = 'IN' GROUP BY source_system",
                (user_id,),
            ).fetchall()
        }
        groww_tx_count = tx_counts_by_source.get("Groww", 0)
        paytm_tx_count = (
            tx_counts_by_source.get("Paytm_PDF", 0)
            + tx_counts_by_source.get("Paytm_EQ", 0)
            + tx_counts_by_source.get("Paytm_ATS", 0)
        )
        cams_tx_count = tx_counts_by_source.get("CAMS_PDF", 0) + tx_counts_by_source.get("CAMS_XLS", 0)
        zerodha_tx_count = tx_counts_by_source.get("Zerodha", 0)
        total_tx_all_sources = sum(tx_counts_by_source.values())

        groww_direct_invested = Decimal("0")
        paytm_external_invested = Decimal("0")
        paytm_stocks_invested = Decimal("0")
        zerodha_invested = Decimal("0")
        groww_direct_count = 0
        paytm_external_count = 0
        paytm_stocks_value = Decimal("0")
        paytm_stocks_count = 0
        zerodha_value = Decimal("0")
        zerodha_count = 0

        groww_cash_row = conn.execute(
            "SELECT balance FROM broker_fund_ledger WHERE user_id = ? AND source_platform = 'Groww' ORDER BY transaction_date DESC, id ASC LIMIT 1",
            (user_id,),
        ).fetchone()
        paytm_cash_row = conn.execute(
            "SELECT balance FROM broker_fund_ledger WHERE user_id = ? AND source_platform = 'Paytm Money' ORDER BY transaction_date DESC, id DESC LIMIT 1",
            (user_id,),
        ).fetchone()
        groww_cash_balance = float(Decimal(groww_cash_row["balance"])) if groww_cash_row else 0.0
        paytm_cash_balance = float(Decimal(paytm_cash_row["balance"])) if paytm_cash_row else 0.0

        files = conn.execute(
            "SELECT id, filename, statement_type, file_hash, rows_parsed, imported_at FROM source_files WHERE user_id = ? ORDER BY id",
            (user_id,),
        ).fetchall()

        total_invested = Decimal("0")
        total_current = Decimal("0")
        total_pnl = Decimal("0")
        by_asset_class = {}

        for h in holdings:
            inv = Decimal(h["invested_value"])
            cur = Decimal(h["current_value"])
            pnl = Decimal(h["unrealized_pnl"])
            total_invested += inv
            total_current += cur
            total_pnl += pnl

            if h["source_system"] == "Zerodha":
                zerodha_invested += inv
                zerodha_value += cur
                zerodha_count += 1
            elif h["source_system"] == "Paytm_PDF":
                if h["asset_class"] == "Mutual Fund":
                    paytm_external_invested += inv
                    paytm_external_count += 1
                else:
                    paytm_stocks_invested += inv
                    paytm_stocks_value += cur
                    paytm_stocks_count += 1
            elif h["source_system"] == "CDSL_CAS":
                pass
            elif h["source_platform"] == "External":
                paytm_external_invested += inv
                paytm_external_count += 1
            else:
                groww_direct_invested += inv
                groww_direct_count += 1

            ac = h["asset_class"]
            if ac not in by_asset_class:
                by_asset_class[ac] = {
                    "asset_class": ac,
                    "count": 0,
                    "invested_value": Decimal("0"),
                    "current_value": Decimal("0"),
                    "unrealized_pnl": Decimal("0"),
                }
            by_asset_class[ac]["count"] += 1
            by_asset_class[ac]["invested_value"] += inv
            by_asset_class[ac]["current_value"] += cur
            by_asset_class[ac]["unrealized_pnl"] += pnl

        pnl_pct = (
            (total_pnl / total_invested * Decimal("100")).quantize(Decimal("0.01"))
            if total_invested > 0
            else Decimal("0.00")
        )

        breakdown = []
        for ac, data in sorted(by_asset_class.items(), key=lambda x: x[1]["current_value"], reverse=True):
            inv = data["invested_value"]
            cur = data["current_value"]
            pnl = data["unrealized_pnl"]
            ac_pnl_pct = (pnl / inv * Decimal("100")).quantize(Decimal("0.01")) if inv > 0 else Decimal("0.00")
            alloc_pct = (
                (cur / total_current * Decimal("100")).quantize(Decimal("0.01"))
                if total_current > 0
                else Decimal("0.00")
            )
            breakdown.append(
                {
                    "asset_class": ac,
                    "holdings_count": data["count"],
                    "invested_value": float(inv.quantize(Decimal("0.01"))),
                    "current_value": float(cur.quantize(Decimal("0.01"))),
                    "unrealized_pnl": float(pnl.quantize(Decimal("0.01"))),
                    "pnl_pct": float(ac_pnl_pct),
                    "allocation_pct": float(alloc_pct),
                }
            )

        return {
            "kpis": {
                "total_invested": float(total_invested.quantize(Decimal("0.01"))),
                "groww_direct_invested": float(groww_direct_invested.quantize(Decimal("0.01"))),
                "paytm_external_invested": float(paytm_external_invested.quantize(Decimal("0.01"))),
                "paytm_stocks_invested": float(paytm_stocks_invested.quantize(Decimal("0.01"))),
                "zerodha_invested": float(zerodha_invested.quantize(Decimal("0.01"))),
                "zerodha_value": float(zerodha_value.quantize(Decimal("0.01"))),
                "zerodha_count": zerodha_count,
                "zerodha_tx_count": zerodha_tx_count,
                "groww_direct_count": groww_direct_count,
                "paytm_external_count": paytm_external_count,
                "current_value": float(total_current.quantize(Decimal("0.01"))),
                "paytm_stocks_value": float(paytm_stocks_value.quantize(Decimal("0.01"))),
                "paytm_stocks_count": paytm_stocks_count,
                "groww_cash_balance": groww_cash_balance,
                "paytm_cash_balance": paytm_cash_balance,
                "unrealized_pnl": float(total_pnl.quantize(Decimal("0.01"))),
                "pnl_pct": float(pnl_pct),
                "holdings_count": len(holdings),
                "transactions_count": groww_tx_count,
                "paytm_tx_count": paytm_tx_count,
                "cams_tx_count": cams_tx_count,
                "total_tx_all_sources": total_tx_all_sources,
                "using_cdsl_cas_fallback": using_cdsl_cas_fallback,
                "cdsl_cas_as_of_date": cdsl_cas_as_of_date,
            },
            "asset_allocation": breakdown,
            "source_files": [dict(f) for f in files],
        }
    finally:
        conn.close()


@router.get("/api/holdings")
def list_holdings(
    user_id: int = Query(default=1),
    user_ids: Optional[str] = Query(default=None),
    asset_class: Optional[str] = Query(default=None),
    source_system: Optional[str] = Query(default="Groww"),
    search: Optional[str] = Query(default=None),
    deduplicated: bool = Query(default=False),
):
    conn = get_connection()
    try:
        try:
            target_ids = resolve_user_ids(conn, user_id=user_id, user_ids=user_ids)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

        # Compute canonical deduplicated holding IDs from the single backend helper so raw
        # broker/RTA/CAS views retain every row while Overview/All-Brokers stay deduplicated.
        current_rows: list[dict] = []
        current_ids: set[int] = set()
        for uid in target_ids:
            u_rows, _, _ = load_current_holdings(conn, uid)
            for r in u_rows:
                item = dict(r)
                item["is_current_holding"] = True
                current_rows.append(item)
                if item.get("id") is not None:
                    current_ids.add(int(item["id"]))

        if deduplicated:
            filtered = current_rows
            if source_system and source_system != "All":
                filtered = [r for r in filtered if r.get("source_system") == source_system]
            if asset_class and asset_class != "All":
                filtered = [r for r in filtered if r.get("asset_class") == asset_class]
            if search:
                term = search.lower()
                filtered = [
                    r
                    for r in filtered
                    if term in str(r.get("instrument_name") or "").lower()
                    or term in str(r.get("isin") or "").lower()
                    or term in str(r.get("folio_no") or "").lower()
                ]
            filtered.sort(key=lambda r: Decimal(str(r.get("current_value") or 0)), reverse=True)
            return {"items": filtered}

        placeholders = ",".join("?" for _ in target_ids)
        query = f"SELECT * FROM consolidated_holdings WHERE user_id IN ({placeholders}) AND market = 'IN'"
        params: list = list(target_ids)
        if source_system and source_system != "All":
            query += " AND source_system = ?"
            params.append(source_system)
        if asset_class and asset_class != "All":
            query += " AND asset_class = ?"
            params.append(asset_class)
        if search:
            query += " AND (LOWER(instrument_name) LIKE ? OR LOWER(COALESCE(isin, '')) LIKE ? OR LOWER(COALESCE(folio_no, '')) LIKE ?)"
            term = f"%{search.lower()}%"
            params.extend([term, term, term])
        query += " ORDER BY current_value DESC"
        rows = conn.execute(query, params).fetchall()
        items = []
        for r in rows:
            item = dict(r)
            item["is_current_holding"] = item.get("id") is not None and int(item["id"]) in current_ids
            items.append(item)
        return {"items": items}
    finally:
        conn.close()


@router.get("/api/transactions")
def list_transactions(
    user_id: int = Query(default=1),
    user_ids: Optional[str] = Query(default=None),
    asset_class: Optional[str] = Query(default=None),
    source_system: Optional[str] = Query(default="Groww"),
    transaction_type: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
):
    conn = get_connection()
    try:
        try:
            target_ids = resolve_user_ids(conn, user_id=user_id, user_ids=user_ids)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        placeholders = ",".join("?" for _ in target_ids)
        query = f"SELECT * FROM consolidated_transactions WHERE user_id IN ({placeholders}) AND market = 'IN'"
        params: list = list(target_ids)
        if source_system and source_system != "All":
            query += " AND source_system = ?"
            params.append(source_system)
        if asset_class and asset_class != "All":
            query += " AND asset_class = ?"
            params.append(asset_class)
        if transaction_type and transaction_type != "All":
            query += " AND transaction_type = ?"
            params.append(transaction_type)
        if search:
            query += " AND (LOWER(instrument_name) LIKE ? OR LOWER(COALESCE(isin, '')) LIKE ? OR LOWER(COALESCE(symbol, '')) LIKE ?)"
            term = f"%{search.lower()}%"
            params.extend([term, term, term])
        query += " ORDER BY execution_date DESC, id DESC"
        rows = conn.execute(query, params).fetchall()
        return {"items": [dict(r) for r in rows]}
    finally:
        conn.close()


@router.get("/api/fund-ledger")
def get_fund_ledger(
    user_id: int = Query(default=1),
    source_platform: Optional[str] = Query(default=None),
    segment_type: Optional[str] = Query(default=None),
):
    conn = get_connection()
    try:
        base_query = "SELECT * FROM broker_fund_ledger WHERE user_id = ?"
        base_params: list = [user_id]
        if source_platform and source_platform != "All":
            base_query += " AND source_platform = ?"
            base_params.append(source_platform)
        all_rows = conn.execute(base_query + " ORDER BY transaction_date DESC, id ASC", base_params).fetchall()

        total_deposits = Decimal("0")
        total_withdrawals = Decimal("0")
        total_settlement_debits = Decimal("0")
        total_settlement_credits = Decimal("0")

        for r in all_rows:
            seg = (r["segment_type"] or "").upper()
            deb = Decimal(r["debit"])
            crd = Decimal(r["credit"])
            if "UPI" in seg or "DEPOSIT" in seg:
                total_deposits += crd
            elif "PAYOUT" in seg or "WITHDRAW" in seg:
                total_withdrawals += deb
            elif "SETTLEMENT" in seg:
                total_settlement_debits += deb
                total_settlement_credits += crd

        latest_balance = Decimal(all_rows[0]["balance"]) if all_rows else Decimal("0")

        query = base_query
        params = list(base_params)
        if segment_type and segment_type != "All":
            query += " AND segment_type = ?"
            params.append(segment_type)
        query += " ORDER BY transaction_date DESC, id ASC"
        filtered = [dict(r) for r in conn.execute(query, params).fetchall()]

        return {
            "summary": {
                "total_deposits": float(total_deposits.quantize(Decimal("0.01"))),
                "total_withdrawals": float(total_withdrawals.quantize(Decimal("0.01"))),
                "total_settlement_debits": float(total_settlement_debits.quantize(Decimal("0.01"))),
                "total_settlement_credits": float(total_settlement_credits.quantize(Decimal("0.01"))),
                "latest_balance": float(latest_balance.quantize(Decimal("0.01"))),
                "entries_count": len(all_rows),
            },
            "items": filtered,
        }
    finally:
        conn.close()


class HistoricalPriceItem(BaseModel):
    instrument_id: int
    price_date: str
    close_price: float
    currency: str = "INR"
    source: str = "MANUAL"


class HistoricalPriceUpsertRequest(BaseModel):
    prices: List[HistoricalPriceItem]


@router.get("/api/instruments")
def get_instruments(
    search: Optional[str] = Query(default=None),
    asset_class: Optional[str] = Query(default=None),
    market: Optional[str] = Query(default=None),
):
    conn = get_connection()
    try:
        items = list_instruments(conn, search=search, asset_class=asset_class, market=market)
        return {"items": items}
    finally:
        conn.close()


@router.post("/api/instruments/sync")
def sync_instruments(
    user_id: int = Query(default=1),
    user_ids: Optional[str] = Query(default="all"),
):
    conn = get_connection()
    try:
        try:
            target_ids = resolve_user_ids(conn, user_id=user_id, user_ids=user_ids)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        upserted = sync_instruments_from_holdings(conn, target_ids)
        conn.commit()
        return {"synced": upserted, "user_ids": target_ids}
    finally:
        conn.close()


@router.get("/api/instruments/{instrument_id}/prices")
def get_instrument_prices(instrument_id: int):
    conn = get_connection()
    try:
        items = list_historical_prices(conn, instrument_id=instrument_id)
        return {"items": items}
    finally:
        conn.close()


@router.post("/api/prices")
def upsert_prices(req: HistoricalPriceUpsertRequest):
    conn = get_connection()
    try:
        count = upsert_historical_prices(conn, [p.model_dump() for p in req.prices])
        conn.commit()
        return {"upserted": count}
    finally:
        conn.close()


@router.get("/api/portfolio/consolidated")
def consolidated_portfolio(
    user_id: int = Query(default=1),
    user_ids: Optional[str] = Query(default="all"),
):
    conn = get_connection()
    try:
        try:
            target_ids = resolve_user_ids(conn, user_id=user_id, user_ids=user_ids)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return get_consolidated_summary(conn, target_ids)
    finally:
        conn.close()
