"""Historical SBI TT Buy / TT Sell FX Rate Store & Lookup Engine (USD -> INR)."""

from __future__ import annotations

import csv
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.db import get_connection


SBI_CSV_PATH = Path(__file__).resolve().parents[1] / "data" / "sbi_tt_usd_inr.csv"


def ensure_fx_rates_seeded() -> None:
    """Idempotently create fx_rates table and load official SBI TT CSV rates when empty."""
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
        if cnt_row and int(cnt_row["cnt"]) == 0 and SBI_CSV_PATH.exists():
            with SBI_CSV_PATH.open("r", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    dt_s = (row.get("date") or "").strip()[:10]
                    buy_s = (row.get("TT BUY") or "").strip()
                    sell_s = (row.get("TT SELL") or "").strip()
                    if not dt_s or not buy_s or not sell_s:
                        continue
                    conn.execute(
                        """
                        INSERT INTO fx_rates (rate_date, currency, tt_buy, tt_sell, source)
                        VALUES (?, 'USD', ?, ?, 'SBI_TT')
                        ON CONFLICT (rate_date, currency, source) DO NOTHING
                        """,
                        (dt_s, buy_s, sell_s),
                    )
        conn.commit()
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
    conn = get_connection()
    count = 0
    try:
        for item in rates:
            conn.execute(
                """
                INSERT INTO fx_rates (rate_date, currency, tt_buy, tt_sell, source)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT (rate_date, currency, source)
                DO UPDATE SET tt_buy = EXCLUDED.tt_buy, tt_sell = EXCLUDED.tt_sell
                """,
                (
                    str(item["rate_date"])[:10],
                    currency,
                    str(item["tt_buy"]),
                    str(item["tt_sell"]),
                    source,
                ),
            )
            count += 1
        conn.commit()
        return count
    finally:
        conn.close()


class FxRateResolver:
    """In-memory sorted lookup for fast per-lot SBI TT Buy / TT Sell rate resolution."""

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

    def resolve(
        self,
        target_date: date,
        rate_type: str = "tt_buy",
        default_rate: Decimal = Decimal("85.00"),
    ) -> Tuple[Decimal, Optional[str], str]:
        """Return (rate, matched_date_iso, match_status)."""
        if not self.rates:
            return default_rate, None, "DEFAULT_FALLBACK"

        idx = 1 if rate_type == "tt_buy" else 2
        best_prior: Optional[Tuple[date, Decimal, Decimal]] = None
        for row in self.rates:
            if row[0] == target_date:
                return row[idx], row[0].isoformat(), "EXACT"
            if row[0] < target_date:
                best_prior = row
            else:
                break

        if best_prior is not None:
            return best_prior[idx], best_prior[0].isoformat(), "NEAREST_PRIOR"

        first = self.rates[0]
        return first[idx], first[0].isoformat(), "NEAREST_FUTURE"


def get_fx_resolver(currency: str = "USD") -> FxRateResolver:
    return FxRateResolver(list_fx_rates(currency=currency))
