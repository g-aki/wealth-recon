"""Phase 2 golden synthetic fixtures, financial invariants, and negative tests for platform parsers."""

from decimal import Decimal
from pathlib import Path
import sys

import openpyxl
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app.parsers  # noqa: F401, E402
from app.parsers.bank_parser import BankStatementParser  # noqa: E402
from app.parsers.base import detect_actual_parser, resolve_parser  # noqa: E402
from app.parsers.epf_parser import EpfPassbookParser  # noqa: E402
from app.parsers.groww_xlsx import GrowwParser  # noqa: E402
from app.parsers.us_stocks_parser import (  # noqa: E402
    UsEsppPurchaseParser,
    UsRsuLotParser,
    UsSchwabLotsParser,
)
from app.parsers.zerodha_parser import ZerodhaParser  # noqa: E402


def _make_zerodha_holdings_xlsx(path: Path) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Equity"
    ws.append(["Holdings Statement as of 2026-03-31"])
    ws.append(["Symbol", "ISIN", "Sector", "Quantity Available", "Average Price", "Previous Closing Price"])
    ws.append(["SYNTHINFY", "INE000000001", "IT", 10, 1500.00, 1650.00])
    ws.append(["SYNTHBEES", "INF000000002", "ETF", 20, 250.00, 275.00])
    wb.create_sheet("Combined")
    wb.save(path)
    wb.close()
    return path


def _make_zerodha_tradebook_xlsx(path: Path) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Equity"
    ws.append(["Tradebook for 2025-04-01 to 2026-03-31"])
    ws.append(["Symbol", "ISIN", "Trade Date", "Exchange", "Segment", "Series", "Trade Type", "Quantity", "Price", "Trade ID", "Order ID"])
    ws.append(["SYNTHINFY", "INE000000001", "2025-06-15", "NSE", "EQ", "EQ", "buy", 10, 1500.00, "T1001", "O1001"])
    ws.append(["SYNTHINFY", "INE000000001", "2026-01-10", "NSE", "EQ", "EQ", "sell", 4, 1700.00, "T1002", "O1002"])
    wb.save(path)
    wb.close()
    return path


def _make_groww_stocks_holdings_xlsx(path: Path) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Holdings"
    ws.append(["Holdings Statement as on 2026-03-31"])
    ws.append(["Stock Name", "ISIN", "Quantity", "Average buy price", "Buy value", "Closing price", "Closing value", "Unrealised P&L"])
    ws.append(["Synth Tech Ltd", "INE000000011", 5, 1000.00, 5000.00, 1200.00, 6000.00, 1000.00])
    wb.save(path)
    wb.close()
    return path


def _make_groww_mf_holdings_xlsx(path: Path) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Mutual Funds"
    ws.append(["Mutual Fund Holdings as on 2026-03-31"])
    ws.append(["Scheme Name", "AMC", "Category", "Sub-category", "Folio No.", "Source", "Units", "Invested Value", "Current Value", "Returns", "XIRR"])
    ws.append(["Synth Nifty 50 Index Direct Growth", "Synth AMC", "Equity", "Index", "12345678", "Groww", 100.0, 10000.00, 11500.00, 1500.00, 12.5])
    wb.save(path)
    wb.close()
    return path


def test_zerodha_holdings_and_tradebook_golden_invariants(tmp_path: Path):
    parser = ZerodhaParser()

    holdings_file = _make_zerodha_holdings_xlsx(tmp_path / "holdings-SYNTH.xlsx")
    parsed_h = parser.parse(holdings_file)
    assert parsed_h.statement_type == "zerodha_stocks_holdings"
    assert len(parsed_h.holdings) == 2

    infy, etf = parsed_h.holdings
    assert infy["asset_class"] == "Equity"
    assert Decimal(infy["invested_value"]) == Decimal("15000.00")
    assert Decimal(infy["current_value"]) == Decimal("16500.00")
    assert Decimal(infy["unrealized_pnl"]) == Decimal("1500.00")
    assert etf["asset_class"] == "ETF"

    tb_file = _make_zerodha_tradebook_xlsx(tmp_path / "tradebook-SYNTH.xlsx")
    parsed_t = parser.parse(tb_file)
    assert parsed_t.statement_type == "zerodha_eq_orders"
    assert len(parsed_t.transactions) == 2
    assert parsed_t.transactions[0]["transaction_type"] == "BUY"
    assert parsed_t.transactions[1]["transaction_type"] == "SELL"
    assert Decimal(parsed_t.transactions[0]["gross_amount"]) == Decimal("15000.00")
    assert Decimal(parsed_t.transactions[1]["gross_amount"]) == Decimal("6800.00")


