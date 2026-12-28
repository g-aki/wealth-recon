import csv
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re
from typing import Dict, List, Optional, Tuple

import openpyxl
import xlrd

from app.parsers.base import BasePlatformParser, ParsedStatement, register_parser

_NUM_DATE_RE = re.compile(r"^(\d{1,2})([/-])(\d{1,2})\2(\d{2}|\d{4})$")


def _parse_dec_checked(val: object) -> Tuple[Decimal, bool]:
    """Parse monetary cell; returns (amount, was_unreadable)."""
    if val is None:
        return Decimal("0.00"), False
    s = str(val).strip().replace(",", "").replace("₹", "").replace("Rs.", "").strip()
    if not s or s in ("-", "--"):
        return Decimal("0.00"), False
    try:
        dec = Decimal(s)
    except InvalidOperation:
        return Decimal("0.00"), True
    if not dec.is_finite():
        return Decimal("0.00"), True
    return dec.quantize(Decimal("0.01")), False


def _dec(val: object) -> Decimal:
    dec, _ = _parse_dec_checked(val)
    return dec


def _parse_date(val: object) -> Optional[str]:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date().isoformat()
    s = str(val).strip()
    if not s or s in ("-", "--") or s.startswith("*"):
        return None
    for fmt in (
        "%d/%m/%y",
        "%d/%m/%Y",
        "%Y-%m-%d",
        "%d-%m-%Y",
        "%d-%m-%y",
        "%d %b %Y",
        "%d-%b-%Y",
        "%d-%b-%y",
        "%m/%d/%Y",
    ):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _classify_narration(narration: str) -> Tuple[str, Optional[str]]:
    u = " ".join(narration.upper().split())
    u_compact = narration.upper().replace("\n", "").replace("\r", "")

    # Reversals / failed UPI & IMPS & POS refunds should not be counted as net broker transfers
    if (
        u.startswith("REV-UPI")
        or u.startswith("UPIRET")
        or u.startswith("REF/")
        or "CREDIT ADJUSTMENT" in u
        or "/REFUND" in u
        or "UPI/REV/" in u
        or "UPI/REF/" in u
        or "/REVERSAL" in u
        or "IMPS/RVSL/" in u
        or "WITHDRAWAL REVERSED" in u
    ):
        return "REVERSAL", None

    # Groww (stocks wallet, ICCL MF, Nextbillion, Billionbrains, incl. GR0WW with zero)
    if any(k in u for k in ("GROWW", "GR0WW", "NEXTBILLION", "NEXTBILL", "NBT.ELEMEN", "BILLIONBRAINS", "ICCL-GRO")):
        return "BROKER_TRANSFER", "Groww"

    # Paytm Money (stocks wallet, NEFT client payouts, Paytm ICCL MF, paytmmo UPI)
    if any(k in u for k in ("PAYTM MONEY", "PAYTMMONEY", "PAYTM MO", "PAYTMMO", "PAYTM.ICCL", "ONE97")):
        return "BROKER_TRANSFER", "Paytm Money"

    # Zerodha
    if any(k in u for k in ("ZERODHA", "ZEBULL")):
        return "BROKER_TRANSFER", "Zerodha"

    # Bond / NCD coupon interest payouts (check before IPO / Bond purchase matching)
    if (
        "NCD PA" in u
        or "CAPRI GLOBAL CA" in u
        or "CAPRI GLOBAL CAPITAL" in u
        or u.startswith("NACH/EDELWEISS")
    ):
        return "INTEREST", None

    # Other brokers / RTAs / IPO & Bond applications
    if "ANGEL ONE" in u:
        return "BROKER_TRANSFER", "Angel One"
    if any(k in u for k in ("INDSTOCK", "INDMONEY")):
        return "BROKER_TRANSFER", "INDmoney"
    if any(k in u for k in ("CAPRIGL", "CAPRI GL", "EDELWEI", "EFSL", "TENNIND", "TENNECO", "/SEBI", "IPO.", "IPO/")):
        return "BROKER_TRANSFER", "IPO / Bond"
    if any(
        k in u
        for k in (
            "ICCL",
            "BSE STAR",
            "BSESTAR",
            "INDIAN CLEARIN",
            "TP ACH INDIANE",
            "INDIANCL",
            "MUTUAL FUND",
            "HDFC MUTUAL F",
            "ICICI PRUDENT",
            "SBI FUND",
            "SBIFUND",
            "CAMS",
            "KFINTECH",
            "MF UTILITY",
        )
    ):
        return "BROKER_TRANSFER", "Mutual Fund / RTA"

    # Dividends & NCD/Bond coupons (ACH/NACH equity dividends, direct dividend narrations)
    if any(k in u for k in ("DIVIDEND", "INTDIV", "ORD DIV", "ORDI DIV", " FIN DIV", " DIV ", "TATAMOTORSLTDD", "TATAMOTORSDIV")):
        return "DIVIDEND", None
    if u.startswith("ACH C-") and "SBICARD" not in u:
        return "DIVIDEND", None
    if "ACHCR" in u and "SBICARD" not in u:
        return "DIVIDEND", None
    if u.startswith("NACH/") and not u.startswith("NACH/SAL-"):
        return "DIVIDEND", None
    if "NCD PA" in u:
        return "DIVIDEND", None

    # Interest & FD/RD
    if any(
        k in u or k in u_compact
        for k in ("INTEREST PAID", "CREDIT INTEREST", "SAVINGS INTEREST CREDIT", "INTEREST CREDIT", "INTERES T CREDIT", "INT. AUTO_REDEMPTION", "PREMAT INT PAID")
    ):
        return "INTEREST", None
    if (
        any(k in u for k in ("RD INSTALLMENT", "FD THROUGH", "IB FD PREMAT", "RD CLOSURE", "MATURED RD", "AUTO_REDEEM", "FOR STDR", "E-TDR/E-STDR"))
        or u.startswith("FD ")
    ):
        return "FD_RD", None

    return "OTHER", None


