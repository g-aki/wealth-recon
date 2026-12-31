"""Shared PII masking helpers for identifiers, PANs, and preview payloads."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional


def mask_pan(value: Optional[str]) -> Optional[str]:
    """Mask PAN keeping only last 4 characters (e.g., XXXXX1234X -> XXXXXX234X)."""
    if not value:
        return None
    cleaned = re.sub(r"\s+", "", value.strip().upper())
    if len(cleaned) <= 4:
        return "X" * len(cleaned)
    return ("X" * (len(cleaned) - 4)) + cleaned[-4:]


def mask_identifier(value: Optional[str], visible_tail: int = 4) -> Optional[str]:
    """Mask sensitive IDs (bank account, UAN, employee code, PF/member ID) keeping only tail."""
    if not value:
        return None
    cleaned = str(value).strip()
    if not cleaned:
        return None
    if cleaned.upper() == "UNKNOWN":
        return "UNKNOWN"
    if len(cleaned) <= visible_tail:
        return "X" * len(cleaned)
    return ("X" * (len(cleaned) - visible_tail)) + cleaned[-visible_tail:]


_MASKED_ID_RE = re.compile(r"^X{4,}[A-Za-z0-9/\-]{0,4}$")


def is_masked_identifier(value: Optional[str]) -> bool:
    """Return True if value looks like output from mask_identifier()."""
    if not value:
        return False
    cleaned = str(value).strip()
    return bool(_MASKED_ID_RE.fullmatch(cleaned))


_OLD_MEMBER_ID_TEXT_RE = re.compile(r"(Old\s*Member\s*Id[-\s]*:\s*)([A-Z0-9/\-]+)", re.I)
_UAN_TEXT_RE = re.compile(r"(UAN[-\s:]*)(\d{10,14})\b", re.I)
_SLASH_MEMBER_ID_RE = re.compile(r"\b([A-Z]{2}/[A-Z]{3}/\d{5,10}/\d{3}/\d{5,10})\b")
_COMPACT_MEMBER_ID_RE = re.compile(r"\b([A-Z]{5}\d{10,20}(?:/[A-Z0-9]+)?)\b")


def mask_epf_particulars(text: Optional[str]) -> str:
    """Mask EPF member IDs and UANs embedded inside free-text particulars."""
    if not text:
        return ""
    masked = _OLD_MEMBER_ID_TEXT_RE.sub(
        lambda m: f"{m.group(1)}{mask_identifier(m.group(2)) or m.group(2)}",
        str(text),
    )
    masked = _UAN_TEXT_RE.sub(
        lambda m: f"{m.group(1)}{mask_identifier(m.group(2)) or m.group(2)}",
        masked,
    )
    masked = _SLASH_MEMBER_ID_RE.sub(
        lambda m: mask_identifier(m.group(1)) or m.group(1),
        masked,
    )
    masked = _COMPACT_MEMBER_ID_RE.sub(
        lambda m: mask_identifier(m.group(1)) or m.group(1),
        masked,
    )
    return masked


def mask_epf_entries_for_output(entries: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Return shallow copies of EPF entries with UAN, member_id, and embedded particulars IDs masked."""
    masked: List[Dict[str, Any]] = []
    for entry in entries:
        item = dict(entry)
        if item.get("uan"):
            item["uan"] = mask_identifier(str(item["uan"])) or ""
        if item.get("member_id"):
            item["member_id"] = mask_identifier(str(item["member_id"])) or ""
        if item.get("particulars"):
            item["particulars"] = mask_epf_particulars(str(item["particulars"]))
        masked.append(item)
    return masked


def mask_balance_sheet_item_for_output(item: Dict[str, Any]) -> Dict[str, Any]:
    """Return a shallow copy of a balance sheet item with account_or_policy_no masked."""
    out = dict(item)
    raw_acct = out.get("account_or_policy_no")
    has_acct = bool(raw_acct and str(raw_acct).strip())
    out["has_account_or_policy_no"] = has_acct
    out["account_or_policy_no"] = mask_identifier(str(raw_acct)) if has_acct else None
    return out
