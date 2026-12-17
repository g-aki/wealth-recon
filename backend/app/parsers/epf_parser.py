from __future__ import annotations

import csv
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import openpyxl
import pdfplumber
import xlrd

from app.parsers.base import BasePlatformParser, ParsedStatement, register_parser


def _dec(val: Any) -> Decimal:
    if val is None:
        return Decimal("0.00")
    s = str(val).strip().replace(",", "").replace("₹", "").replace("Rs.", "").strip()
    if not s or s in ("-", "--", "NA", "N/A"):
        return Decimal("0.00")
    try:
        return Decimal(s).quantize(Decimal("0.01"))
    except InvalidOperation:
        return Decimal("0.00")


def _clean(val: Any) -> str:
    if val is None:
        return ""
    return re.sub(r"\s+", " ", str(val)).strip()


def _parse_date(val: Any) -> Optional[str]:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date().isoformat()
    s = _clean(val)
    if not s or s in ("-", "--"):
        return None
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%b-%Y", "%d-%b-%y", "%d/%m/%y", "%d-%m-%y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _fy_from_date(iso_date: str) -> str:
    d = datetime.strptime(iso_date, "%Y-%m-%d").date()
    yr = d.year if d.month >= 4 else d.year - 1
    return f"FY {yr}-{(yr + 1) % 100:02d}"


def _norm_fy(raw: str, fallback_date: Optional[str] = None) -> str:
    s = _clean(raw)
    m = re.search(r"(\d{4})\s*[-/]\s*(\d{2,4})", s)
    if m:
        y1 = int(m.group(1))
        y2 = int(m.group(2))
        return f"FY {y1}-{y2 % 100:02d}"
    if fallback_date:
        return _fy_from_date(fallback_date)
    return "Unknown FY"


def _classify_epf_tx(particulars: str, tx_type_hint: str = "", is_withdrawal: bool = False) -> str:
    u = particulars.upper()
    hint = tx_type_hint.upper()
    if "OPENING" in u or u == "OB":
        return "OPENING"
    if "CLOSING" in u or u == "CB":
        return "CLOSING"
    if "TRANSFER IN" in u or "TRRN" in u and "IN" in u or "VDR" in u or "TRF IN" in u or "TRANSFER-IN" in u:
        return "TRANSFER_IN"
    if "TRANSFER OUT" in u or "TRANSFER TO" in u or "TRF OUT" in u or "TRANSFER-OUT" in u or "FORM 13" in u or "PARA 43" in u:
        return "TRANSFER_OUT"
    if any(k in u for k in ("INT.", "INTEREST", "INT UPDATED", "INT CREDITED")):
        return "INTEREST"
    if (
        is_withdrawal
        or "DR" == hint
        or any(k in u for k in ("WITHDRAWAL", "ADVANCE", "FORM 31", "FORM 19", "SETTLED", "CLAIM", "PARA 68"))
    ):
        return "WITHDRAWAL"
    return "CONTRIBUTION"


def _extract_meta_from_text(text: str, file_path: Path) -> Tuple[Optional[str], str, str, Optional[str]]:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    uan = None
    m_uan = re.search(r"\bUAN\b\s*[:\-]?\s*(\d{12})\b", text, re.I)
    if m_uan:
        uan = m_uan.group(1)

    member_id = "UNKNOWN_MEMBER"
    m_mem = re.search(r"(?:Member\s*Id(?:/Name)?|Member\s*ID)\s*[:\-]?\s*([A-Z0-9/\-]{6,30})", text, re.I)
    if m_mem:
        member_id = _clean(m_mem.group(1)).split()[0]
    else:
        m_mem2 = re.search(r"\b([A-Z]{2,5}/[A-Z]{3}/\d{5,8}/\d{3}/\d{5,8}|[A-Z]{5}\d{10,20})\b", text)
        if m_mem2:
            member_id = m_mem2.group(1)

    company = "EPF Establishment"
    # First check for "<EST_ID> / <COMPANY NAME>" pattern (handles wrapped lines around "Establishment ID/Name")
    m_est_line = re.search(
        r"\b[A-Z]{2,5}[A-Z0-9]{8,16}\s*/\s*([A-Z][A-Z0-9 &.,()\-]{3,})\n(?:[^\n]*Establishment[^\n]*\n)?([A-Z0-9 &.,()\-]{2,30})?",
        text,
    )
    if m_est_line:
        part1 = _clean(m_est_line.group(1))
        part2 = _clean(m_est_line.group(2)) if m_est_line.group(2) and "MEMBER" not in m_est_line.group(2).upper() else ""
        company = f"{part1} {part2}".strip()
    else:
        m_comp = re.search(
            r"(?:Establishment\s*ID/Name|Establishment\s*Name|Est\.?\s*Name|Company\s*Name|Employer)\s*[:\-]?\s*([^\n\r]+)",
            text,
            re.I,
        )
        if m_comp:
            raw_comp = re.sub(r"^[A-Z0-9]{10,20}\s*/\s*", "", _clean(m_comp.group(1)))
            company = re.sub(r"\s+(?:Establishment|Est\.?\s*Id|Member\s*Id|UAN).*$", "", raw_comp, flags=re.I)
        elif member_id != "UNKNOWN_MEMBER":
            company = f"Employer ({member_id})"
        else:
            company = file_path.stem

    fy_hint = None
    m_fy = re.search(r"(?:Financial\s*Year|FY)\s*[:\-]?\s*(\d{4}\s*[-/]\s*\d{2,4})", text, re.I)
    if m_fy:
        fy_hint = _norm_fy(m_fy.group(1))

    return uan, member_id, company[:100], fy_hint


