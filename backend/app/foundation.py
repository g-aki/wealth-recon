"""Phase 1 Foundation: Canonical instruments, historical prices, snapshots, and multi-user consolidation."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from app.analytics import get_epf_summary


def resolve_user_ids(conn, user_id: int = 1, user_ids: Optional[str] = None) -> List[int]:
    """Resolve either single user_id (default) or comma-separated / 'all' user_ids."""
    if not user_ids or not user_ids.strip():
        return [user_id]
    raw = user_ids.strip()
    if raw.lower() == "all":
        rows = conn.execute("SELECT id FROM users ORDER BY id ASC").fetchall()
        return [int(r["id"]) for r in rows] or [user_id]
    parsed: List[int] = []
    for part in raw.split(","):
        p = part.strip()
        if not p:
            continue
        if not p.isdigit():
            raise ValueError(f"Invalid user_ids entry: '{p}'")
        uid = int(p)
        if uid not in parsed:
            parsed.append(uid)
    return parsed or [user_id]


def _make_canonical_key(
    isin: Optional[str],
    symbol: Optional[str],
    instrument_name: str,
    market: str,
) -> str:
    if isin and isin.strip():
        return f"ISIN:{isin.strip().upper()}"
    if symbol and symbol.strip():
        return f"{market.upper()}:SYM:{symbol.strip().upper()}"
    norm = re.sub(r"[^A-Z0-9]+", "_", instrument_name.upper()).strip("_")
    return f"{market.upper()}:NAME:{norm[:80]}"


def sync_instruments_from_holdings(conn, user_ids: Optional[List[int]] = None) -> int:
    """Idempotently populate instrument_master from consolidated_holdings and us_stock_lots."""
    where_clause = ""
    params: List[Any] = []
    if user_ids:
        placeholders = ",".join("?" for _ in user_ids)
        where_clause = f"WHERE user_id IN ({placeholders})"
        params = list(user_ids)

    ch_rows = conn.execute(
        f"""
        SELECT DISTINCT instrument_name, isin, symbol, asset_class, category, sub_category, market, currency
        FROM consolidated_holdings
        {where_clause}
        """,
        params,
    ).fetchall()

    us_rows = conn.execute(
        f"""
        SELECT DISTINCT instrument_name, symbol, asset_class, currency
        FROM us_stock_lots
        {where_clause}
        """,
        params,
    ).fetchall()

    upserted = 0
    for r in ch_rows:
        market = (r.get("market") or "IN").upper()
        key = _make_canonical_key(r.get("isin"), r.get("symbol"), r["instrument_name"], market)
        conn._conn.cursor().execute(
            """
            INSERT INTO instrument_master (
                canonical_key, instrument_name, isin, symbol, asset_class, category, sub_category, market, currency
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (canonical_key) DO UPDATE SET
                instrument_name = COALESCE(NULLIF(EXCLUDED.instrument_name, ''), instrument_master.instrument_name),
                isin = COALESCE(instrument_master.isin, EXCLUDED.isin),
                symbol = COALESCE(instrument_master.symbol, EXCLUDED.symbol),
                category = COALESCE(instrument_master.category, EXCLUDED.category),
                sub_category = COALESCE(instrument_master.sub_category, EXCLUDED.sub_category),
                updated_at = NOW()
            """,
            (
                key,
                r["instrument_name"],
                r.get("isin"),
                r.get("symbol"),
                r["asset_class"],
                r.get("category"),
                r.get("sub_category"),
                market,
                r.get("currency") or "INR",
            ),
        )
        upserted += 1

    for r in us_rows:
        key = _make_canonical_key(None, r.get("symbol"), r["instrument_name"], "US")
        conn._conn.cursor().execute(
            """
            INSERT INTO instrument_master (
                canonical_key, instrument_name, symbol, asset_class, market, currency
            ) VALUES (%s, %s, %s, %s, 'US', %s)
            ON CONFLICT (canonical_key) DO UPDATE SET
                instrument_name = COALESCE(NULLIF(EXCLUDED.instrument_name, ''), instrument_master.instrument_name),
                updated_at = NOW()
            """,
            (
                key,
                r["instrument_name"],
                r.get("symbol"),
                r["asset_class"],
                r.get("currency") or "USD",
            ),
        )
        upserted += 1

    return upserted


def list_instruments(
    conn,
    search: Optional[str] = None,
    asset_class: Optional[str] = None,
    market: Optional[str] = None,
) -> List[Dict[str, Any]]:
    clauses: List[str] = []
    params: List[Any] = []
    if search and search.strip():
        like = f"%{search.strip()}%"
        clauses.append("(instrument_name ILIKE ? OR COALESCE(isin, '') ILIKE ? OR COALESCE(symbol, '') ILIKE ?)")
        params.extend([like, like, like])
    if asset_class and asset_class != "All":
        clauses.append("asset_class = ?")
        params.append(asset_class)
    if market and market != "All":
        clauses.append("market = ?")
        params.append(market.upper())

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"""
        SELECT id, canonical_key, instrument_name, isin, symbol, amfi_code,
               asset_class, category, sub_category, market, currency, created_at, updated_at
        FROM instrument_master
        {where_sql}
        ORDER BY market ASC, asset_class ASC, instrument_name ASC
        """,
        params,
    ).fetchall()
    return [dict(r) for r in rows]


def upsert_historical_prices(conn, items: List[Dict[str, Any]]) -> int:
    count = 0
    for item in items:
        conn._conn.cursor().execute(
            """
            INSERT INTO historical_prices (instrument_id, price_date, close_price, currency, source)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (instrument_id, price_date, source) DO UPDATE SET
                close_price = EXCLUDED.close_price,
                currency = EXCLUDED.currency
            """,
            (
                int(item["instrument_id"]),
                item["price_date"],
                item["close_price"],
                item.get("currency", "INR"),
                item.get("source", "MANUAL"),
            ),
        )
        count += 1
    return count


def list_historical_prices(conn, instrument_id: int) -> List[Dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT id, instrument_id, price_date, close_price, currency, source, created_at
        FROM historical_prices
        WHERE instrument_id = ?
        ORDER BY price_date DESC
        """,
        (instrument_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def get_consolidated_summary(conn, target_user_ids: List[int]) -> Dict[str, Any]:
    """Compute a consolidated multi-user wealth rollup across India INR, US USD, and EPF."""
    placeholders = ",".join("?" for _ in target_user_ids)
    users = conn.execute(
        f"SELECT id, name, slug FROM users WHERE id IN ({placeholders}) ORDER BY id ASC",
        target_user_ids,
    ).fetchall()

    fx_row = conn.execute(
        "SELECT tt_buy, rate_date FROM fx_rates WHERE currency = 'USD' ORDER BY rate_date DESC LIMIT 1"
    ).fetchone()
    usd_inr_rate = float(fx_row["tt_buy"]) if fx_row else 85.0
    fx_date = fx_row["rate_date"] if fx_row else None

    per_user: List[Dict[str, Any]] = []
    total_in_invested = 0.0
    total_in_current = 0.0
    total_us_cost_usd = 0.0
    total_us_value_usd = 0.0
    total_epf_corpus = 0.0

    for u in users:
        uid = int(u["id"])
        in_row = conn.execute(
            """
            SELECT COALESCE(SUM(invested_value), 0) AS inv,
                   COALESCE(SUM(current_value), 0) AS cur,
                   COUNT(*) AS cnt
            FROM consolidated_holdings
            WHERE user_id = ?
              AND market = 'IN'
              AND (
                source_system IN ('Groww', 'Zerodha')
                OR (source_system = 'Paytm_PDF' AND asset_class IN ('Equity', 'ETF'))
              )
            """,
            (uid,),
        ).fetchone()
        if not in_row or int(in_row["cnt"] or 0) == 0:
            latest_cdsl = conn.execute(
                """
                SELECT MAX(as_of_date) AS latest_dt
                FROM consolidated_holdings
                WHERE user_id = ? AND market = 'IN' AND source_system = 'CDSL_CAS' AND as_of_date IS NOT NULL
                """,
                (uid,),
            ).fetchone()
            latest_dt = latest_cdsl["latest_dt"] if latest_cdsl and latest_cdsl["latest_dt"] else None
            if latest_dt:
                in_row = conn.execute(
                    """
                    SELECT COALESCE(SUM(invested_value), 0) AS inv,
                           COALESCE(SUM(current_value), 0) AS cur
                    FROM consolidated_holdings
                    WHERE user_id = ? AND market = 'IN' AND source_system = 'CDSL_CAS' AND as_of_date = ?
                    """,
                    (uid, latest_dt),
                ).fetchone()
            else:
                in_row = conn.execute(
                    """
                    SELECT COALESCE(SUM(invested_value), 0) AS inv,
                           COALESCE(SUM(current_value), 0) AS cur
                    FROM consolidated_holdings
                    WHERE user_id = ? AND market = 'IN' AND source_system = 'CDSL_CAS'
                    """,
                    (uid,),
                ).fetchone()
        us_row = conn.execute(
            """
            SELECT COALESCE(SUM(cost_basis), 0) AS cost_usd,
                   COALESCE(SUM(market_value), 0) AS val_usd
            FROM us_stock_lots
            WHERE user_id = ?
            """,
            (uid,),
        ).fetchone()
        epf_summary = get_epf_summary(uid)

        in_inv = float(in_row["inv"] or 0) if in_row else 0.0
        in_cur = float(in_row["cur"] or 0) if in_row else 0.0
        us_cost = float(us_row["cost_usd"] or 0) if us_row else 0.0
        us_val = float(us_row["val_usd"] or 0) if us_row else 0.0
        epf_val = float((epf_summary.get("summary") or {}).get("net_epf_balance") or 0.0)
        combined_inr = in_cur + epf_val + (us_val * usd_inr_rate)

        total_in_invested += in_inv
        total_in_current += in_cur
        total_us_cost_usd += us_cost
        total_us_value_usd += us_val
        total_epf_corpus += epf_val

        per_user.append(
            {
                "user_id": uid,
                "name": u["name"],
                "slug": u["slug"],
                "india_invested_inr": round(in_inv, 2),
                "india_current_inr": round(in_cur, 2),
                "us_cost_usd": round(us_cost, 2),
                "us_value_usd": round(us_val, 2),
                "epf_corpus_inr": round(epf_val, 2),
                "total_wealth_inr": round(combined_inr, 2),
            }
        )

    grand_total_inr = total_in_current + total_epf_corpus + (total_us_value_usd * usd_inr_rate)
    return {
        "user_ids": [int(u["id"]) for u in users],
        "fx_rate_used": usd_inr_rate,
        "fx_rate_date": fx_date,
        "totals": {
            "india_invested_inr": round(total_in_invested, 2),
            "india_current_inr": round(total_in_current, 2),
            "us_cost_usd": round(total_us_cost_usd, 2),
            "us_value_usd": round(total_us_value_usd, 2),
            "us_value_inr": round(total_us_value_usd * usd_inr_rate, 2),
            "epf_corpus_inr": round(total_epf_corpus, 2),
            "grand_total_inr": round(grand_total_inr, 2),
        },
        "users": per_user,
    }
