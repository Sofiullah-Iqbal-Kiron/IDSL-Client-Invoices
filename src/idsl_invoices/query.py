"""Search and filter rules shared by the desktop register and automation commands."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from functools import cached_property

from .billing import Record, parse_date

DATE_FIELDS = {"issued": "issue_date", "due": "due_date", "paid": "paid_date"}
AMOUNT_FIELDS = {"total": "grand_total", "balance": "balance_due", "received": "paid_amount"}


def overdue(record: Record, today: date | None = None) -> bool:
    return record.spec.totals.balance_due > 0 and parse_date(record.spec.due_date) < (today or date.today())


def client_fields(key: str, profile: dict) -> dict[str, str]:
    return {
        "client": f"{key} {profile.get('name', '')}",
        "contact": " ".join(
            str(profile.get(k, ""))
            for k in ("attention", "phone", "phoneWhatsApp", "email", "website", "taxId")
        ),
        "address": " ".join(profile.get("addressLines", [])),
    }


def invoice_fields(record: Record) -> dict[str, str]:
    spec = record.spec
    totals = spec.totals
    items = []
    for item in spec.items:
        items.extend(
            [item.title, item.category, item.section, item.description, item.period_or_unit, *item.details]
        )
    return {
        **client_fields(
            record.client_id,
            {
                "name": spec.client.name,
                "attention": spec.client.attention,
                "phone": spec.client.phone,
                "email": spec.client.email,
                "website": spec.client.website,
                "taxId": spec.client.bin_or_tin,
                "addressLines": spec.client.address_lines,
            },
        ),
        "invoice": spec.invoice_number,
        "project": spec.project,
        "period": spec.billing_period,
        "ref": spec.po_number,
        "status": record.status,
        "item": " ".join(items),
        "note": spec.notes,
        "date": f"{spec.issue_date} {spec.due_date} {spec.paid_date}",
        "amount": " ".join(
            f"{n} {n:,.2f}" for n in (totals.grand_total, totals.balance_due, totals.paid_amount)
        ),
    }


def terms(query: str) -> list[tuple[bool, str, str]]:
    """Preserve quoted phrases, field selectors and minus-prefixed exclusions."""
    tokens = re.findall(r'(?:[^\s"]+|"[^"]*"?)+', query.casefold())
    result = []
    for token in tokens:
        exclude = token.startswith("-")
        field, separator, value = token.removeprefix("-").replace('"', "").partition(":")
        if not separator:
            field, value = "", field
        if value:
            result.append((exclude, field, value))
    return result


def matches(fields: dict[str, str], tokens: list[tuple[bool, str, str]]) -> bool:
    for exclude, field, value in tokens:
        if field in fields:
            field_value = fields[field].casefold()
            found = field_value == value if field == "status" else value in field_value
        else:
            needle = f"{field}:{value}" if field else value
            found = any(needle in text.casefold() for text in fields.values())
        if found == exclude:
            return False
    return True


@dataclass(frozen=True)
class Ranges:
    date_field: str = "issued"
    start: date | None = None
    end: date | None = None
    amount_field: str = "total"
    minimum: Decimal | None = None
    maximum: Decimal | None = None

    def __post_init__(self):
        if self.start and self.end and self.start > self.end:
            raise ValueError("The end date must be on or after the start date.")
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise ValueError("Maximum amount must be at least the minimum amount.")

    def active_count(self) -> int:
        return int(bool(self.start or self.end)) + int(self.minimum is not None or self.maximum is not None)

    def accepts_date(self, record: Record) -> bool:
        if self.start or self.end:
            value = getattr(record.spec, DATE_FIELDS[self.date_field])
            if not value:
                return False
            day = parse_date(value)
            if (self.start and day < self.start) or (self.end and day > self.end):
                return False
        return True

    def accepts_amount(self, amount: Decimal | None) -> bool:
        if amount is None:
            return self.minimum is None and self.maximum is None
        return (self.minimum is None or amount >= self.minimum) and (
            self.maximum is None or amount <= self.maximum
        )

    def accepts(self, record: Record) -> bool:
        amount = getattr(record.spec.totals, AMOUNT_FIELDS[self.amount_field])
        return self.accepts_date(record) and self.accepts_amount(amount)


SORT_KEYS = ("client", "invoice", "issued", "due", "total", "status", "balance", "received", "paid")


def sort_value(record: Record, key: str):
    spec = record.spec
    if key in DATE_FIELDS:
        value = getattr(spec, DATE_FIELDS[key])
        return (parse_date(value) if value else date.min, spec.invoice_number)
    if key in AMOUNT_FIELDS:
        return getattr(spec.totals, AMOUNT_FIELDS[key])
    return {"client": spec.client.name, "invoice": spec.invoice_number, "status": record.status}[
        key
    ].casefold()


@dataclass(frozen=True)
class InvoiceQuery:
    search: str = ""
    client: str = ""
    status: str = "all"
    month: str = ""
    ranges: Ranges = Ranges()

    @cached_property
    def tokens(self):
        return terms(self.search)

    def accepts(self, record: Record, fields: dict[str, str] | None = None) -> bool:
        if self.client and record.client_id != self.client:
            return False
        if self.status == "overdue":
            if not overdue(record):
                return False
        elif self.status != "all" and record.status.lower() != self.status:
            return False
        if self.month:
            issue = parse_date(record.spec.issue_date).isoformat()
            if self.month not in (issue[:4], issue[:7]):
                return False
        if not self.ranges.accepts(record):
            return False
        return not self.tokens or matches(fields or invoice_fields(record), self.tokens)