def test_groww_holdings_golden_invariants(tmp_path: Path):
    parser = GrowwParser()

    stocks_file = _make_groww_stocks_holdings_xlsx(tmp_path / "groww_stocks.xlsx")
    parsed_s = parser.parse(stocks_file)
    assert parsed_s.statement_type == "groww_stocks_holdings"
    assert len(parsed_s.holdings) == 1
    assert Decimal(parsed_s.holdings[0]["invested_value"]) == Decimal("5000.00")
    assert Decimal(parsed_s.holdings[0]["current_value"]) == Decimal("6000.00")

    mf_file = _make_groww_mf_holdings_xlsx(tmp_path / "groww_mf.xlsx")
    parsed_m = parser.parse(mf_file)
    assert parsed_m.statement_type == "groww_mf_holdings"
    assert len(parsed_m.holdings) == 1
    assert parsed_m.holdings[0]["asset_class"] == "Mutual Fund"
    assert Decimal(parsed_m.holdings[0]["current_value"]) == Decimal("11500.00")


def test_bank_statement_csv_golden_and_classification(tmp_path: Path):
    csv_file = tmp_path / "hdfc_synth.csv"
    csv_file.write_text(
        "Date,Narration,Ref No,Withdrawal,Deposit,Balance\n"
        "15/01/2026,UPI/GROWW/123456,REF01,10000.00,0.00,90000.00\n"
        "16/01/2026,REV-UPI/GROWW/123456,REF02,0.00,10000.00,100000.00\n"
        "20/01/2026,NEFT/ZERODHA BROKING,REF03,25000.00,0.00,75000.00\n"
        "31/01/2026,NCD PA INTEREST,REF04,0.00,450.50,75450.50\n",
        encoding="utf-8",
    )

    parsed = BankStatementParser().parse(csv_file)
    assert parsed.statement_type == "bank_statement"
    assert parsed.period_start == "2026-01-15"
    assert parsed.period_end == "2026-01-31"
    assert len(parsed.bank_transactions) == 4

    cats = [(t["category"], t["matched_platform"]) for t in parsed.bank_transactions]
    assert cats == [
        ("BROKER_TRANSFER", "Groww"),
        ("REVERSAL", None),
        ("BROKER_TRANSFER", "Zerodha"),
        ("INTEREST", None),
    ]
    total_debit = sum(Decimal(t["debit"]) for t in parsed.bank_transactions)
    total_credit = sum(Decimal(t["credit"]) for t in parsed.bank_transactions)
    assert total_debit == Decimal("35000.00")
    assert total_credit == Decimal("10450.50")


def test_epf_csv_golden_and_contribution_totals(tmp_path: Path):
    csv_file = tmp_path / "epf_synth.csv"
    csv_file.write_text(
        "UAN: 100000000001  Member ID: SYNTHEPF00001  Establishment Name: ACME SYNTH LTD\n"
        "Wage Month,Date,Particulars,EE_Deposit,ER_Deposit,Pension,EE Withdrawal,ER Withdrawal\n"
        "Jan-2026,10/02/2026,Cont. For Due-Month 012026,15000.00,13750.00,1250.00,0.00,0.00\n"
        "Mar-2026,31/03/2026,Int. Updated upto 31/03/2026,1200.00,1100.00,0.00,0.00,0.00\n",
        encoding="utf-8",
    )

    parsed = EpfPassbookParser().parse(csv_file)
    assert parsed.statement_type == "epf_passbook"
    assert len(parsed.epf_entries) == 2
    assert parsed.epf_entries[0]["tx_type"] == "CONTRIBUTION"
    assert parsed.epf_entries[1]["tx_type"] == "INTEREST"
    ee_total = sum(Decimal(e["ee_deposit"]) for e in parsed.epf_entries)
    er_total = sum(Decimal(e["er_deposit"]) for e in parsed.epf_entries)
    assert ee_total == Decimal("16200.00")
    assert er_total == Decimal("14850.00")


