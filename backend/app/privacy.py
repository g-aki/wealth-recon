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


def mask_epf_entries_for_output(entries: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Return shallow copies of EPF entries with UAN and member_id masked."""
    masked: List[Dict[str, Any]] = []
    for entry in entries:
        item = dict(entry)
        if item.get("uan"):
            item["uan"] = mask_identifier(str(item["uan"])) or ""
        if item.get("member_id"):
            item["member_id"] = mask_identifier(str(item["member_id"])) or ""
        masked.append(item)
    return masked
