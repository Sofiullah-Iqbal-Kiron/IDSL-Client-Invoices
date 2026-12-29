"""Filtering, ordering and subtotals for the private IDSL report only."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal
from functools import cached_property

from .analytics import InvoiceGroup, client_labels, group_records, percentage, period_label
from .billing import Record, parse_date
from .costs import Profit
from .query import InvoiceQuery, Ranges, invoice_fields, sort_value

METRICS = {"cost": "IDSL cost", "billed_profit": "Billed profit", "collected_profit": "Collected profit"}
SORTS = {
    "issued": "Issue date",
    **METRICS,
    "client": "Client",
    "invoice": "Invoice number",
    "total": "Invoice total",
    "received": "Collected",
    "balance": "Balance due",
    "due": "Due date",
    "paid": "Payment date",
    "status": "Payment status",
}
GROUPS = {
    "": "No grouping",
    "client": "Client",
    "month": "Issue month",
    "quarter": "Issue quarter",
    "year": "Issue year",
    "period": "Billing period",
    "project": "Project",
    "status": "Payment status",
    "coverage": "Cost status",
    "billed_profit": "Billed result",
    "collected_profit": "Collected result",
}
OUTCOMES = {
    "": "All results",
    "recorded": "Recorded costs",
    "zero": "Zero cost",
    "billed_profit": "Billed profit",
    "billed_loss": "Billed loss",
    "billed_even": "Billed break-even",
    "collected_profit": "Collected profit",
    "collected_loss": "Collected loss",
    "collected_even": "Collected break-even",
}


def private_fields(record: Record) -> dict[str, str]:
    fields = invoice_fields(record)
    fields["expense"] = " ".join(f"{i.description} {i.amount}" for i in record.costs.items)
    fields["coverage"] = "recorded" if record.costs.items else "pending"
    profit = record.profit
    if profit:
        for key, value in zip(("cost", "billed", "collected"), profit.amounts(), strict=True):
            fields[key] = f"{value} {value:,.2f}"
    return fields


def value_for(record: Record, key: str):
    if key in METRICS:
        return getattr(record.profit, key, None)
    return sort_value(record, key)


def outcome(value: Decimal) -> str:
    if value > 0:
        return "profit"
    return "loss" if value < 0 else "even"


def group_label(record: Record, key: str) -> str:
    if not key:
        return ""
    if key in ("month", "quarter", "year"):
        return period_label(parse_date(record.spec.issue_date), key)
    if key in ("billed_profit", "collected_profit"):
        amount = value_for(record, key)
        if amount is None:
            return "Pending costs"
        return {"profit": "Profit", "loss": "Loss", "even": "Break-even"}[outcome(amount)]
    return {
        "period": record.spec.billing_period or "No billing period",
        "project": record.spec.project or "No project",
        "status": record.status,
        "coverage": "Recorded costs" if record.costs.items else "Pending costs",
    }[key]


@dataclass(frozen=True)
class ProfitQuery:
    search: str = ""
    client: str = ""
    status: str = "all"
    result: str = ""
    missing: bool = False
    ranges: Ranges = field(default_factory=lambda: Ranges(amount_field="cost"))
    sort: str = "issued"
    descending: bool = True
    group: str = ""
    year: int | None = None

    @cached_property
    def invoice_query(self) -> InvoiceQuery:
        return InvoiceQuery(self.search, self.client, self.status)

    def accepts(self, record: Record) -> bool:
        if self.year and parse_date(record.spec.issue_date).year != self.year:
            return False
        if not self.invoice_query.accepts(record, private_fields(record) if self.search else None):
            return False
        if not self.ranges.accepts_date(record):
            return False
        if not self.ranges.accepts_amount(value_for(record, self.ranges.amount_field)):
            return False
        profit = record.profit
        if self.missing:
            return profit is None
        if not self.result:
            return True
        if profit is None:
            return False
        if self.result == "recorded":
            return True
        if self.result == "zero":
            return profit.cost == 0
        basis, kind = self.result.split("_")
        return outcome(getattr(profit, basis + "_profit")) == kind

    def groups(self, records: Iterable[Record]) -> dict[str, list[Record]]:
        known, unknown = [], []
        for record in records:
            if self.accepts(record):
                value = value_for(record, self.sort)
                if value is None or (self.sort == "paid" and not record.spec.paid_date):
                    unknown.append(record)
                else:
                    known.append((value, record))
        known.sort(key=lambda pair: pair[0], reverse=self.descending)
        ordered = [r for _, r in known] + unknown
        labels = client_labels(ordered) if self.group == "client" else {}
        result = {}
        for record in ordered:
            name = labels[record.client_id] if labels else group_label(record, self.group)
            result.setdefault(name, []).append(record)
        return result


def summarize(records: Iterable[Record]) -> tuple[int, Profit | None]:
    profits = [profit for r in records if (profit := r.profit) is not None]
    totals = [sum(values) for values in zip(*(profit.amounts() for profit in profits), strict=True)]
    return len(profits), Profit(*totals) if profits else None


@dataclass(frozen=True)
class ProfitBucket(InvoiceGroup):
    """One client or issue period, including pending records for inspection."""

    tracked: int
    totals: Profit | None

    @property
    def summary(self) -> str:
        return f"Costs recorded for {self.tracked} of {len(self.records)}"

    def changes(self, earlier: ProfitBucket) -> tuple[Decimal, ...] | None:
        """Compare adjacent periods only when both have complete expense records."""
        if not self.follows(earlier) or not self.totals or not earlier.totals:
            return None
        if self.tracked != len(self.records) or earlier.tracked != len(earlier.records):
            return None
        pairs = zip(self.totals.amounts(), earlier.totals.amounts(), strict=True)
        return tuple(current - prior for current, prior in pairs)

    @cached_property
    def margins(self) -> tuple[Decimal | None, Decimal | None]:
        """Calculate from matched totals, so a small invoice cannot skew the average."""
        if not self.totals:
            return None, None

        def ratio(profit: Decimal) -> Decimal | None:
            revenue = self.totals.cost + profit
            return percentage(profit, revenue)

        return ratio(self.totals.billed_profit), ratio(self.totals.collected_profit)

    def series(self, mode: str) -> tuple[Decimal | None, ...]:
        if mode == "Coverage":
            return Decimal(self.tracked), Decimal(len(self.records) - self.tracked)
        if mode == "Margins":
            return self.margins
        return self.totals.amounts() if self.totals else (None, None, None)


def profit_buckets(records: list[Record], period: str, rank: str = "") -> list[ProfitBucket]:
    """Keep time in calendar order regardless of the invoice table's sort order."""
    points = [
        ProfitBucket(g.key, g.label, g.records, *summarize(g.records)) for g in group_records(records, period)
    ]
    if period != "client":
        return points
    if rank == "pending":
        points.sort(key=lambda p: len(p.records) - p.tracked, reverse=True)
    elif rank:
        points.sort(key=lambda p: (p.totals is None, -getattr(p.totals, rank, 0)))
    return points
