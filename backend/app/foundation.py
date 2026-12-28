"""Phase 1 Foundation: Canonical instruments, historical prices, snapshots, and multi-user consolidation."""

from __future__ import annotations

from decimal import Decimal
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


_MF_ABBREVS: List[tuple[str, str]] = [
    (r"\babsl\b", "aditya birla sun life"),
    (r"\bpru\b", "prudential"),
    (r"\bs\s*&\s*p\b", "sp"),
    (r"\bsp\s+(\d+)\b", r"sp\1"),
    (r"\bmid\s*-?\s*cap\b", "midcap"),
    (r"\bsmall\s*-?\s*cap\b", "smallcap"),
    (r"\blarge\s*-?\s*cap\b", "largecap"),
    (r"\bflexi\s*-?\s*cap\b", "flexicap"),
    (r"\bmulti\s*-?\s*cap\b", "multicap"),
    (r"\bblue\s*-?\s*chip\b", "bluechip"),
    (r"\belss\s+tax\s+saver\b", "elss"),
    (r"\btax\s+saver\b", "elss"),
    (r"\bnifty\s+(\d+)\b", r"nifty\1"),
    (r"\bbse\s+(\d+)\b", r"bse\1"),
    (r"\bdir\b", "direct"),
    (r"\breg\b", "regular"),
    (r"\bgr\b", "growth"),
    (r"\bdividend\b", "idcw"),
    (r"\bdiv\b", "idcw"),
]

_MF_STOP_TOKENS = {
    "fund",
    "mutual",
    "scheme",
    "series",
    "plan",
    "option",
    "direct",
    "regular",
    "growth",
    "idcw",
    "reinvestment",
    "reinvest",
    "payout",
    "dp",
    "rp",
    "mf",
    "and",
    "of",
    "the",
    "erstwhile",
    "formerly",
    "open",
    "ended",
}


_NON_EXECUTED_STATUS_TOKENS: tuple[str, ...] = (
    "CANCEL",
    "REJECT",
    "PEND",
    "FAIL",
    "EXPIR",
    "VOID",
    "REVERS",
    "ABORT",
    "DECLIN",
    "NOT EXECUTED",
)

EXECUTED_ORDER_SQL = (
    "COALESCE(UPPER(order_status), '') !~ "
    f"'({'|'.join(_NON_EXECUTED_STATUS_TOKENS)})'"
)


def is_executed_order_status(status: Optional[str]) -> bool:
    """Return False for cancelled/rejected/pending/failed/expired/void/reversed orders."""
    if status is None:
        return True
    s = str(status).strip().upper()
    if not s:
        return True
    return not any(tok in s for tok in _NON_EXECUTED_STATUS_TOKENS)


def _norm_mf_folio(folio: Optional[str]) -> str:
    if not folio:
        return ""
    return re.sub(r"\s+", "", str(folio)).split("/")[0].upper()


def _canonical_mf_info(name: Optional[str]) -> tuple[str, set[str], Optional[str], Optional[str]]:
    """Return (canonical_name, core_tokens, plan, option) for MF scheme matching."""
    if not name:
        return "", set(), None, None
    s = str(name).lower().replace("&", " and ")
    # Restore "s and p" before applying S&P normalization
    s = re.sub(r"\bs\s+and\s+p\b", "sp", s)
    for pat, repl in _MF_ABBREVS:
        s = re.sub(pat, repl, s)
    raw_tokens = re.findall(r"[a-z0-9]+", s)
    token_set = set(raw_tokens)

    plan: Optional[str] = None
    if "direct" in token_set:
        plan = "direct"
    elif "regular" in token_set:
        plan = "regular"

    option: Optional[str] = None
    if "growth" in token_set:
        option = "growth"
    elif "idcw" in token_set:
        option = "idcw"

    core_list = [t for t in raw_tokens if len(t) > 1 and t not in _MF_STOP_TOKENS]
    return " ".join(core_list), set(core_list), plan, option


def _norm_mf_name(name: Optional[str]) -> str:
    canon, _, _, _ = _canonical_mf_info(name)
    return canon


def _mf_variant_conflict(
    p_plan: Optional[str],
    p_opt: Optional[str],
    g_plan: Optional[str],
    g_opt: Optional[str],
) -> bool:
    if p_plan and g_plan and p_plan != g_plan:
        return True
    if p_opt and g_opt and p_opt != g_opt:
        return True
    return False


def _mf_units_close(
    q1: Decimal,
    q2: Decimal,
    rel_tol: Decimal = Decimal("0.05"),
    abs_tol: Decimal = Decimal("0.5"),
) -> bool:
    diff = abs(q1 - q2)
    if diff <= abs_tol:
        return True
    base = max(abs(q1), abs(q2))
    return base > 0 and (diff / base) <= rel_tol


