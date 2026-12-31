from datetime import date
from decimal import Decimal
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.fx_rates import FxRateResolver
from app.ingest import reconcile_paytm_demat_cost_basis
from app.privacy import mask_epf_entries_for_output, mask_identifier


def test_mask_identifier_and_epf_entries():
    assert mask_identifier("100000000001") == "XXXXXXXX0001"
    assert mask_identifier("APHYD00000000000000001") == "XXXXXXXXXXXXXXXXXX0001"
    assert mask_identifier("UNKNOWN") == "UNKNOWN"
    assert mask_identifier(None) is None

    masked = mask_epf_entries_for_output(
        [{"uan": "100000000001", "member_id": "APHYD00000000000000001", "company_name": "Test Co"}]
    )
    assert masked[0]["uan"] == "XXXXXXXX0001"
    assert masked[0]["member_id"] == "XXXXXXXXXXXXXXXXXX0001"
    assert masked[0]["company_name"] == "Test Co"


def test_fx_rate_resolver_binary_search():
    resolver = FxRateResolver(
        [
            {"rate_date": "2025-01-10", "tt_buy": "85.50", "tt_sell": "86.10"},
            {"rate_date": "2025-01-05", "tt_buy": "85.10", "tt_sell": "85.70"},
            {"rate_date": "2025-01-15", "tt_buy": "86.00", "tt_sell": "86.60"},
        ]
    )

    rate, dt, status = resolver.resolve(date(2025, 1, 10), "tt_buy")
    assert (rate, dt, status) == (Decimal("85.50"), "2025-01-10", "EXACT")

    rate, dt, status = resolver.resolve(date(2025, 1, 12), "tt_sell")
    assert (rate, dt, status) == (Decimal("86.10"), "2025-01-10", "NEAREST_PRIOR")

    rate, dt, status = resolver.resolve(date(2025, 1, 2), "tt_buy")
    assert (rate, dt, status) == (Decimal("85.10"), "2025-01-05", "NEAREST_FUTURE")

    empty = FxRateResolver([])
    rate, dt, status = empty.resolve(date(2025, 1, 10), "tt_buy", Decimal("84.00"))
    assert (rate, dt, status) == (Decimal("84.00"), None, "DEFAULT_FALLBACK")


class _FakeCursor:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows


class _FakeConn:
    def __init__(self, holdings, eq_trades, ats_trades):
        self.holdings = holdings
        self.eq_trades = eq_trades
        self.ats_trades = ats_trades
        self.batch_updates = []
        self.committed = False

    def execute(self, sql, params=None):
        if "FROM consolidated_holdings" in sql:
            return _FakeCursor(self.holdings)
        if "source_system = 'Paytm_EQ'" in sql:
            return _FakeCursor(self.eq_trades)
        if "source_system = 'Paytm_ATS'" in sql:
            return _FakeCursor(self.ats_trades)
        return _FakeCursor([])

    def executemany(self, sql, params_seq):
        self.batch_updates.extend(params_seq)

    def commit(self):
        self.committed = True


def test_paytm_demat_cost_basis_keeps_distinct_same_day_ats_trades():
    conn = _FakeConn(
        holdings=[{"id": 1, "isin": "INE000000001", "quantity": "15", "current_value": "2000.00"}],
        eq_trades=[
            {
                "execution_date": "2025-02-01",
                "isin": "INE000000001",
                "transaction_type": "BUY",
                "quantity": "10",
                "unit_price": "100.00",
            }
        ],
        ats_trades=[
            # Exact duplicate of EQ trade -> should be deduplicated
            {
                "execution_date": "2025-02-01",
                "isin": "INE000000001",
                "transaction_type": "BUY",
                "quantity": "10.000",
                "unit_price": "100.0",
            },
            # Distinct same-day, same-ISIN trade -> must NOT be dropped
            {
                "execution_date": "2025-02-01",
                "isin": "INE000000001",
                "transaction_type": "BUY",
                "quantity": "5",
                "unit_price": "120.00",
            },
        ],
    )

    reconcile_paytm_demat_cost_basis(conn, user_id=1)
    assert conn.committed is True
    assert len(conn.batch_updates) == 1
    invested, avg_buy, pnl, hid = conn.batch_updates[0]
    assert hid == 1
    assert invested == "1600.00"
    assert avg_buy == "106.6667"
    assert pnl == "400.00"