def test_us_stocks_csv_parsers_golden_invariants(tmp_path: Path):
    schwab_csv = tmp_path / "schwab_lots.csv"
    schwab_csv.write_text(
        "ACME Lot Details\n"
        "Open Date,Quantity,Price,Cost/Share,Market Value,Cost Basis,Gain/Loss,Gain/Loss %,Holding Period\n"
        "01/15/2025,10,120.00,100.00,1200.00,1000.00,200.00,20.00%,Long Term\n"
        "Total,10,,100.00,1200.00,1000.00,200.00,20.00%,\n",
        encoding="utf-8",
    )
    schwab_parser = UsSchwabLotsParser()
    assert schwab_parser.can_parse(schwab_csv)
    parsed_s = schwab_parser.parse(schwab_csv)
    assert parsed_s.statement_type == "us_schwab_lots"
    assert len(parsed_s.us_lots) == 1
    assert parsed_s.us_lots[0]["currency"] == "USD"
    assert Decimal(parsed_s.us_lots[0]["market_value"]) - Decimal(parsed_s.us_lots[0]["cost_basis"]) == Decimal("200.00")

    espp_csv = tmp_path / "espp_purchases.csv"
    espp_csv.write_text(
        "Purchase Date,Symbol,Plan Id,Market Value,Subscription FMV,Purchase Price,Holding Period Met Date,Shares Purchased,Available to Sell\n"
        "06/30/2025,ACME,PLAN1,1200.00,100.00,85.00,06/30/2027,10,10\n",
        encoding="utf-8",
    )
    espp_parser = UsEsppPurchaseParser()
    assert espp_parser.can_parse(espp_csv)
    parsed_e = espp_parser.parse(espp_csv)
    assert parsed_e.statement_type == "us_espp_purchases"
    assert len(parsed_e.us_lots) == 1
    assert Decimal(parsed_e.us_lots[0]["cost_basis"]) == Decimal("850.00")

    rsu_csv = tmp_path / "ACME_etrade_rsu.csv"
    rsu_csv.write_text(
        "Date acquired,Quantity,Cost basis,Cost basis/share,Market value,Gain/loss,Column7,Column8,Grant date,Share source,Holding period\n"
        "03/01/2025,5,500.00,100.00,600.00,100.00,,,03/01/2024,RSU,Long Term\n",
        encoding="utf-8",
    )
    rsu_parser = UsRsuLotParser()
    assert rsu_parser.can_parse(rsu_csv)
    parsed_r = rsu_parser.parse(rsu_csv)
    assert parsed_r.statement_type == "us_rsu_lots"
    assert len(parsed_r.us_lots) == 1
    # Never guess ticker from filename stem — always prompt user to confirm
    assert parsed_r.us_lots[0]["symbol"] == "UNKNOWN_SYMBOL"
    assert parsed_r.warnings
    assert parsed_r.us_lots[0]["broker_platform"] == "E*TRADE"


def test_malformed_and_unsupported_documents_fail_visibly(tmp_path: Path):
    bad_xlsx = tmp_path / "unrecognized.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Random", "Unrelated", "Columns"])
    wb.save(bad_xlsx)
    wb.close()

    with pytest.raises(ValueError):
        ZerodhaParser().parse(bad_xlsx)
    with pytest.raises(ValueError):
        GrowwParser().parse(bad_xlsx)

    unknown_txt = tmp_path / "notes.unknown"
    unknown_txt.write_text("not a financial statement", encoding="utf-8")
    assert resolve_parser(unknown_txt) is None

    empty_csv = tmp_path / "empty.csv"
    empty_csv.write_text("a,b,c\n1,2,3\n", encoding="utf-8")
    assert detect_actual_parser(empty_csv) is None


