"""Invoice records, calendar rules and monthly billing."""

from __future__ import annotations

import calendar
import re
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from reportlab.platypus import LayoutError

from .costs import Costs, Profit
from .schema import InvoiceSpec

MONTH_NAMES = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]
MONTHS = [month[:3] for month in MONTH_NAMES]
DOCUMENT_ERRORS = (OSError, ValueError, TypeError, KeyError, RuntimeError, ArithmeticError, LayoutError)


def display_date(value: date) -> str:
    return f"{value.day:02} {MONTHS[value.month - 1]} {value.year:04}"


def billing_month(value: date) -> str:
    return f"{MONTH_NAMES[value.month - 1]} {value.year}"


def payment_note(number: str, paid: bool = False) -> str:
    if paid:
        return "Payment received in full. This invoice serves as a receipt."
    return f"Please reference invoice {number} when making your payment."


def is_default_note(text: str, number: str) -> bool:
    return text.strip() in {"", payment_note(number), payment_note(number, paid=True)}


def parse_date(value: str) -> date:
    try:
        day, month, year = value.strip().split()
        return date(int(year), MONTHS.index(month.title()[:3]) + 1, int(day))
    except ValueError:
        return date.fromisoformat(value)


def next_month(value: date) -> date:
    year = value.year + int(value.month == 12)
    month = value.month % 12 + 1
    return date(year, month, min(value.day, calendar.monthrange(year, month)[1]))


def monthly_copy(record: Record, number: str) -> dict:
    """Roll one monthly billing period forward, including English date ranges in service lines."""
    spec = record.spec
    issue = next_month(parse_date(spec.issue_date))
    terms = parse_date(spec.due_date) - parse_date(spec.issue_date)
    period = parse_date("01 " + spec.billing_period)
    following = next_month(period)
    last = calendar.monthrange(following.year, following.month)[1]
    full = billing_month(following)
    short = display_date(following)[3:]
    previous = display_date(period)[3:]
    month = MONTHS[period.month - 1]
    previous_last = calendar.monthrange(period.year, period.month)[1]
    dates = re.compile(
        rf"\b(\d{{1,2}}) {month}(?: {period.year})?\s*[-\u2013]\s*(\d{{1,2}}) {month} {period.year}\b"
    )

    def shift_range(match: re.Match) -> str:
        start, end = map(int, match.groups())
        if not 1 <= start <= end <= previous_last or start > last:
            raise ValueError("Review the service dates before repeating this invoice.")
        end = last if end == previous_last else min(end, last)
        return f"{start:02} {MONTHS[following.month - 1]} - {end:02} {short}"

    def shift(text: str) -> str:
        result = dates.sub(shift_range, text)
        return result.replace(spec.billing_period, full).replace(previous, short)

    raw = deepcopy(record.raw)
    raw.update(
        invoiceNumber=number,
        billingPeriod=full,
        issueDate=display_date(issue),
        dueDate=display_date(issue + terms),
        paid=False,
        paidDate="",
        paidAmount=0,
        notes=payment_note(number),
    )
    for key in ("amountInWords", "status", "poNumber"):
        raw.pop(key, None)
    for item in raw["items"]:
        for key in ("period", "unit", "title", "description", "section"):
            if key in item:
                item[key] = shift(item[key])
        if "details" in item:
            item["details"] = [shift(text) for text in item["details"]]
    if (
        spec.discount_after_vat
        and "matchVat" not in raw
        and not spec.discount_percent
        and spec.totals.vat_amount
        and spec.totals.discount == spec.totals.vat_amount
    ):
        raw["matchVat"] = True
    return raw


@dataclass
class Record:
    path: Path
    raw: dict
    spec: InvoiceSpec
    costs: Costs = field(default_factory=Costs, repr=False)
    profile: dict | None = field(default=None, repr=False)

    @property
    def profit(self) -> Profit | None:
        totals = self.spec.totals
        return Profit.calculate(self.costs, totals.grand_total, totals.paid_amount)

    @property
    def client_id(self) -> str:
        return self.path.parent.parent.name

    @property
    def pdf_path(self) -> Path:
        return self.path.with_name(self.spec.safe_filename + ".pdf")

    @property
    def status(self) -> str:
        if self.spec.is_paid or (self.spec.totals.grand_total and not self.spec.totals.balance_due):
            return "Paid"
        return "Partial" if self.spec.totals.paid_amount else "Unpaid"
