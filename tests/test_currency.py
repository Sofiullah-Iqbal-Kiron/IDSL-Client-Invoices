"""Tests for BDT currency formatting and amount-in-words conversion."""

from __future__ import annotations

import pytest

from idsl_invoices.currency import bdt_to_words, format_bdt, to_decimal


def test_format_bdt_standard_and_negative() -> None:
    assert format_bdt(2882) == "BDT 2,882.00"
    assert format_bdt("66850.5") == "BDT 66,850.50"
    assert format_bdt(-1500) == "-BDT 1,500.00"
    assert format_bdt(2882, with_code=False) == "2,882.00"


def test_bdt_to_words_common_amounts() -> None:
    assert bdt_to_words(0) == "BDT Zero Only"
    assert bdt_to_words(2882.00) == "BDT Two Thousand Eight Hundred Eighty-Two Only"
    assert bdt_to_words(66850.00) == "BDT Sixty-Six Thousand Eight Hundred Fifty Only"
    assert bdt_to_words(1250.75) == "BDT One Thousand Two Hundred Fifty and Seventy-Five Paisa Only"
    assert bdt_to_words(1_250_000.00) == "BDT One Million Two Hundred Fifty Thousand Only"
    assert bdt_to_words(1_000_000_000_000) == "BDT One Trillion Only"


def test_to_decimal_rejects_invalid_values() -> None:
    with pytest.raises(ValueError, match="Invalid numeric value"):
        to_decimal("not-a-number")
    with pytest.raises(ValueError, match="Non-finite"):
        to_decimal(float("inf"))
