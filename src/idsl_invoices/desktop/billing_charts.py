"""Invoice and directory dashboards built exclusively from client invoice amounts."""

from __future__ import annotations

from typing import ClassVar

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import QSizePolicy, QWidget

from ..analytics import BILLING_METRICS, BillingBucket, billing_buckets, billing_totals
from ..billing import Record
from .chart_panel import ChartPanel
from .theme import colors, themes
from .ui import column, icon, label, panel, row, scroll


class BillingCards(QWidget):
    """Use the same four totals wherever users explore receivables."""

    def __init__(self):
        super().__init__()
        cards = row(spacing=10)
        self.numbers = []
        self.marks = []
        glyphs = ("file-text", "circle-check", "clock", "calendar-days")
        for title, glyph in zip(BILLING_METRICS.values(), glyphs, strict=True):
            card = panel()
            body = column(card, 13, 6)
            mark = label("")
            mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
            mark.setFixedSize(28, 28)
            self.marks.append((mark, glyph))
            value = label("", "sum")
            value.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            self.numbers.append(value)
            body.addLayout(row(label(title, "bold"), None, mark, spacing=2))
            amounts = row(value, label("BDT", "small"), spacing=4)
            amounts.setStretch(0, 1)
            body.addLayout(amounts)
            cards.addWidget(card, 1)
        self.setLayout(cards)
        self.numbers[-1].setAccessibleName("Overdue portion of outstanding balances")
        themes().changed.connect(self.refresh_colors)
        self.refresh_colors()

    def refresh_colors(self):
        theme = colors()
        pairs = [
            (theme.accent, theme.soft),
            theme.status["Paid"],
            theme.status["Unpaid"],
            (theme.danger, theme.danger_hover),
        ]
        for (mark, glyph), (color, tint) in zip(self.marks, pairs, strict=True):
            mark.setPixmap(icon(glyph, color).pixmap(17, 17))
            mark.setStyleSheet(f"background: {tint}; border-radius: 8px;")

    def display(self, records: list[Record]):
        totals = billing_totals(records)
        for value, amount in zip(self.numbers, totals.amounts(), strict=True):
            value.setText(f"{amount:,.2f}")
            value.setToolTip(f"BDT {amount:,.2f}")
        self.numbers[-1].setToolTip(
            f"BDT {totals.overdue:,.2f} outstanding across {totals.late_count} past-due invoices"
        )
        self.fit_values()

    def fit_values(self):
        font = QFont(self.font())
        font.setWeight(QFont.Weight.ExtraBold)
        size = 22
        available = (self.width() - 30) // 4 - 61
        while size > 11:
            font.setPixelSize(size)
            metrics = QFontMetrics(font)
            if all(metrics.horizontalAdvance(value.text()) <= available for value in self.numbers):
                break
            size -= 1
        for value in self.numbers:
            value.setStyleSheet(f"font-size: {size}px;")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_values()


class BillingCharts(ChartPanel):
    title = "Invoice amounts and collection rates"
    series_names: ClassVar = {
        "Amounts": tuple(BILLING_METRICS.values()),
        "Rates": ("Collection rate", "Overdue share"),
    }
    fields = (*series_names["Amounts"], *series_names["Rates"])
    ranks: ClassVar = {
        "": "Client name",
        "billed": "Highest billed",
        "collected": "Most collected",
        "outstanding": "Highest outstanding",
        "overdue": "Highest overdue",
    }

    def __init__(self, *, by_client: bool = False, compact: bool = False):
        super().__init__(compact=compact)
        self.profiles: dict[str, str] = {}
        self.period.group.button(0 if by_client else 1).setChecked(True)
        if not compact:
            self.figures[3].setToolTip("Part of the outstanding balance that is past its due date")
            self.figures[4].setToolTip("Collected divided by total billed")
            self.figures[5].setToolTip("Overdue divided by outstanding")
        themes().changed.connect(self.set_series)

    @staticmethod
    def palette_for(mode: str) -> tuple[str, ...]:
        theme = colors()
        blue, purple, green, orange, rose, *_ = theme.avatars
        collected = blue if themes().selection.theme == "Forest" else green
        outstanding = purple if themes().selection.theme == "Ember" else orange
        if mode == "Rates":
            return collected[0], rose[0]
        return theme.accent, collected[0], outstanding[0], rose[0]

    def buckets(self, rank: str) -> list[BillingBucket]:
        return billing_buckets(self.records, self.grouping, rank, profiles=self.profiles)

    def area(self):
        container = QWidget()
        body = column(container, 0, 9)
        hint = label("Grouped by issue date. Overdue is part of outstanding.", "small")
        hint.setWordWrap(True)
        controls = row(self.period, None, hint)
        controls.setStretch(2, 1)
        hint.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        body.addLayout(controls)
        body.addWidget(self, 1)
        self.empty = label("No invoices for this selection.", "muted")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        body.addWidget(self.empty, 1)
        self.empty.hide()
        self.plot.selected.connect(self.show_results)
        return scroll(container)

    def show_results(self):
        populated = bool(self.plot.points)
        self.setVisible(populated)
        self.empty.setVisible(not populated)