def test_restore_raw_epf_identifiers_and_service_masking():
    from app.epf.epf_service_calculator import calculate_service_history
    from app.ingest import restore_raw_epf_identifiers

    raw = [
        {
            "uan": "100000000001",
            "member_id": "APHYD00000000000000001",
            "company_name": "Alpha Corp",
            "financial_year": "FY 2023-24",
            "wage_month": "Apr-2023",
            "transaction_date": "2023-05-15",
            "tx_type": "CONTRIBUTION",
            "ee_deposit": "15000.00",
            "er_deposit": "15000.00",
        },
        {
            "uan": "100000000001",
            "member_id": "APHYD00000000000000002",
            "company_name": "Beta Corp",
            "financial_year": "FY 2024-25",
            "wage_month": "May-2024",
            "transaction_date": "2024-06-15",
            "tx_type": "CONTRIBUTION",
            "ee_deposit": "18000.00",
            "er_deposit": "18000.00",
        },
    ]

    # Case 1: Same length — browser echoed masked IDs and edited company_name
    submitted_same = [
        {**r, "uan": "XXXXXXXX0001", "member_id": mask_identifier(r["member_id"])}
        for r in raw
    ]
    submitted_same[0]["company_name"] = "Alpha Corp Renamed"
    restored = restore_raw_epf_identifiers(submitted_same, raw)
    assert restored[0]["member_id"] == "APHYD00000000000000001"
    assert restored[0]["uan"] == "100000000001"
    assert restored[0]["company_name"] == "Alpha Corp Renamed"
    assert restored[1]["member_id"] == "APHYD00000000000000002"

    # Case 2: Row deleted — remaining row with edited amount still restores via unique mask map
    submitted_deleted = [
        {
            **raw[1],
            "uan": "XXXXXXXX0001",
            "member_id": mask_identifier(raw[1]["member_id"]),
            "ee_deposit": "18500.00",
        }
    ]
    restored_del = restore_raw_epf_identifiers(submitted_deleted, raw)
    assert len(restored_del) == 1
    assert restored_del[0]["member_id"] == "APHYD00000000000000002"
    assert restored_del[0]["uan"] == "100000000001"
    assert restored_del[0]["ee_deposit"] == "18500.00"

    # Case 3: Ambiguous last-4 digits + Decimal vs string formatting + row deleted
    ambig_raw = [
        {**raw[0], "member_id": "APHYD00000000000000001", "ee_deposit": Decimal("15000.00"), "er_deposit": Decimal("15000.00")},
        {**raw[1], "member_id": "KABNG00000000000000001", "ee_deposit": Decimal("18000.00"), "er_deposit": Decimal("18000.00")},
    ]
    ambig_sub_deleted = [
        {**raw[1], "member_id": mask_identifier("KABNG00000000000000001"), "uan": "XXXXXXXX0001", "ee_deposit": "18000", "er_deposit": "18000.0"},
    ]
    restored_ambig = restore_raw_epf_identifiers(ambig_sub_deleted, ambig_raw)
    assert restored_ambig[0]["member_id"] == "KABNG00000000000000001"

    # Case 4: Same length but reordered rows with different member_ids must NOT swap IDs
    reordered_sub = [
        {**raw[1], "member_id": mask_identifier(raw[1]["member_id"]), "uan": "XXXXXXXX0001", "ee_deposit": "18000", "er_deposit": "18000"},
        {**raw[0], "member_id": mask_identifier(raw[0]["member_id"]), "uan": "XXXXXXXX0001", "ee_deposit": "15000", "er_deposit": "15000"},
    ]
    restored_reordered = restore_raw_epf_identifiers(reordered_sub, raw)
    assert restored_reordered[0]["member_id"] == "APHYD00000000000000002"
    assert restored_reordered[1]["member_id"] == "APHYD00000000000000001"

    # Service calculator must mask member_id inside missing_information and warnings
    res_missing = calculate_service_history(
        [
            {
                "member_id": "APHYD00000000000000099",
                "company_name": "Gamma Corp",
                "transaction_date": None,
                "tx_type": "INTEREST",
            }
        ],
        as_of_date=date(2026, 12, 1),
    )
    assert all("APHYD00000000000000099" not in msg for msg in res_missing.missing_information)
    assert any("XXXXXXXXXXXXXXXXXX0099" in msg for msg in res_missing.missing_information)

    res_warn = calculate_service_history(
        [
            {
                "member_id": "APHYD00000000000000088",
                "company_name": "Delta Corp",
                "transaction_date": "2023-04-01",
                "tx_type": "CONTRIBUTION",
                "ee_deposit": 1800,
            }
        ],
        as_of_date=date(2026, 12, 1),
    )
    assert all("APHYD00000000000000088" not in msg for msg in res_warn.warnings)
    assert any("XXXXXXXXXXXXXXXXXX0088" in msg for msg in res_warn.warnings)