def _infer_bank_name(file_path: Path, rows: List[List[object]]) -> str:
    top_text = " ".join(str(c or "") for r in rows[:16] for c in r).lower()
    n = file_path.stem.lower()
    if "hdfc" in top_text or "hdfc" in n:
        return "HDFC Bank"
    if "idfc" in top_text or "idfb" in top_text or "idfc" in n:
        return "IDFC FIRST Bank"
    if "icici" in top_text or "icici" in n:
        return "ICICI Bank"
    if "state bank" in top_text or "sbin" in top_text or "sbi" in n:
        return "SBI"
    if "axis" in top_text or "axis" in n:
        return "Axis Bank"
    if "kotak" in top_text or "kotak" in n:
        return "Kotak Bank"
    return "Bank"


def _load_rows(file_path: Path) -> List[List[object]]:
    ext = file_path.suffix.lower()
    if ext == ".csv":
        text = file_path.read_text(encoding="utf-8-sig", errors="replace")
        return list(csv.reader(text.splitlines()))
    if ext in (".tsv", ".txt"):
        text = file_path.read_text(encoding="utf-8-sig", errors="replace")
        return list(csv.reader(text.splitlines(), delimiter="\t"))
    if ext == ".xlsx":
        wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
        ws = wb.active
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        wb.close()
        return rows
    if ext == ".xls":
        try:
            wb = xlrd.open_workbook(str(file_path))
            sh = wb.sheet_by_index(0)
            return [sh.row_values(r) for r in range(sh.nrows)]
        except Exception:
            # SBI .xls downloads are often tab-separated text
            text = file_path.read_text(encoding="utf-8-sig", errors="replace")
            return list(csv.reader(text.splitlines(), delimiter="\t"))
    return []


