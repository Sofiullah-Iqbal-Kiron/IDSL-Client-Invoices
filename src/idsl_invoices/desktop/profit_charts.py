"""Chart controls specific to the private IDSL report."""

from __future__ import annotations

from typing import ClassVar

from ..billing import Record
from ..profit_query import METRICS, ProfitBucket, profit_buckets
from .chart_panel import ChartPanel
from .theme import colors, themes

MARGINS = ("Billed margin", "Collected margin")
SERIES = {
    "Amounts": tuple(METRICS.values()),
    "Margins": MARGINS,
    "Coverage": ("Recorded invoices", "Pending invoices"),
}


def series_colors(mode: str) -> tuple[str, ...]:
    theme = colors()
    # Choose contrasting companions for the green and orange themes.
    blue, _, green, orange, *_ = theme.avatars
    cost = blue if themes().selection.theme == "Ember" else orange
    collected = blue if themes().selection.theme == "Forest" else green
    if mode == "Coverage":
        return theme.accent, cost[0]
    if mode == "Margins":
        return theme.accent, collected[0]
    return cost[0], theme.accent, collected[0]


class ProfitCharts(ChartPanel):
    title = "Cost and profit comparison"
    series_names = SERIES
    palette_for = staticmethod(series_colors)
    fields = (*METRICS.values(), *MARGINS)
    ranks: ClassVar = {
        "": "Client name",
        "cost": "Highest cost",
        "billed_profit": "Highest billed profit",
        "collected_profit": "Highest collected profit",
        "pending": "Most pending",
    }

    def __init__(self, *, compact: bool = False):
        super().__init__(compact=compact)
        self.initial = True
        if not compact:
            self.figures[3].setToolTip("Billed profit divided by billed revenue with recorded costs")
            self.figures[4].setToolTip("Collected profit divided by payments on invoices with recorded costs")

    def reset(self):
        self.initial = True
        super().reset()

    def display(self, records: list[Record]):
        if self.initial and records:
            self.initial = False
            if not any(record.profit for record in records):
                self.units.group.button(2).setChecked(True)
        super().display(records)

    def buckets(self, rank: str) -> list[ProfitBucket]:
        return profit_buckets(self.records, self.grouping, rank)