def test_cams_pdf_uses_cas_password_without_logging_secret(tmp_path: Path, monkeypatch, caplog):
    import logging
    from app.parsers import cams_parser

    fake_pdf_path = tmp_path / "cams_encrypted.pdf"
    fake_pdf_path.write_bytes(b"%PDF-1.4")
    secret_pw = "SYNTHSECRET99"
    attempts = []

    class _FakePage:
        def extract_text(self):
            return ""

    class _FakePdf:
        pages = [_FakePage()]

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    def _fake_open(_path, password=""):
        attempts.append(password)
        if password != secret_pw:
            raise RuntimeError("PDFPasswordIncorrect")
        return _FakePdf()

    monkeypatch.setattr(cams_parser, "_get_cas_password", lambda: secret_pw)
    monkeypatch.setattr(cams_parser.pdfplumber, "open", _fake_open)

    with caplog.at_level(logging.DEBUG):
        parsed = cams_parser.parse_cams_pdf(fake_pdf_path)
    assert parsed.statement_type == "cams_pdf_cas"
    assert attempts == [secret_pw]
    assert secret_pw not in caplog.text

    # Missing/wrong password raises clear ValueError without leaking secret
    monkeypatch.setattr(cams_parser, "_get_cas_password", lambda: "WRONGPW123")
    with pytest.raises(ValueError, match="CAS_PDF_PASSWORD") as exc_info:
        cams_parser.parse_cams_pdf(fake_pdf_path)
    assert "WRONGPW123" not in str(exc_info.value)
    assert "WRONGPW123" not in caplog.text


def test_bank_parser_warns_on_unreadable_amounts_and_ambiguous_dates(tmp_path: Path):
    from app.parsers.bank_parser import BankStatementParser

    # 1. Ambiguous DD/MM vs MM/DD + unreadable debit cell (row must NOT be silently dropped)
    csv_amb = tmp_path / "hdfc_ambiguous.csv"
    csv_amb.write_text(
        "Date,Narration,Ref No,Debit,Credit,Balance\n"
        "03/04/2025,SALARY,R1,0,10000,10000\n"
        "05/04/2025,CORRUPT DEBIT,R2,1O00,0,9000\n",
        encoding="utf-8",
    )
    parsed = BankStatementParser().parse(csv_amb)
    assert len(parsed.bank_transactions) == 2
    assert any("unreadable numeric amount" in w.lower() for w in parsed.warnings)
    assert any("1O00" in w for w in parsed.warnings)
    assert any("ambiguous dd/mm vs mm/dd" in w.lower() for w in parsed.warnings)

    # 2. Unambiguous DMY statement (one row has day > 12) -> no ambiguous-date warning
    csv_dmy = tmp_path / "hdfc_dmy.csv"
    csv_dmy.write_text(
        "Date,Narration,Ref No,Debit,Credit,Balance\n"
        "03/04/2025,SALARY,R1,0,10000,10000\n"
        "25/04/2025,TRANSFER,R2,2000,0,8000\n",
        encoding="utf-8",
    )
    parsed_dmy = BankStatementParser().parse(csv_dmy)
    assert parsed_dmy.warnings == []

    # 3. Mixed DMY and MDY rows in same file -> warning emitted
    csv_mixed = tmp_path / "hdfc_mixed.csv"
    csv_mixed.write_text(
        "Date,Narration,Ref No,Debit,Credit,Balance\n"
        "25/04/2025,SALARY,R1,0,10000,10000\n"
        "04/26/2025,TRANSFER,R2,2000,0,8000\n",
        encoding="utf-8",
    )
    parsed_mixed = BankStatementParser().parse(csv_mixed)
    assert any("mixed dd/mm and mm/dd" in w.lower() for w in parsed_mixed.warnings)
