"""Private expense entry and profit reporting, separate from the invoice and its preview."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal

from PySide6.QtCore import QSignalBlocker, Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from ..analytics import client_labels
from ..billing import Record, parse_date
from ..costs import CostItem, Costs, Profit
from ..library import Library
from ..profit_query import (
    GROUPS,
    METRICS,
    OUTCOMES,
    SORTS,
    ProfitBucket,
    ProfitQuery,
    summarize,
)
from ..query import Ranges
from ..schema import InvoiceSpec
from .checkbox import CheckBox
from .forms import Form, RangeDialog
from .inputs import ChoiceField, NumberField, TextField, set_error
from .invoice_views import InvoiceHeader
from .profit_charts import ProfitCharts
from .theme import colors, themes
from .ui import Segments, button, column, label, panel, row, scroll

HEADINGS = tuple(METRICS.values())


def amount(value: Decimal | None) -> str:
    return f"{value:,.2f}" if value is not None else "Pending"


class ProfitCards(QWidget):
    def __init__(self):
        super().__init__()
        layout = row()
        self.setLayout(layout)
        self.values = []
        for title in HEADINGS:
            card = panel()
            body = column(card, 12, 4)
            body.addWidget(label(title, "small"))
            value = label("", "accent")
            body.addWidget(value)
            self.values.append(value)
            layout.addWidget(card, 1)
        self.values[1].setToolTip("Invoice total after discounts and VAT, less IDSL cost")
        self.values[2].setToolTip("Amount received so far, less IDSL cost")

    def display(self, profit: Profit | None) -> None:
        values = profit.amounts() if profit else (None, None, None)
        for widget, value in zip(self.values, values, strict=True):
            widget.setText(amount(value))
            widget.setStyleSheet(f"color: {colors().danger}" if value is not None and value < 0 else "")


class CostDialog(Form):
    def __init__(
        self,
        parent: QWidget,
        spec: InvoiceSpec | None,
        costs: Costs,
        save: Callable[[Costs], None],
        *,
        draft: bool = False,
    ):
        super().__init__(parent, "IDSL costs")
        self.resize(625, min(620, self.screen().availableGeometry().height() - 60))
        self.spec = spec
        self.save = save
        self.rows = []
        self.layout_box.addWidget(label("PRIVATE   /   IDSL ONLY   /   BDT", "caption"))
        if spec:
            self.layout_box.addWidget(label(f"{spec.invoice_number}    {spec.client.name}", "bold"))
            totals = spec.totals
            self.layout_box.addWidget(
                label(
                    f"Billed {totals.grand_total:,.2f}     ·     Collected {totals.paid_amount:,.2f}", "muted"
                )
            )
        self.cards = ProfitCards()
        self.layout_box.addWidget(self.cards)
        self.layout_box.addLayout(
            row(label("Actual expenses", "bold"), None, button("Add cost", self.add_cost, "plus", "soft"))
        )
        container = QWidget()
        self.items = column(container, 0, 8)
        self.items.addStretch()
        self.area = scroll(container)
        self.layout_box.addWidget(self.area, 1)
        for item in costs.items:
            self.add_cost(item)
        if not costs.items:
            self.add_cost()
        self.layout_box.addWidget(
            label("Leave blank for unknown costs. Enter 0 for a confirmed zero cost.", "small")
        )
        self.finish("Apply to draft" if draft else "Save costs")
        self.rows[0][1].setFocus()

    def add_cost(self, item: CostItem | None = None) -> None:
        entry = QWidget()
        description = TextField(item.description if item else "", "Expense description", glyph="tag")
        description.setAccessibleName("Expense description")
        price = NumberField(str(item.amount) if item else "", "BDT", "0.00")
        price.setAccessibleName("Actual cost in BDT")
        price.setFixedWidth(174)
        entry.setLayout(
            row(description, price, button("", lambda: self.remove(entry), "trash-2", "icon", "Remove cost"))
        )
        self.items.insertWidget(self.items.count() - 1, entry)
        self.rows.append((entry, description, price))
        for field in (description, price):
            field.textChanged.connect(self.calculate)
        description.setFocus()
        if self.isVisible():
            QTimer.singleShot(0, entry, lambda: self.area.ensureWidgetVisible(entry))
        self.calculate()

    def remove(self, entry: QWidget):
        self.rows = [r for r in self.rows if r[0] is not entry]
        self.items.removeWidget(entry)
        entry.hide()
        entry.deleteLater()
        self.calculate()

    def read(self, *, highlight: bool = False) -> Costs:
        items = []
        for _, description, price in self.rows:
            name = description.text().strip()
            value = price.text().strip()
            if not name and not value:
                continue
            if highlight:
                set_error(description, "" if name else "Enter a cost description.")
                if not value:
                    set_error(price, "Enter the amount spent.")
            if not name or not value:
                raise ValueError("Complete both fields for each expense.")
            items.append(CostItem(name, value))
        return Costs(tuple(items))

    def calculate(self):
        self.error.hide()
        try:
            costs = self.read()
        except (ValueError, ArithmeticError):
            self.cards.display(None)
            return
        if self.spec:
            totals = self.spec.totals
            self.cards.display(Profit.calculate(costs, totals.grand_total, totals.paid_amount))
        else:
            self.cards.display(None)
            self.cards.values[0].setText(amount(costs.total))

    def submit(self):
        self.save(self.read(highlight=True))


def edit_costs(parent: QWidget, library: Library, record: Record) -> CostDialog:
    dialog = CostDialog(parent, record.spec, record.costs, lambda costs: library.save_costs(record, costs))
    dialog.open()
    return dialog


class CostReport(QWidget):
    """Explore the register selection or the full ledger without changing the register."""

    columns = ("invoice", "client", "issued", "status", *METRICS)

    def __init__(self, library: Library):
        super().__init__()
        self.library = library
        self.records = library.records
        self.from_dashboard = False
        self.ranges = Ranges(amount_field="cost")
        self.collapsed: set[str] = set()
        self.drill: ProfitBucket | None = None
        body = column(self, 23, 14)
        self.scope = ChoiceField(["Invoice results", "All invoices"])
        self.scope.setMinimumWidth(175)
        self.scope.setAccessibleName("Report scope")
        self.private_label = label("PRIVATE   /   BDT", "caption")
        self.view = Segments([("Invoices", "list"), ("Charts", "chart-column")], "Report view")
        self.view.group.idClicked.connect(self.switch_view)
        body.addLayout(
            row(
                label("Costs and profit", "h1"),
                self.private_label,
                None,
                self.scope,
                self.view,
            )
        )
        self.cards = ProfitCards()
        body.addWidget(self.cards)

        self.search = TextField("", "Search clients, invoices or expenses", glyph="search")
        self.search.setAccessibleName("Search costs and profit")
        self.search.setToolTip('Try expense:"cloud hosting" -status:paid, cost:1530 or coverage:pending')
        self.client = ChoiceField(["All clients"])
        self.client.setAccessibleName("Client")
        self.client.setMinimumWidth(142)
        self.status = ChoiceField(["Any status", "Paid", "Partial", "Unpaid", "Overdue"])
        self.status.setAccessibleName("Payment status")
        self.status.setMinimumWidth(116)
        self.year = ChoiceField(["All years"])
        self.year.setMinimumWidth(104)
        self.year.setAccessibleName("Invoice issue year")
        self.year.setToolTip("Invoice issue year")
        self.advanced = button("Filters", self.filter_ranges, "sliders-horizontal")
        reset = button("", self.reset, "funnel-x", "icon", "Reset private report")
        controls = row(self.search, self.client, self.year, self.status, self.advanced, reset, spacing=8)
        controls.setStretch(0, 3)
        controls.setStretch(1, 1)
        body.addLayout(controls)

        self.outcome = ChoiceField(list(OUTCOMES.values()))
        self.outcome.setAccessibleName("Profit or cost result")
        self.group = ChoiceField(list(GROUPS.values()))
        self.group.setAccessibleName("Group by")
        self.sort = ChoiceField(list(SORTS.values()))
        self.sort.setAccessibleName("Sort by")
        self.direction = button("", self.reverse, "arrow-down", "icon", "Sort ascending")
        self.descending = True
        self.table_options = QWidget()
        options = row(
            label("Group by", "field"),
            self.group,
            label("Sort by", "field"),
            self.sort,
            self.direction,
            spacing=8,
        )
        for index in (1, 3):
            options.setStretch(index, 1)
        self.table_options.setLayout(options)
        self.charts = ProfitCharts()
        self.charts.inspect.connect(self.inspect_bucket)
        self.chart_area = scroll(self.charts)
        settings = row(self.outcome, self.table_options, self.charts.period, spacing=8)
        settings.setStretch(0, 1)
        settings.setStretch(1, 3)
        body.addLayout(settings)
        self.coverage = label("", "bold")
        self.missing = CheckBox("Missing costs only")
        body.addLayout(row(self.coverage, None, self.missing))
        self.drill_bar = QWidget()
        self.drill_name = label("", "bold")
        self.drill_bar.setLayout(
            row(
                button("Back to charts", lambda: self.switch_view(1), "arrow-left", "soft"),
                self.drill_name,
                None,
            )
        )
        body.addWidget(self.drill_bar)
        body.addWidget(self.chart_area, 1)

        self.table = QTableWidget(0, len(self.columns) + 1)
        self.table.setHorizontalHeader(InvoiceHeader(self.table))
        self.table.setHorizontalHeaderLabels(["Invoice", "Client", "Issued", "Status", *HEADINGS, ""])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setObjectName("profit")
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(46)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setMinimumSectionSize(44)
        header.setSectionsClickable(True)
        header.setHighlightSections(False)
        header.sectionClicked.connect(self.sort_column)
        for index, width in ((0, 143), (2, 113), (3, 90), (4, 115), (5, 133), (6, 152), (7, 46)):
            self.table.setColumnWidth(index, width)
        self.table.cellActivated.connect(self.edit)
        body.addWidget(self.table, 1)
        self.empty = label("No matching invoices. Adjust the search or filters.", "muted")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        body.addWidget(self.empty, 1)
        self.explanation = label(
            "Billed profit uses the invoice total. Collected profit uses payments received. "
            "Both subtract recorded costs and exclude invoices with missing costs.",
            "small",
        )
        self.table_hint = self.explanation.text()
        self.explanation.setWordWrap(True)
        body.addWidget(self.explanation)
        self.search.textChanged.connect(self.changed)
        self.missing.toggled.connect(self.changed)
        for field in (self.scope, self.client, self.year, self.status, self.outcome, self.sort, self.group):
            field.currentIndexChanged.connect(self.changed)
        themes().changed.connect(self.refresh)
        self.reload(library, library.records)

    def reload(self, library: Library, records: list[Record]):
        changed_workspace = self.library is not library
        self.library = library
        self.drill = None
        if changed_workspace:
            self.from_dashboard = False
            self.reset()
        names = client_labels(library.records)
        years = sorted({parse_date(r.spec.issue_date).year for r in library.records}, reverse=True)
        with QSignalBlocker(self.client), QSignalBlocker(self.year):
            client, year = self.client.currentData(), self.year.currentData()
            self.client.clear()
            self.client.addItem("All clients")
            for key, name in sorted(names.items(), key=lambda item: item[1].casefold()):
                self.client.addItem(name, key)
            self.year.clear()
            self.year.addItem("All years")
            for value in years:
                self.year.addItem(str(value), value)
            self.client.setCurrentIndex(max(0, self.client.findData(client)))
            self.year.setCurrentIndex(max(0, self.year.findData(year)))
        self.update_scope(records)

    def update_scope(self, records: list[Record]):
        if self.drill and {r.path for r in records} != {r.path for r in self.records}:
            self.drill = None
        self.records = records
        source = "Dashboard" if self.from_dashboard else "Invoice results"
        self.scope.setItemText(0, f"{source} ({len(records)})")
        self.scope.setItemText(1, f"All invoices ({len(self.library.records)})")
        self.scope.setVisible(len(records) != len(self.library.records))
        self.refresh()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.private_label.setVisible(self.width() > 790)
        self.table.setColumnHidden(2, self.width() < 940)
        self.table.setColumnHidden(3, self.width() < 1040)

    def switch_view(self, index: int):
        self.view.group.button(index).setChecked(True)
        if index == 1:
            self.drill = None
        self.refresh()

    def inspect_bucket(self, point: ProfitBucket):
        self.drill = point
        self.drill_name.setText(self.fontMetrics().elidedText(point.label, Qt.TextElideMode.ElideRight, 420))
        self.drill_name.setToolTip(point.label)
        self.collapsed.clear()
        self.switch_view(0)

    def filter_ranges(self):
        dialog = RangeDialog(self, self.ranges, private_metrics=METRICS)

        def apply():
            self.ranges = dialog.ranges
            self.changed()

        dialog.accepted.connect(apply)
        dialog.open()

    def sort_column(self, index: int):
        if index >= len(self.columns):
            return
        key = self.columns[index]
        if self.sort.currentText() == SORTS[key]:
            self.reverse()
        else:
            self.descending = key not in ("client", "invoice", "status")
            self.sort.setCurrentText(SORTS[key])

    def reverse(self):
        self.descending = not self.descending
        self.refresh()

    def reset(self):
        self.drill = None
        self.ranges = Ranges(amount_field="cost")
        self.descending = True
        self.search.clear()
        self.missing.setChecked(False)
        for widget in (self.scope, self.client, self.year, self.status, self.outcome, self.group, self.sort):
            with QSignalBlocker(widget):
                widget.setCurrentIndex(0)
        self.charts.reset()
        self.changed()

    def changed(self):
        self.collapsed.clear()
        self.refresh()

    def toggle_group(self, name: str):
        self.collapsed.symmetric_difference_update({name})
        self.refresh()

    def edit(self, index: int, _column: int = 0) -> None:
        target = self.rows[index]
        if isinstance(target, str):
            self.toggle_group(target)
            return
        dialog = edit_costs(self, self.library, target)
        dialog.accepted.connect(self.refresh)

    def query(self) -> ProfitQuery:
        return ProfitQuery(
            search=self.search.text(),
            client=self.client.currentData() or "",
            status=self.status.currentText().lower() if self.status.currentIndex() else "all",
            result=list(OUTCOMES)[self.outcome.currentIndex()],
            missing=self.missing.isChecked(),
            ranges=self.ranges,
            sort=list(SORTS)[self.sort.currentIndex()],
            descending=self.descending,
            group=list(GROUPS)[self.group.currentIndex()],
            year=self.year.currentData(),
        )

    def refresh(self) -> None:
        query = self.query()
        self.outcome.setEnabled(not query.missing)
        count = self.ranges.active_count()
        self.advanced.setText(f"Filters ({count})" if count else "Filters")
        self.direction.glyph = "arrow-down" if query.descending else "arrow-up"
        self.direction.refresh_icon()
        self.direction.setToolTip("Sort ascending" if query.descending else "Sort descending")
        self.direction.setAccessibleName(self.direction.toolTip())
        header = self.table.horizontalHeader()
        header.setSortIndicatorShown(query.sort in self.columns)
        if query.sort in self.columns:
            order = Qt.SortOrder.DescendingOrder if query.descending else Qt.SortOrder.AscendingOrder
            header.setSortIndicator(self.columns.index(query.sort), order)
        records = self.library.records if self.scope.currentIndex() else self.records
        if self.drill:
            records = self.drill.records
        groups = query.groups(records)
        self.filtered = [record for group in groups.values() for record in group]
        tracked, totals = summarize(self.filtered)
        self.cards.display(totals)
        self.coverage.setText(f"Costs recorded for {tracked} of {len(self.filtered)} matching invoices")
        self.empty.setVisible(not self.filtered)
        charts = self.view.group.checkedId() == 1
        self.table_options.setVisible(not charts)
        self.charts.period.setVisible(charts)
        self.drill_bar.setVisible(bool(self.drill))
        self.scope.setEnabled(not self.drill)
        self.table.setVisible(not charts and bool(self.filtered))
        self.chart_area.setVisible(charts and bool(self.filtered))
        self.explanation.setText(
            "Periods use the issue date and include payments received so far. Only matching periods appear. "
            "Select a group to inspect it. Click a legend item to hide its series."
            if charts
            else self.table_hint
        )
        if charts:
            self.charts.display(self.filtered)
            return
        self.rows: list[Record | str] = []
        for name, group in groups.items():
            if name:
                self.rows.append(name)
            if name not in self.collapsed:
                self.rows.extend(group)
        self.table.setUpdatesEnabled(False)
        try:
            self.table.clearSpans()
            self.table.clearContents()
            self.table.setRowCount(len(self.rows))
            for index, target in enumerate(self.rows):
                if isinstance(target, str):
                    self.group_row(index, target, groups[target])
                else:
                    self.invoice_row(index, target)
        finally:
            self.table.setUpdatesEnabled(True)

    def group_row(self, index: int, name: str, records: list[Record]):
        tracked, totals = summarize(records)
        self.table.setSpan(index, 0, 1, 4)
        glyph = "chevron-right" if name in self.collapsed else "chevron-down"
        caption = f"{name.replace('&', '&&')}  ({tracked}/{len(records)})"
        toggle = button(caption, lambda: self.toggle_group(name), glyph, "group", name)
        self.table.setCellWidget(index, 0, toggle)
        self.amount_cells(index, totals, group=True)

    def invoice_row(self, index: int, record: Record):
        spec = record.spec
        for col, text in enumerate((spec.invoice_number, spec.client.name, spec.issue_date, record.status)):
            cell = QTableWidgetItem(text)
            cell.setToolTip(text)
            self.table.setItem(index, col, cell)
        profit = record.profit
        self.amount_cells(index, profit)
        if profit:
            breakdown = "\n".join(f"{i.description}  {amount(i.amount)}" for i in record.costs.items)
            self.table.item(index, 4).setToolTip(breakdown)
        self.table.setCellWidget(
            index,
            7,
            button(
                "",
                lambda i=index: self.edit(i),
                "pencil" if profit else "plus",
                "icon",
                "Edit costs" if profit else "Add costs",
            ),
        )

    def amount_cells(self, index: int, profit: Profit | None, *, group: bool = False):
        for col, value in enumerate(profit.amounts() if profit else (None, None, None), start=4):
            text = amount(value) if value is not None or col == 4 else ""
            cell = QTableWidgetItem(text)
            cell.setToolTip(text)
            if group:
                cell.setBackground(QColor(colors().soft))
                font = cell.font()
                font.setBold(True)
                cell.setFont(font)
            if value is None:
                cell.setForeground(QColor(colors().muted))
            elif value < 0:
                cell.setForeground(QColor(colors().danger))
            cell.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.table.setItem(index, col, cell)
