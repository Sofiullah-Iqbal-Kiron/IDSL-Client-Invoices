"""BDT currency formatting and official amount-in-words conversion."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

_ONES = [
    "",
    "One",
    "Two",
    "Three",
    "Four",
    "Five",
    "Six",
    "Seven",
    "Eight",
    "Nine",
    "Ten",
    "Eleven",
    "Twelve",
    "Thirteen",
    "Fourteen",
    "Fifteen",
    "Sixteen",
    "Seventeen",
    "Eighteen",
    "Nineteen",
]
_TENS = [
    "",
    "",
    "Twenty",
    "Thirty",
    "Forty",
    "Fifty",
    "Sixty",
    "Seventy",
    "Eighty",
    "Ninety",
]


def to_decimal(value: float | str | Decimal, *, field_name: str = "amount") -> Decimal:
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid numeric value for '{field_name}': {value!r}") from exc
    if not dec.is_finite():
        raise ValueError(f"Non-finite numeric value for '{field_name}': {value!r}")
    if abs(dec) >= Decimal(1_000_000_000_000_000):
        raise ValueError(f"'{field_name}' must be below one quadrillion.")
    return dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def format_bdt(value: float | str | Decimal, *, with_code: bool = True) -> str:
    d = to_decimal(value)
    sign = "-" if d < 0 else ""
    body = f"{abs(d):,.2f}"
    return f"{sign}BDT {body}" if with_code else f"{sign}{body}"


def _int_to_words(n: int) -> str:
    if n == 0:
        return "Zero"
    if n < 0:
        return f"Minus {_int_to_words(-n)}"

    def under_1000(num: int) -> str:
        parts: list[str] = []
        if num >= 100:
            parts.append(f"{_ONES[num // 100]} Hundred")
            num %= 100
        if num >= 20:
            t, r = divmod(num, 10)
            parts.append(f"{_TENS[t]}-{_ONES[r]}" if r else _TENS[t])
        elif num > 0:
            parts.append(_ONES[num])
        return " ".join(parts)

    scales = [
        (1_000_000_000_000, "Trillion"),
        (1_000_000_000, "Billion"),
        (1_000_000, "Million"),
        (1_000, "Thousand"),
        (1, ""),
    ]
    words: list[str] = []
    rem = n
    for divisor, label in scales:
        chunk, rem = divmod(rem, divisor)
        if chunk:
            words.append(f"{under_1000(chunk)} {label}".strip())
    return " ".join(words)


def bdt_to_words(value: float | str | Decimal) -> str:
    """Convert a BDT amount to official invoice words (always BDT)."""
    d = to_decimal(value)
    total_paisa = int((d * 100).to_integral_value(rounding=ROUND_HALF_UP))
    taka, paisa = divmod(abs(total_paisa), 100)
    prefix = "Minus " if total_paisa < 0 else ""
    taka_words = _int_to_words(taka)
    if paisa:
        return f"{prefix}BDT {taka_words} and {_int_to_words(paisa)} Paisa Only"
    return f"{prefix}BDT {taka_words} Only"
