"""Unit tests for EPF masked-identifier detection and repair CLI helpers."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.epf.repair_masked_ids import _can_replace_masked  # noqa: E402
from app.privacy import is_masked_identifier, mask_identifier  # noqa: E402


def test_is_masked_identifier():
    assert is_masked_identifier(mask_identifier("100000000001")) is True
    assert is_masked_identifier(mask_identifier("APHYD00000000000000001")) is True
    assert is_masked_identifier(mask_identifier("AB/CDE/1234")) is True
    assert is_masked_identifier("XXXX") is True

    assert is_masked_identifier("100000000001") is False
    assert is_masked_identifier("APHYD00000000000000001") is False
    assert is_masked_identifier("UNKNOWN") is False
    assert is_masked_identifier("") is False
    assert is_masked_identifier(None) is False
    assert is_masked_identifier("XXXX123456") is False


def test_can_replace_masked_requires_exact_mask_match():
    raw_mid = "APHYD00000000000000101"
    masked_mid = mask_identifier(raw_mid)

    assert _can_replace_masked(masked_mid, raw_mid) is True
    # Wrong employer with different tail -> refused
    assert _can_replace_masked(masked_mid, "KABNG00000000000000999") is False
    # Wrong length / different mask -> refused
    assert _can_replace_masked(masked_mid, "APHYD0000101") is False
    # Candidate is still masked -> refused
    assert _can_replace_masked(masked_mid, masked_mid) is False
    # Current DB value is already raw -> refused (never overwrite raw)
    assert _can_replace_masked(raw_mid, raw_mid) is False
