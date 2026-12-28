"""Historical SBI TT Buy / TT Sell FX Rate Store & Lookup Engine (USD -> INR)."""

from __future__ import annotations

from bisect import bisect_right
import csv
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.db import get_connection, get_current_db_mode


SBI_CSV_PATH = Path(__file__).resolve().parent / "resources" / "sbi_tt_usd_inr.csv"
_FX_SEEDED = False
_FX_SEEDED_MODES: set[str] = set()


def ensure_fx_rates_seeded(force: bool = False) -> None:
    """Idempotently create fx_rates table and load official SBI TT CSV rates when empty (per DB mode)."""
    global _FX_SEEDED
    mode = get_current_db_mode()
    if not force and (mode in _FX_SEEDED_MODES or (mode == "primary" and _FX_SEEDED)):
        return
    conn = get_connection()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS fx_rates (
                id          BIGSERIAL PRIMARY KEY,
                rate_date   DATE NOT NULL,
                currency    TEXT NOT NULL DEFAULT 'USD',
                tt_buy      NUMERIC(10, 4) NOT NULL,
                tt_sell     NUMERIC(10, 4) NOT NULL,
                source      TEXT NOT NULL DEFAULT 'SBI_TT',
                UNIQUE (rate_date, currency, source)
            )
            """
        )
        cnt_row = conn.execute("SELECT COUNT(*) AS cnt FROM fx_rates WHERE currency = 'USD'").fetchone()
        if cnt_row and int(cnt_row["cnt"]) == 0:
            if not SBI_CSV_PATH.exists():
                raise FileNotFoundError(
                    f"Required SBI TT USD/INR seed file not found: {SBI_CSV_PATH}"
                )
            rows_to_insert: List[Tuple[str, str, str]] = []
            with SBI_CSV_PATH.open("r", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    dt_s = (row.get("date") or "").strip()[:10]
                    buy_s = (row.get("TT BUY") or "").strip()
                    sell_s = (row.get("TT SELL") or "").strip()
                    if dt_s and buy_s and sell_s:
                        rows_to_insert.append((dt_s, buy_s, sell_s))
            if not rows_to_insert:
                raise ValueError(
                    f"SBI TT USD/INR seed file contains no valid rate rows: {SBI_CSV_PATH}"
                )
            conn.executemany(
                """
                INSERT INTO fx_rates (rate_date, currency, tt_buy, tt_sell, source)
                VALUES (?, 'USD', ?, ?, 'SBI_TT')
                ON CONFLICT (rate_date, currency, source) DO NOTHING
                """,
                rows_to_insert,
            )
        conn.commit()
        _FX_SEEDED_MODES.add(mode)
        if mode == "primary":
            _FX_SEEDED = True
    finally:
        conn.close()


def list_fx_rates(currency: str = "USD") -> List[Dict[str, Any]]:
    ensure_fx_rates_seeded()
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT rate_date, currency, tt_buy, tt_sell, source FROM fx_rates WHERE currency = ? ORDER BY rate_date DESC",
            (currency,),
        ).fetchall()
        return [
            {
                "rate_date": str(r["rate_date"]),
                "currency": r["currency"],
                "tt_buy": float(r["tt_buy"]),
                "tt_sell": float(r["tt_sell"]),
                "source": r["source"],
            }
            for r in rows
        ]
    finally:
        conn.close()


def upsert_fx_rates(rates: List[Dict[str, Any]], currency: str = "USD", source: str = "SBI_TT") -> int:
    ensure_fx_rates_seeded()
    if not rates:
        return 0
    conn = get_connection()
    try:
        params = [
            (
                str(item["rate_date"])[:10],
                currency,
                str(item["tt_buy"]),
                str(item["tt_sell"]),
                source,
            )
            for item in rates
        ]
        conn.executemany(
            """
            INSERT INTO fx_rates (rate_date, currency, tt_buy, tt_sell, source)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT (rate_date, currency, source)
            DO UPDATE SET tt_buy = EXCLUDED.tt_buy, tt_sell = EXCLUDED.tt_sell
            """,
            params,
        )
        conn.commit()
        return len(params)
    finally:
        conn.close()


class FxRateResolver:
    """In-memory binary-search lookup for fast per-lot SBI TT Buy / TT Sell rate resolution."""

    def __init__(self, rates: List[Dict[str, Any]]):
        self.rates = sorted(
            [
                (
                    date.fromisoformat(str(r["rate_date"])[:10]),
                    Decimal(str(r["tt_buy"])),
                    Decimal(str(r["tt_sell"])),
                )
                for r in rates
            ],
            key=lambda x: x[0],
        )
        self._dates = [r[0] for r in self.rates]

    def resolve(
        self,
        target_date: date,
        rate_type: str = "tt_buy",
        default_rate: Decimal = Decimal("85.00"),
    ) -> Tuple[Decimal, Optional[str], str]:
        """Return (rate, matched_date_iso, match_status) in O(log N) time."""
        if not self.rates:
            return default_rate, None, "DEFAULT_FALLBACK"

        idx = 1 if rate_type == "tt_buy" else 2
        pos = bisect_right(self._dates, target_date)
        if pos > 0:
            row = self.rates[pos - 1]
            status = "EXACT" if row[0] == target_date else "NEAREST_PRIOR"
            return row[idx], row[0].isoformat(), status

        first = self.rates[0]
        return first[idx], first[0].isoformat(), "NEAREST_FUTURE"


def get_fx_resolver(currency: str = "USD") -> FxRateResolver:
    return FxRateResolver(list_fx_rates(currency=currency))