def _is_groww_external_mf(row: Dict[str, Any]) -> bool:
    if row.get("source_system") != "Groww" or row.get("asset_class") != "Mutual Fund":
        return False
    plat = str(row.get("source_platform") or "").strip().lower()
    return bool(plat) and plat != "groww"


def _is_paytm_mf(row: Dict[str, Any]) -> bool:
    return row.get("source_system") == "Paytm_PDF" and row.get("asset_class") == "Mutual Fund"


def _dedupe_paytm_mf_against_groww_external(
    rows: List[Dict[str, Any]],
    paytm_order_folios: Optional[Dict[str, str]] = None,
) -> List[Dict[str, Any]]:
    """Drop Paytm_PDF Mutual Fund rows already tracked as Groww External MFs (1-to-1 match)."""
    groww_ext_mf = [r for r in rows if _is_groww_external_mf(r)]
    if not groww_ext_mf:
        return rows

    folio_map = paytm_order_folios or {}

    def _meta(r: Dict[str, Any], is_paytm: bool) -> Dict[str, Any]:
        canon, tokens, plan, opt = _canonical_mf_info(r.get("instrument_name"))
        folio = _norm_mf_folio(r.get("folio_no"))
        if is_paytm and not folio and canon in folio_map:
            folio = folio_map[canon]
        return {
            "row": r,
            "isin": (r.get("isin") or "").strip().upper(),
            "folio": folio,
            "canon": canon,
            "tokens": tokens,
            "plan": plan,
            "opt": opt,
            "qty": Decimal(str(r.get("quantity") or 0)),
        }

    g_meta = [_meta(r, is_paytm=False) for r in groww_ext_mf]
    p_indices = [i for i, r in enumerate(rows) if _is_paytm_mf(r)]
    p_meta = {i: _meta(rows[i], is_paytm=True) for i in p_indices}

    used_ext_indices: set[int] = set()
    dropped_row_indices: set[int] = set()

    def _conflicts(pm: Dict[str, Any], gm: Dict[str, Any]) -> bool:
        if pm["isin"] and gm["isin"] and pm["isin"] != gm["isin"]:
            return True
        if pm["folio"] and gm["folio"] and pm["folio"] != gm["folio"]:
            return True
        if _mf_variant_conflict(pm["plan"], pm["opt"], gm["plan"], gm["opt"]):
            return True
        return False

    # Pass 1: exact ISIN (when both present and no folio conflict)
    for i in p_indices:
        pm = p_meta[i]
        if not pm["isin"]:
            continue
        for idx, gm in enumerate(g_meta):
            if idx in used_ext_indices or _conflicts(pm, gm):
                continue
            if gm["isin"] and pm["isin"] == gm["isin"]:
                used_ext_indices.add(idx)
                dropped_row_indices.add(i)
                break

    # Pass 2: exact normalized folio + scheme token overlap (handles Paytm folio enriched from orders)
    for i in p_indices:
        if i in dropped_row_indices:
            continue
        pm = p_meta[i]
        if not pm["folio"]:
            continue
        best_idx: Optional[int] = None
        best_score = -1.0
        for idx, gm in enumerate(g_meta):
            if idx in used_ext_indices or _conflicts(pm, gm):
                continue
            if gm["folio"] != pm["folio"]:
                continue
            if pm["tokens"] and gm["tokens"]:
                overlap = len(pm["tokens"] & gm["tokens"]) / max(1, min(len(pm["tokens"]), len(gm["tokens"])))
                if overlap >= 0.5 and overlap > best_score:
                    best_score = overlap
                    best_idx = idx
        if best_idx is not None:
            used_ext_indices.add(best_idx)
            dropped_row_indices.add(i)

    # Pass 3: exact canonical core name (no ISIN/folio/plan/option conflict)
    for i in p_indices:
        if i in dropped_row_indices:
            continue
        pm = p_meta[i]
        if not pm["canon"]:
            continue
        for idx, gm in enumerate(g_meta):
            if idx in used_ext_indices or _conflicts(pm, gm):
                continue
            if pm["canon"] == gm["canon"]:
                used_ext_indices.add(idx)
                dropped_row_indices.add(i)
                break

    # Pass 4: strong token overlap + close unit count (fallback for abbreviated/wrapped scheme names)
    for i in p_indices:
        if i in dropped_row_indices:
            continue
        pm = p_meta[i]
        if not pm["tokens"]:
            continue
        best_idx = None
        best_key: tuple[float, float] = (-1.0, -1.0)
        for idx, gm in enumerate(g_meta):
            if idx in used_ext_indices or _conflicts(pm, gm) or not gm["tokens"]:
                continue
            inter = len(pm["tokens"] & gm["tokens"])
            if inter < 2:
                continue
            min_len = min(len(pm["tokens"]), len(gm["tokens"]))
            union_len = len(pm["tokens"] | gm["tokens"])
            overlap = inter / max(1, min_len)
            jaccard = inter / max(1, union_len)
            units_match = _mf_units_close(pm["qty"], gm["qty"])
            if (jaccard >= 0.75) or (overlap >= 0.6 and jaccard >= 0.5 and units_match):
                score_key = (jaccard, 1.0 if units_match else 0.0)
                if score_key > best_key:
                    best_key = score_key
                    best_idx = idx
        if best_idx is not None:
            used_ext_indices.add(best_idx)
            dropped_row_indices.add(i)

    return [r for idx, r in enumerate(rows) if idx not in dropped_row_indices]