class EpfPassbookParser(BasePlatformParser):
    """Parser for EPFO Passbook PDFs and EPF Excel/CSV statements across multiple years and employers."""

    platform_name = "EPF"
    folder_names = ("epf", "epfo", "pf", "epf passbook", "epf_passbook")
    supported_extensions = (".pdf", ".xlsx", ".xls", ".csv")

    def parse(self, file_path: Path) -> ParsedStatement:
        ext = file_path.suffix.lower()
        if ext == ".pdf":
            entries = self._parse_pdf(file_path)
        else:
            entries = self._parse_tabular(file_path)

        dates = sorted(e["transaction_date"] for e in entries if e.get("transaction_date"))
        return ParsedStatement(
            statement_type="epf_passbook",
            epf_entries=entries,
            period_start=dates[0] if dates else None,
            period_end=dates[-1] if dates else None,
        )

    def _parse_pdf(self, file_path: Path) -> List[Dict[str, Any]]:
        entries: List[Dict[str, Any]] = []
        with pdfplumber.open(file_path) as pdf:
            full_text = "\n".join((p.extract_text() or "") for p in pdf.pages[:2])
            uan, member_id, company, fy_hint = _extract_meta_from_text(full_text, file_path)

            for page in pdf.pages:
                p_text = page.extract_text() or ""
                p_uan, p_mem, p_comp, p_fy = _extract_meta_from_text(p_text, file_path)
                if p_uan:
                    uan = p_uan
                if p_mem != "UNKNOWN_MEMBER":
                    member_id = p_mem
                if p_comp and not p_comp.startswith("Employer (") and p_comp != file_path.stem:
                    company = p_comp
                if p_fy:
                    fy_hint = p_fy

                for tbl in page.extract_tables() or []:
                    if not tbl or len(tbl) < 2:
                        continue
                    hdr_idx: Optional[int] = None
                    col_map: Dict[str, int] = {}
                    for ri in range(min(6, len(tbl))):
                        row_cells = [_clean(c).lower() for c in tbl[ri]]
                        # Also combine with next row if it's a 2-row merged EPFO header (propagating merged parent spans across empty cells)
                        next_cells = [_clean(c).lower() for c in tbl[ri + 1]] if ri + 1 < len(tbl) else []
                        expanded_top: List[str] = []
                        last_top = ""
                        for ci in range(max(len(row_cells), len(next_cells))):
                            cur = row_cells[ci] if ci < len(row_cells) else ""
                            nxt = next_cells[ci] if ci < len(next_cells) else ""
                            if cur:
                                last_top = cur
                                expanded_top.append(cur)
                            elif nxt and last_top:
                                expanded_top.append(last_top)
                            else:
                                expanded_top.append("")
                        combined = [
                            f"{expanded_top[ci]} {next_cells[ci] if ci < len(next_cells) else ''}".strip()
                            for ci in range(len(expanded_top))
                        ]
                        joined = " ".join(combined)
                        if ("particular" in joined or "description" in joined) and (
                            "employee" in joined or re.search(r"\bee\b", joined) or "deposit" in joined
                        ) and (re.search(r"\b(wage|date|type)\b", joined) or "deposit" in joined):
                            tmp_map: Dict[str, int] = {}
                            has_pension_word = "pension" in joined
                            for ci, c in enumerate(combined):
                                if "wage" in c and "month" in c and "wage_month" not in tmp_map:
                                    tmp_map["wage_month"] = ci
                                elif re.search(r"\b(date|txn)\b", c) and "date" not in tmp_map:
                                    tmp_map["date"] = ci
                                elif re.search(r"\b(type|cr/dr)\b", c) and "tx_hint" not in tmp_map:
                                    tmp_map["tx_hint"] = ci
                                elif ("particular" in c or "description" in c) and "particulars" not in tmp_map:
                                    tmp_map["particulars"] = ci
                                elif "withdraw" in c and ("ee" in c or "employee" in c) and "ee_wdl" not in tmp_map:
                                    tmp_map["ee_wdl"] = ci
                                elif "withdraw" in c and ("er" in c or "employer" in c) and "er_wdl" not in tmp_map:
                                    tmp_map["er_wdl"] = ci
                                elif ("employee" in c or c.startswith("ee")) and "balance" not in c and "ee_dep" not in tmp_map:
                                    tmp_map["ee_dep"] = ci
                                elif ("employer" in c or c.startswith("er")) and "balance" not in c and "er_dep" not in tmp_map:
                                    tmp_map["er_dep"] = ci
                                elif (
                                    ("pension" in c if has_pension_word else re.search(r"\beps\b", c))
                                    and "balance" not in c
                                    and "wages" not in c
                                    and "eps" not in tmp_map
                                ):
                                    tmp_map["eps"] = ci

                            if "particulars" in tmp_map and ("ee_dep" in tmp_map or "er_dep" in tmp_map):
                                col_map = tmp_map
                                next_joined = " ".join(next_cells)
                                hdr_idx = ri + 1 if any(k in next_joined for k in ("employee", "employer", "pension", "date")) else ri
                                break

                    if hdr_idx is None or "particulars" not in col_map:
                        continue

                    for row in tbl[hdr_idx + 1 :]:
                        cells = [_clean(c) for c in row]
                        c0 = cells[0] if cells else ""
                        part = cells[col_map["particulars"]] if col_map["particulars"] < len(cells) else ""
                        # Handle summary/interest rows like "Int. Updated upto 31/03/2017" in col 0
                        if not part and c0:
                            part = c0
                        if not part:
                            continue
                        u_part = part.upper()
                        if any(skip in u_part for skip in ("TOTAL CONTRIBUTION", "TOTAL TRANSFER", "TOTAL WITHDRAWAL", "CLOSING BALANCE", "OB INT", "GRAND TOTAL")):
                            continue

                        dt = _parse_date(cells[col_map["date"]]) if "date" in col_map and col_map["date"] < len(cells) else None
                        if not dt:
                            m_dt = re.search(r"(\d{2}[/-]\d{2}[/-]\d{4})", part)
                            if m_dt:
                                dt = _parse_date(m_dt.group(1))
                        wage_m = cells[col_map["wage_month"]] if "wage_month" in col_map and col_map["wage_month"] < len(cells) else ""
                        if not dt and wage_m:
                            for fmt in ("%b-%Y", "%b %Y", "%m-%Y", "%Y-%m"):
                                try:
                                    dt = datetime.strptime(wage_m, fmt).date().replace(day=1).isoformat()
                                    break
                                except ValueError:
                                    continue
                        if not dt:
                            m_mmyyyy = re.search(r"\b(0[1-9]|1[0-2])(19\d{2}|20\d{2})\b", part)
                            if m_mmyyyy:
                                dt = f"{m_mmyyyy.group(2)}-{m_mmyyyy.group(1)}-01"
                                if not wage_m:
                                    wage_m = f"{m_mmyyyy.group(1)}-{m_mmyyyy.group(2)}"
                        if not dt:
                            continue

                        hint = cells[col_map["tx_hint"]] if "tx_hint" in col_map and col_map["tx_hint"] < len(cells) else ""
                        ee_dep = _dec(cells[col_map["ee_dep"]]) if "ee_dep" in col_map and col_map["ee_dep"] < len(cells) else Decimal("0.00")
                        er_dep = _dec(cells[col_map["er_dep"]]) if "er_dep" in col_map and col_map["er_dep"] < len(cells) else Decimal("0.00")
                        eps = _dec(cells[col_map["eps"]]) if "eps" in col_map and col_map["eps"] < len(cells) else Decimal("0.00")
                        ee_wdl = _dec(cells[col_map["ee_wdl"]]) if "ee_wdl" in col_map and col_map["ee_wdl"] < len(cells) else Decimal("0.00")
                        er_wdl = _dec(cells[col_map["er_wdl"]]) if "er_wdl" in col_map and col_map["er_wdl"] < len(cells) else Decimal("0.00")

                        tx_type = _classify_epf_tx(part, hint, is_withdrawal=(ee_wdl > 0 or er_wdl > 0))
                        if tx_type in ("OPENING", "CLOSING"):
                            continue
                        if tx_type in ("WITHDRAWAL", "TRANSFER_OUT") and ee_wdl == 0 and er_wdl == 0 and (ee_dep != 0 or er_dep != 0):
                            ee_wdl, er_wdl = abs(ee_dep), abs(er_dep)
                            ee_dep, er_dep = Decimal("0.00"), Decimal("0.00")
                        elif ee_dep < 0 or er_dep < 0:
                            ee_wdl, er_wdl = abs(min(Decimal("0.00"), ee_dep)), abs(min(Decimal("0.00"), er_dep))
                            ee_dep, er_dep = max(Decimal("0.00"), ee_dep), max(Decimal("0.00"), er_dep)

                        entries.append(
                            {
                                "uan": uan,
                                "member_id": member_id,
                                "company_name": company,
                                "financial_year": fy_hint or _fy_from_date(dt),
                                "wage_month": wage_m if wage_m != part else None,
                                "transaction_date": dt,
                                "particulars": part,
                                "tx_type": tx_type,
                                "ee_deposit": ee_dep,
                                "er_deposit": er_dep,
                                "eps_contribution": eps,
                                "ee_withdrawal": ee_wdl,
                                "er_withdrawal": er_wdl,
                                "ee_balance": Decimal("0.00"),
                                "er_balance": Decimal("0.00"),
                                "pension_balance": Decimal("0.00"),
                            }
                        )
        return entries

    def _load_rows(self, file_path: Path) -> List[List[Any]]:
        ext = file_path.suffix.lower()
        if ext == ".csv":
            return list(csv.reader(file_path.read_text(encoding="utf-8-sig", errors="replace").splitlines()))
        if ext == ".xlsx":
            wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
            ws = wb.active
            rows = [list(r) for r in ws.iter_rows(values_only=True)]
            wb.close()
            return rows
        if ext == ".xls":
            wb = xlrd.open_workbook(str(file_path))
            sh = wb.sheet_by_index(0)
            return [sh.row_values(r) for r in range(sh.nrows)]
        return []

    def _parse_tabular(self, file_path: Path) -> List[Dict[str, Any]]:
        rows = self._load_rows(file_path)
        if not rows:
            return []

        top_text = "\n".join(" ".join(_clean(c) for c in r) for r in rows[:15])
        uan, member_id, company, fy_hint = _extract_meta_from_text(top_text, file_path)

        hdr_idx: Optional[int] = None
        col_map: Dict[str, int] = {}
        for ri, row in enumerate(rows[:25]):
            cells = [_clean(c).lower() for c in row]
            joined = " ".join(cells)
            if ("particular" in joined or "description" in joined) and (
                "date" in joined or "wage" in joined or "employee" in joined or "ee" in joined
            ):
                hdr_idx = ri
                for ci, c in enumerate(cells):
                    if "uan" in c and "uan" not in col_map:
                        col_map["uan"] = ci
                    elif ("member" in c or "member_id" in c) and "member_id" not in col_map:
                        col_map["member_id"] = ci
                    elif ("company" in c or "establishment" in c or "employer" in c) and "company" not in col_map:
                        col_map["company"] = ci
                    elif ("financial" in c or c == "fy") and "fy" not in col_map:
                        col_map["fy"] = ci
                    elif "wage" in c and "wage_month" not in col_map:
                        col_map["wage_month"] = ci
                    elif ("date" in c) and "date" not in col_map:
                        col_map["date"] = ci
                    elif ("particular" in c or "description" in c) and "particulars" not in col_map:
                        col_map["particulars"] = ci
                    elif ("type" in c or "tx_type" in c) and "tx_type" not in col_map:
                        col_map["tx_type"] = ci
                    elif ("withdraw" in c and ("ee" in c or "employee" in c)) and "ee_wdl" not in col_map:
                        col_map["ee_wdl"] = ci
                    elif ("withdraw" in c and ("er" in c or "employer" in c)) and "er_wdl" not in col_map:
                        col_map["er_wdl"] = ci
                    elif ("employee" in c or c in ("ee", "ee_deposit", "ee share")) and "ee_dep" not in col_map:
                        col_map["ee_dep"] = ci
                    elif ("employer" in c or c in ("er", "er_deposit", "er share")) and "er_dep" not in col_map:
                        col_map["er_dep"] = ci
                    elif ("pension" in c or "eps" in c) and "eps" not in col_map:
                        col_map["eps"] = ci
                break

        if hdr_idx is None or "particulars" not in col_map or ("ee_dep" not in col_map and "er_dep" not in col_map):
            return []

        entries: List[Dict[str, Any]] = []
        for row in rows[hdr_idx + 1 :]:
            cells = [_clean(c) for c in row]
            if not any(cells):
                continue
            part = cells[col_map["particulars"]] if col_map["particulars"] < len(cells) else ""
            if not part or "TOTAL" in part.upper():
                continue

            dt = _parse_date(cells[col_map["date"]]) if "date" in col_map and col_map["date"] < len(cells) else None
            if not dt:
                continue

            r_uan = (cells[col_map["uan"]] if "uan" in col_map and col_map["uan"] < len(cells) else "") or uan
            r_mem = (cells[col_map["member_id"]] if "member_id" in col_map and col_map["member_id"] < len(cells) else "") or member_id
            r_comp = (cells[col_map["company"]] if "company" in col_map and col_map["company"] < len(cells) else "") or company
            r_fy_raw = cells[col_map["fy"]] if "fy" in col_map and col_map["fy"] < len(cells) else ""
            r_fy = _norm_fy(r_fy_raw, dt) if r_fy_raw else (fy_hint or _fy_from_date(dt))
            r_wm = cells[col_map["wage_month"]] if "wage_month" in col_map and col_map["wage_month"] < len(cells) else ""
            r_type_hint = cells[col_map["tx_type"]] if "tx_type" in col_map and col_map["tx_type"] < len(cells) else ""

            ee_dep = _dec(cells[col_map["ee_dep"]]) if "ee_dep" in col_map and col_map["ee_dep"] < len(cells) else Decimal("0.00")
            er_dep = _dec(cells[col_map["er_dep"]]) if "er_dep" in col_map and col_map["er_dep"] < len(cells) else Decimal("0.00")
            eps = _dec(cells[col_map["eps"]]) if "eps" in col_map and col_map["eps"] < len(cells) else Decimal("0.00")
            ee_wdl = _dec(cells[col_map["ee_wdl"]]) if "ee_wdl" in col_map and col_map["ee_wdl"] < len(cells) else Decimal("0.00")
            er_wdl = _dec(cells[col_map["er_wdl"]]) if "er_wdl" in col_map and col_map["er_wdl"] < len(cells) else Decimal("0.00")

            tx_type = _classify_epf_tx(part, r_type_hint, is_withdrawal=(ee_wdl > 0 or er_wdl > 0))
            if tx_type in ("OPENING", "CLOSING"):
                continue
            if tx_type in ("WITHDRAWAL", "TRANSFER_OUT") and ee_wdl == 0 and er_wdl == 0 and (ee_dep != 0 or er_dep != 0):
                ee_wdl, er_wdl = abs(ee_dep), abs(er_dep)
                ee_dep, er_dep = Decimal("0.00"), Decimal("0.00")

            entries.append(
                {
                    "uan": r_uan or None,
                    "member_id": r_mem,
                    "company_name": r_comp,
                    "financial_year": r_fy,
                    "wage_month": r_wm or None,
                    "transaction_date": dt,
                    "particulars": part,
                    "tx_type": tx_type,
                    "ee_deposit": ee_dep,
                    "er_deposit": er_dep,
                    "eps_contribution": eps,
                    "ee_withdrawal": ee_wdl,
                    "er_withdrawal": er_wdl,
                    "ee_balance": Decimal("0.00"),
                    "er_balance": Decimal("0.00"),
                    "pension_balance": Decimal("0.00"),
                }
            )
        return entries


register_parser(EpfPassbookParser())
