"""Client contact normalization for WhatsApp click-to-chat links."""

from __future__ import annotations

import re
import unicodedata


def whatsapp_number(phone: str) -> str:
    """Return international digits only. Local mobile numbers default to Bangladesh."""
    if not isinstance(phone, str) or not phone.strip():
        raise ValueError("Save a client phone or WhatsApp number first.")
    text = re.sub(r"[ ().\-\u00a0]", "", phone.strip())
    if not re.fullmatch(r"\+?\d+", text):
        raise ValueError("Enter one WhatsApp number without an extension.")
    digits = "".join(str(unicodedata.decimal(char)) for char in text.removeprefix("+"))
    if text.startswith("00"):
        digits = digits[2:]
    elif re.fullmatch(r"01[3-9][0-9]{8}", digits) and not text.startswith("+"):
        digits = "88" + digits
    elif not text.startswith("+") and not digits.startswith("880"):
        raise ValueError("Use a Bangladeshi mobile number or include + and the country code.")
    if not re.fullmatch(r"[1-9][0-9]{7,14}", digits):
        raise ValueError("Check the country code and the number of digits.")
    if digits.startswith("880") and not re.fullmatch(r"880(?:1[3-9][0-9]{8}|[2-9][0-9]{6,9})", digits):
        raise ValueError("Check the Bangladesh number. For a mobile, use 01 followed by nine digits.")
    return digits