def load_current_holdings(conn, user_id: int) -> tuple[List[Dict[str, Any]], bool, Optional[str]]:
    """Return deduplicated primary Indian holdings, or latest CDSL_CAS snapshot if none exist.

    Includes Groww, Zerodha, and Paytm_PDF (Equity, ETF, and Mutual Fund). When Groww tracks
    an External Mutual Fund matching a Paytm_PDF Mutual Fund, the Paytm_PDF row is dropped
    1-to-1 to prevent double-counting.
    """
    primary = conn.execute(
        """
        SELECT * FROM consolidated_holdings
        WHERE user_id = ?
          AND market = 'IN'
          AND source_system IN ('Groww', 'Paytm_PDF', 'Zerodha')
        """,
        (user_id,),
    ).fetchall()
    if primary:
        rows = [dict(r) for r in primary]
        paytm_order_folios: Dict[str, str] = {}
        has_groww_ext = any(_is_groww_external_mf(r) for r in rows)
        needs_paytm_folio = any(_is_paytm_mf(r) and not _norm_mf_folio(r.get("folio_no")) for r in rows)
        if has_groww_ext and needs_paytm_folio:
            order_rows = conn.execute(
                """
                SELECT instrument_name, folio_no
                FROM consolidated_transactions
                WHERE user_id = ?
                  AND source_system = 'Paytm_PDF'
                  AND asset_class = 'Mutual Fund'
                  AND folio_no IS NOT NULL
                """,
                (user_id,),
            ).fetchall()
            for o in order_rows:
                folio = _norm_mf_folio(o.get("folio_no"))
                canon = _norm_mf_name(o.get("instrument_name"))
                if folio and canon:
                    if canon not in paytm_order_folios:
                        paytm_order_folios[canon] = folio
                    elif paytm_order_folios[canon] != folio:
                        paytm_order_folios[canon] = ""  # ambiguous: multiple folios for same scheme
        paytm_order_folios = {k: v for k, v in paytm_order_folios.items() if v}
        return _dedupe_paytm_mf_against_groww_external(rows, paytm_order_folios), False, None

    latest_row = conn.execute(
        """
        SELECT MAX(as_of_date) AS latest_dt
        FROM consolidated_holdings
        WHERE user_id = ? AND market = 'IN' AND source_system = 'CDSL_CAS' AND as_of_date IS NOT NULL
        """,
        (user_id,),
    ).fetchone()
    latest_dt = latest_row["latest_dt"] if latest_row and latest_row["latest_dt"] else None
    if latest_dt:
        cdsl_rows = conn.execute(
            """
            SELECT * FROM consolidated_holdings
            WHERE user_id = ? AND market = 'IN' AND source_system = 'CDSL_CAS' AND as_of_date = ?
            """,
            (user_id, latest_dt),
        ).fetchall()
    else:
        cdsl_rows = conn.execute(
            """
            SELECT * FROM consolidated_holdings
            WHERE user_id = ? AND market = 'IN' AND source_system = 'CDSL_CAS'
            """,
            (user_id,),
        ).fetchall()
    return [dict(r) for r in cdsl_rows], bool(cdsl_rows), str(latest_dt) if latest_dt else None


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
        in_holdings, _, _ = load_current_holdings(conn, uid)
        in_inv_d = sum((Decimal(str(h.get("invested_value") or 0)) for h in in_holdings), Decimal("0"))
        in_cur_d = sum((Decimal(str(h.get("current_value") or 0)) for h in in_holdings), Decimal("0"))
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

        in_inv = float(in_inv_d)
        in_cur = float(in_cur_d)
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
