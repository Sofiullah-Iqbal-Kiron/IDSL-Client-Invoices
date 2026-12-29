"""Calendar and client groups shared by the charts, plus client-facing invoice totals."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from .billing import Record, billing_month, parse_date
from .query import overdue

PERIODS = {"client": "By client", "month": "Monthly", "quarter": "Quarterly", "year": "Yearly"}
BILLING_METRICS = {
    "billed": "Total billed",
    "collected": "Collected",
    "outstanding": "Outstanding",
    "overdue": "Overdue",
}


def client_labels(records: Iterable[Record], profiles: dict[str, str] | None = None) -> dict[str, str]:
    """Keep clients with identical display names in separate groups."""
    clients = {r.client_id: r.spec.client.name for r in records}
    clients.update(profiles or {})
    counts = Counter(clients.values())
    return {key: name if counts[name] == 1 else f"{name} ({key})" for key, name in clients.items()}


def period_label(day: date, period: str) -> str:
    if period == "month":
        return billing_month(day)
    if period == "quarter":
        return f"Q{(day.month - 1) // 3 + 1} {day.year}"
    return str(day.year)


@dataclass(frozen=True)
class InvoiceGroup:
    key: str | int
    label: str
    records: tuple[Record, ...]

    def follows(self, earlier: InvoiceGroup) -> bool:
        return isinstance(self.key, int) and isinstance(earlier.key, int) and self.key == earlier.key + 1


def group_records(
    records: list[Record], period: str, profiles: dict[str, str] | None = None
) -> list[InvoiceGroup]:
    """Keep issue periods chronological and preserve unbilled clients in the directory."""
    labels: dict[str | int, str] = {}
    groups: dict[str | int, list[Record]] = {}
    if period == "client":
        labels.update(client_labels(records, profiles))
        groups = {key: [] for key in labels}
        for record in records:
            groups[record.client_id].append(record)
        order = sorted(groups, key=lambda key: labels[key].casefold())
    else:
        months = {"month": 1, "quarter": 3, "year": 12}[period]
        for record in records:
            day = parse_date(record.spec.issue_date)
            key = (day.year * 12 + day.month - 1) // months
            labels[key] = period_label(day, period)
            groups.setdefault(key, []).append(record)
        order = sorted(groups)
    return [InvoiceGroup(key, labels[key], tuple(groups[key])) for key in order]


def percentage(part: Decimal, total: Decimal) -> Decimal | None:
    return part * 100 / total if total else None


@dataclass(frozen=True)
class BillingTotals:
    billed: Decimal
    collected: Decimal
    outstanding: Decimal
    overdue: Decimal
    late_count: int

    def amounts(self) -> tuple[Decimal, ...]:
        return self.billed, self.collected, self.outstanding, self.overdue

    def rates(self) -> tuple[Decimal | None, Decimal | None]:
        return percentage(self.collected, self.billed), percentage(self.overdue, self.outstanding)


def billing_totals(records: Iterable[Record], *, today: date | None = None) -> BillingTotals:
    """Use current balances. A partially settled overdue bill contributes only its remainder."""
    today = today or date.today()
    billed = collected = outstanding = late = Decimal(0)
    late_count = 0
    for record in records:
        totals = record.spec.totals
        billed += totals.grand_total
        collected += totals.paid_amount
        outstanding += totals.balance_due
        if overdue(record, today):
            late += totals.balance_due
            late_count += 1
    return BillingTotals(billed, collected, outstanding, late, late_count)


@dataclass(frozen=True)
class BillingBucket(InvoiceGroup):
    totals: BillingTotals

    @property
    def summary(self) -> str:
        count = len(self.records)
        return f"{count} invoice{'s' if count != 1 else ''}   ·   {self.totals.late_count} overdue"

    def series(self, mode: str) -> tuple[Decimal | None, ...]:
        return self.totals.rates() if mode == "Rates" else self.totals.amounts()

    def changes(self, earlier: BillingBucket) -> tuple[Decimal, ...] | None:
        if not self.follows(earlier):
            return None
        pairs = zip(self.totals.amounts(), earlier.totals.amounts(), strict=True)
        return tuple(current - prior for current, prior in pairs)


def billing_buckets(
    records: list[Record],
    period: str,
    rank: str = "",
    *,
    profiles: dict[str, str] | None = None,
    today: date | None = None,
) -> list[BillingBucket]:
    today = today or date.today()
    points = [
        BillingBucket(group.key, group.label, group.records, billing_totals(group.records, today=today))
        for group in group_records(records, period, profiles)
    ]
    if period == "client" and rank:
        points.sort(key=lambda p: getattr(p.totals, rank), reverse=True)
    return points