class BankStatementParser(BasePlatformParser):
    """Parser for Indian Bank Statements (.csv/.tsv/.txt/.xlsx/.xls) supporting HDFC, IDFC, SBI & generic formats."""

    platform_name = "Bank"
    folder_names = ("bank", "bank statement", "bank_statement", "bank statements", "bank_statements")
    supported_extensions = (".csv", ".tsv", ".txt", ".xlsx", ".xls")

    def parse(self, file_path: Path) -> ParsedStatement:
        rows = _load_rows(file_path)

        header_idx: Optional[int] = None
        col_map: Dict[str, int] = {}
        for idx, row in enumerate(rows[:40]):
            cells = [str(c or "").strip().lower() for c in row]
            joined = " ".join(cells)
            if ("date" in joined) and any(k in joined for k in ("narration", "description", "particulars", "remarks", "details")):
                header_idx = idx
                for ci, c in enumerate(cells):
                    if c in ("date", "txn date", "transaction date", "value date") and "date" not in col_map:
                        col_map["date"] = ci
                    elif any(k in c for k in ("narration", "description", "particulars", "remarks", "details")) and "narration" not in col_map:
                        col_map["narration"] = ci
                    elif any(k in c for k in ("ref", "chq", "utr")) and "ref" not in col_map:
                        col_map["ref"] = ci
                    elif any(k in c for k in ("withdrawal", "debit", "dr")) and "debit" not in col_map:
                        col_map["debit"] = ci
                    elif any(k in c for k in ("deposit", "credit", "cr")) and "credit" not in col_map:
                        col_map["credit"] = ci
                    elif "balance" in c and "balance" not in col_map:
                        col_map["balance"] = ci
                break

        if header_idx is None or "date" not in col_map:
            return ParsedStatement(statement_type="bank_statement")

        bank_name = _infer_bank_name(file_path, rows[:header_idx])

        txs: List[Dict] = []
        dates: List[str] = []
        unreadable_count = 0
        unreadable_samples: List[str] = []
        seen_dmy_only = False
        seen_mdy_only = False
        ambiguous_dates: List[str] = []

        for row_num, row in enumerate(rows[header_idx + 1 :], start=header_idx + 2):
            if not row or len(row) <= col_map["date"]:
                continue
            first_raw = str(row[col_map["date"]] or "").strip()
            if "STATEMENT SUMMARY" in first_raw.upper() or "END OF THE STATEMENT" in first_raw.upper():
                break
            dt = _parse_date(first_raw)
            if not dt:
                continue

            dm = _NUM_DATE_RE.match(first_raw)
            if dm:
                p1, p2 = int(dm.group(1)), int(dm.group(3))
                if p1 > 12 and 1 <= p2 <= 12:
                    seen_dmy_only = True
                elif p2 > 12 and 1 <= p1 <= 12:
                    seen_mdy_only = True
                elif 1 <= p1 <= 12 and 1 <= p2 <= 12 and p1 != p2:
                    ambiguous_dates.append(first_raw)

            narration = str(row[col_map["narration"]] or "").strip() if "narration" in col_map and len(row) > col_map["narration"] else ""
            ref = str(row[col_map["ref"]] or "").strip() if "ref" in col_map and len(row) > col_map["ref"] else None
            debit, bad_deb = (
                _parse_dec_checked(row[col_map["debit"]])
                if "debit" in col_map and len(row) > col_map["debit"]
                else (Decimal("0.00"), False)
            )
            credit, bad_crd = (
                _parse_dec_checked(row[col_map["credit"]])
                if "credit" in col_map and len(row) > col_map["credit"]
                else (Decimal("0.00"), False)
            )
            balance, bad_bal = (
                _parse_dec_checked(row[col_map["balance"]])
                if "balance" in col_map and len(row) > col_map["balance"]
                else (Decimal("0.00"), False)
            )
            for col_label, is_bad, col_key in (
                ("debit", bad_deb, "debit"),
                ("credit", bad_crd, "credit"),
                ("balance", bad_bal, "balance"),
            ):
                if is_bad:
                    unreadable_count += 1
                    if len(unreadable_samples) < 5:
                        raw_val = row[col_map[col_key]]
                        unreadable_samples.append(f"row {row_num} {col_label}={raw_val!r}")

            if debit == 0 and credit == 0 and not (bad_deb or bad_crd):
                continue

            cat, platform = _classify_narration(narration)
            dates.append(dt)
            txs.append(
                {
                    "bank_name": bank_name,
                    "transaction_date": dt,
                    "narration": narration,
                    "reference_no": ref or None,
                    "debit": str(debit),
                    "credit": str(credit),
                    "balance": str(balance),
                    "category": cat,
                    "matched_platform": platform,
                }
            )

        warnings: List[str] = []
        if unreadable_count > 0:
            warnings.append(
                f"Unreadable numeric amount(s) in {unreadable_count} cell(s) (treated as 0.00): "
                f"{', '.join(unreadable_samples)}."
            )
        if seen_dmy_only and seen_mdy_only:
            warnings.append(
                "Mixed DD/MM and MM/DD date formats detected in this bank statement; please verify transaction dates before approving."
            )
        elif ambiguous_dates and not seen_dmy_only and not seen_mdy_only:
            warnings.append(
                f"Ambiguous DD/MM vs MM/DD dates in {len(ambiguous_dates)} row(s) "
                f"(e.g. {ambiguous_dates[0]}); parsed as DD/MM because no row had a day > 12. "
                f"Please verify dates before approving."
            )

        return ParsedStatement(
            statement_type="bank_statement",
            bank_transactions=txs,
            period_start=min(dates) if dates else None,
            period_end=max(dates) if dates else None,
            warnings=warnings,
        )


register_parser(BankStatementParser())
