"""Home page with one set of invoice filters for billing, collections and private results."""

from __future__ import annotations

from PySide6.QtCore import QSettings, QSignalBlocker, Signal
from PySide6.QtWidgets import QBoxLayout, QWidget

from ..analytics import client_labels, period_label
from ..billing import Record, parse_date
from ..library import Library
from ..profit_query import summarize
from ..query import InvoiceQuery, Ranges
from .billing_charts import BillingCards, BillingCharts
from .costs import ProfitCards
from .dashboard_widgets import STATUSES, ClientRanking, InvoiceQueue, PaymentMix
from .forms import RangeDialog
from .inputs import ChoiceField, TextField
from .profit_charts import ProfitCharts
from .theme import themes
from .ui import Segments, button, column, label, panel, row, scroll


class Dashboard(QWidget):
    open_records = Signal(object, int)
    review_costs = Signal()
    new_invoice = Signal()
    issues = Signal()

    def __init__(self, library: Library, preferences: QSettings | None):
        super().__init__()
        self.library = library
        self.preferences = preferences
        self.ranges = Ranges()
        self.filtered: list[Record] = []
        self.private = not (preferences and preferences.value("dashboard/hideCosts", False, type=bool))
        self.known_costs = 0
        box = column(self, 23, 13)
        self.count = label("", "muted")
        self.privacy = button("", self.toggle_private, "eye", "link")
        self.warning = button("", self.issues.emit, "info", "soft", "Workspace issues")
        self.new = button("New invoice", self.new_invoice.emit, "plus", "primary")
        box.addLayout(
            row(label("Dashboard", "h1"), self.count, None, self.warning, self.privacy, self.new, spacing=7)
        )
        self.search = TextField("", "Search invoices or clients", glyph="search")
        self.search.setToolTip('Try client:studio item:hosting, "monthly fee" or -status:paid')
        self.search.setAccessibleName("Search dashboard invoices")
        self.client = ChoiceField([])
        self.client.setAccessibleName("Dashboard client")
        self.client.setMinimumWidth(134)
        self.dates = ChoiceField([])
        self.dates.setAccessibleName("Issue year, quarter or month")
        self.dates.setMinimumWidth(142)
        self.status = ChoiceField(["Any status", *STATUSES, "Overdue", "Outstanding"])
        self.status.setAccessibleName("Invoice payment status")
        self.status.setMinimumWidth(126)
        self.advanced = button(
            "Filters", self.filter_ranges, "sliders-horizontal", tip="Date and amount filters"
        )
        self.clear = button("", self.reset, "funnel-x", "icon", "Clear dashboard filters")
        controls = row(
            self.search, self.client, self.dates, self.status, self.advanced, self.clear, spacing=7
        )
        controls.setStretch(0, 2)
        controls.setStretch(1, 1)
        box.addLayout(controls)
        content = QWidget()
        self.area = scroll(content)
        box.addWidget(self.area, 1)
        body = column(content, 0, 12)
        self.summary = BillingCards()
        body.addWidget(self.summary)
        self.internal = QWidget()
        self.profits = ProfitCards()
        self.coverage = button(
            "",
            self.review_costs.emit,
            "briefcase-business",
            "soft",
            "Review private costs for these invoices",
        )
        layout = row(self.profits, self.coverage, spacing=10)
        layout.setStretch(0, 3)
        layout.setStretch(1, 1)
        self.internal.setLayout(layout)
        body.addWidget(self.internal)

        self.empty = panel()
        empty = column(self.empty, 30, 14)
        self.empty_title = label("", "h2")
        empty.addLayout(row(None, self.empty_title, None))
        self.empty_action = button("", self.empty_clicked, role="soft")
        empty.addLayout(row(None, self.empty_action, None))
        body.addWidget(self.empty)
        self.content = QWidget()
        reports = column(self.content, 0, 12)
        self.mode = Segments([("Billing", "chart-column"), ("Profit", "banknote")], "Dashboard analysis")
        self.billing = BillingCharts(compact=True)
        self.profit = ProfitCharts(compact=True)
        self.billing.kind.group.button(1).setChecked(True)
        self.mode.group.idClicked.connect(self.switch_mode)
        self.period_hint = label("By issue date  /  BDT", "muted")
        reports.addLayout(row(self.mode, None, self.period_hint, self.billing.period, self.profit.period))
        self.mix = PaymentMix()
        self.mix.ring.chosen.connect(self.choose_status)
        self.analysis = row(spacing=12)
        for chart in (self.billing, self.profit):
            chart.setMinimumHeight(353)
            self.analysis.addWidget(chart, 3)
        self.billing.inspect.connect(lambda point: self.open_records.emit(list(point.records), 0))
        self.profit.inspect.connect(lambda point: self.open_records.emit(list(point.records), 0))
        self.analysis.addWidget(self.mix, 1)
        reports.addLayout(self.analysis)
        self.leaders = ClientRanking()
        self.leaders.selected.connect(self.choose_client)
        self.queue = InvoiceQueue()
        self.queue.opened.connect(self.open_records)
        self.lower = row(self.leaders, self.queue, spacing=12)
        self.lower.setStretch(0, 4)
        self.lower.setStretch(1, 5)
        reports.addLayout(self.lower)
        body.addWidget(self.content)
        body.addStretch()
        self.search.textChanged.connect(self.refresh)
        for field in (self.client, self.dates, self.status):
            field.currentIndexChanged.connect(self.refresh)
        themes().changed.connect(self.refresh)
        self.reload(library)

    def reload(self, library: Library):
        switching = self.library is not library
        self.library = library
        if switching:
            self.reset()
        self.warning.setVisible(bool(library.errors))
        self.warning.setText(f"{len(library.errors)} issues")
        names = client_labels(library.records, {k: v["name"] for k, v in library.clients.items()})
        dates = sorted({parse_date(r.spec.issue_date) for r in library.records}, reverse=True)
        with QSignalBlocker(self.client), QSignalBlocker(self.dates):
            client, period = self.client.currentData(), self.dates.currentData()
            self.client.clear()
            self.client.addItem("All clients", "")
            for key, name in sorted(names.items(), key=lambda pair: pair[1].casefold()):
                self.client.addItem(name, key)
            self.dates.clear()
            self.dates.addItem("All issue dates", "")
            for unit in ("year", "quarter", "month"):
                for title in dict.fromkeys(period_label(day, unit) for day in dates):
                    self.dates.addItem(title, title)
            self.client.setCurrentIndex(max(0, self.client.findData(client)))
            self.dates.setCurrentIndex(max(0, self.dates.findData(period)))
        self.refresh()

    def toggle_private(self):
        self.private = not self.private
        if self.preferences is not None:
            self.preferences.setValue("dashboard/hideCosts", not self.private)
        if not self.private:
            self.mode.group.button(0).setChecked(True)
        self.refresh()

    def filter_ranges(self):
        dialog = RangeDialog(self, self.ranges)
        dialog.setWindowTitle("Dashboard filters")

        def apply():
            self.ranges = dialog.ranges
            self.refresh()

        dialog.accepted.connect(apply)
        dialog.open()

    def reset(self):
        self.ranges = Ranges()
        with QSignalBlocker(self.client), QSignalBlocker(self.dates), QSignalBlocker(self.status):
            for field in (self.client, self.dates, self.status):
                field.setCurrentIndex(0)
        self.search.clear()
        self.refresh()
        self.area.verticalScrollBar().setValue(0)

    def empty_clicked(self):
        if self.library.records:
            self.reset()
        else:
            self.new_invoice.emit()

    def choose_status(self, name: str):
        self.status.setCurrentIndex(0 if self.status.currentText() == name else self.status.findText(name))

    def choose_client(self, key: str):
        self.client.setCurrentIndex(0 if self.client.currentData() == key else self.client.findData(key))
        self.area.verticalScrollBar().setValue(0)

    def matching_records(self) -> list[Record]:
        status = self.status.currentText().lower() if self.status.currentIndex() else "all"
        query = InvoiceQuery(
            self.search.text(),
            self.client.currentData(),
            "all" if status == "outstanding" else status,
            ranges=self.ranges,
        )
        period = self.dates.currentData()
        results = []
        for record in self.library.records:
            if not query.accepts(record):
                continue
            if status == "outstanding" and not record.spec.totals.balance_due:
                continue
            if period:
                day = parse_date(record.spec.issue_date)
                if not any(period_label(day, unit) == period for unit in ("month", "quarter", "year")):
                    continue
            results.append(record)
        return results

    def switch_mode(self, index: int):
        target, source = (self.profit, self.billing) if index else (self.billing, self.profit)
        target.period.group.button(source.period.group.checkedId()).setChecked(True)
        self.update_chart()

    def update_chart(self):
        private = self.private and self.mode.group.checkedId() == 1
        self.billing.setVisible(not private)
        self.billing.period.setVisible(not private)
        self.profit.setVisible(private)
        self.profit.period.setVisible(private)
        active = self.profit if private else self.billing
        active.display(self.filtered)

    def refresh(self):
        self.filtered = records = self.matching_records()
        clients = len({r.client_id for r in records})
        bills = len(records)
        self.count.setText(
            f"{bills} invoice{'s' if bills != 1 else ''}   ·   {clients} client{'s' if clients != 1 else ''}"
        )
        self.summary.display(records)
        self.privacy.setText("Hide costs" if self.private else "Show costs")
        self.internal.setVisible(self.private and bool(records))
        self.mode.group.button(1).setVisible(self.private)
        if self.private:
            known, profit = summarize(records)
            self.profits.display(profit)
            self.known_costs = known
            self.coverage.setToolTip(
                f"Costs recorded for {known} of {bills} invoices. Open the private report."
            )
        self.update_labels()
        self.content.setVisible(bool(records))
        self.empty.setVisible(not records)
        self.empty_title.setText(
            "No matching invoices" if self.library.records else "Create your first invoice"
        )
        self.empty_action.setText("Clear filters" if self.library.records else "New invoice")
        self.mix.display(records)
        self.leaders.display(records, self.private)
        self.queue.display(records)
        self.update_chart()

    def update_labels(self):
        n = self.ranges.active_count()
        compact = self.width() < 910
        title = "" if compact else "Filters"
        self.advanced.setText(f"{title} ({n})" if n else title)
        coverage_label = "Costs" if compact else "Costs recorded"
        self.coverage.setText(f"{coverage_label}  {self.known_costs} / {len(self.filtered)}")
        self.count.setVisible(self.width() > 780 or not self.library.errors)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        compact = self.width() < 910
        self.update_labels()
        self.period_hint.setVisible(not compact)
        direction = QBoxLayout.Direction.TopToBottom if compact else QBoxLayout.Direction.LeftToRight
        self.analysis.setDirection(direction)
        self.lower.setDirection(direction)
