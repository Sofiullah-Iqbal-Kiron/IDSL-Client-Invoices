"""Searchable invoice register and keyboard-navigable PDF reader."""

from __future__ import annotations

import csv
from io import StringIO
from pathlib import Path

from PySide6.QtCore import (
    QItemSelectionModel,
    QModelIndex,
    QSettings,
    Qt,
    Signal,
)
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QDialog,
    QFileDialog,
    QHeaderView,
    QTableView,
    QWidget,
)

from ..analytics import BillingBucket, client_labels
from ..billing import DOCUMENT_ERRORS, Record, parse_date
from ..library import Library
from ..query import InvoiceQuery, Ranges
from ..storage import export_archive, export_path, write_files
from .billing_charts import BillingCards, BillingCharts
from .brand import BrandLogo
from .costs import edit_costs
from .documents import saved_pdf
from .feedback import confirm, open_path, show_error
from .forms import RangeDialog
from .inputs import ChoiceField, TextField
from .invoice_views import InvoiceCell, InvoiceGrid, InvoiceHeader
from .menus import ActionMenu, menu_shortcut
from .preview import Preview
from .printing import PrintSelection, invoice_bytes, print_invoices
from .register_model import InvoiceFilter, InvoiceModel
from .ui import (
    ViewSwitch,
    button,
    column,
    label,
    panel,
    row,
)
from .whatsapp import share_invoice


class Reader(QDialog):
    def __init__(self, parent: QWidget, library: Library, records: list[Record], position: int):
        super().__init__(parent)
        self.setWindowTitle("Invoice browser")
        screen = self.screen().availableGeometry()
        self.resize(min(960, screen.width() - 40), min(930, screen.height() - 65))
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.library = library
        self.records = records
        self.position = position
        self.title = label("", "h2")
        self.title.setWordWrap(True)
        self.title.setMinimumWidth(155)
        self.position_label = label("", "muted")
        self.previous = button("", lambda: self.navigate(-1), "arrow-left", "icon", "Previous invoice (Left)")
        self.next = button("", lambda: self.navigate(1), "arrow-right", "icon", "Next invoice (Right)")
        self.preview = Preview()
        self.share_button = button("WhatsApp", self.share, "message-circle", "soft", "Share via WhatsApp")
        self.regenerate_button = button("Regenerate PDF", self.regenerate, "refresh-cw", tip="Regenerate PDF")
        box = column(self, 15)
        box.addLayout(
            row(
                BrandLogo(95),
                self.previous,
                self.position_label,
                self.next,
                self.title,
                None,
                self.share_button,
                self.regenerate_button,
                button("Edit", self.edit, "pencil"),
                button("", self.reject, "x", "icon", "Close"),
            )
        )
        box.addWidget(self.preview)
        for key, delta in [("Left", -1), ("Right", 1)]:
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(lambda offset=delta: self.navigate(offset))
        self.navigate(0)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.regenerate_button.setText("Regenerate PDF" if self.width() >= 910 else "")

    def share(self) -> None:
        share_invoice(self, self.library, self.records[self.position], self.parent().contact_changed.emit)

    def edit(self) -> None:
        self.accept()
        self.parent().edit_requested.emit(self.records[self.position], "edit")

    def regenerate(self) -> None:
        if self.parent().regenerate(self.records[self.position]):
            self.navigate(0)

    def navigate(self, delta: int) -> None:
        if not 0 <= self.position + delta < len(self.records):
            return
        self.position += delta
        record = self.records[self.position]
        self.title.setText(f"{record.spec.client.name}   /   {record.spec.invoice_number}")
        self.position_label.setText(f"{self.position + 1} of {len(self.records)}")
        self.previous.setEnabled(self.position > 0)
        self.next.setEnabled(self.position + 1 < len(self.records))
        try:
            data = invoice_bytes(record, self.library)
            self.preview.index = 0
            self.preview.view.verticalScrollBar().setValue(0)
            self.preview.load(data, record.pdf_path.name)
        except DOCUMENT_ERRORS as exc:
            self.preview.clear(str(exc))


class Browser(QWidget):
    edit_requested = Signal(object, str)
    feedback = Signal(str)
    contact_changed = Signal()

    def __init__(self, library: Library, preferences: QSettings | None = None):
        super().__init__()
        self.library = library
        box = column(self, 23, 14)
        self.warning = button("", self.show_errors, "info", "soft")
        self.view = ViewSwitch("invoices", preferences)
        self.print_button = button("Print", self.choose_print, "printer", tip="Print invoices")
        self.export_button = button("Export", self.export_menu, "download", tip="Export invoices")
        shortcut = QShortcut(QKeySequence.StandardKey.Print, self)
        shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        shortcut.activated.connect(self.print_button.click)
        box.addLayout(
            row(
                label("Invoices", "h1"),
                self.warning,
                None,
                self.view,
                self.print_button,
                self.export_button,
                button("New invoice", lambda: self.edit_requested.emit(None, "new"), "plus", "primary"),
            )
        )
        self.summary = BillingCards()
        self.numbers = self.summary.numbers
        box.addWidget(self.summary)
        self.charts = BillingCharts()
        self.charts.inspect.connect(self.inspect_group)
        self.chart_area = self.charts.area()
        register = panel()
        table_box = column(register, 1, 0)
        box.addWidget(register, 1)
        box.addWidget(self.chart_area, 1)
        self.register = register
        filter_area = QWidget()
        controls = column(filter_area, 12, 9)
        table_box.addWidget(filter_area)
        self.search = TextField("", "Search invoices, clients or services", glyph="search")
        self.search.setAccessibleName("Search invoices")
        self.search.setMinimumWidth(130)
        self.search.setToolTip(
            'Search words, "exact phrases" or -exclusions. Try client:studio item:server or ref:123.'
        )
        self.advanced = button("Filters", self.ranges_dialog, "sliders-horizontal")
        self.sort_button = button("", self.sort_menu, "arrow-down-wide-narrow", "icon", "Sort invoices")
        self.client = ChoiceField([])
        self.client.setAccessibleName("Filter by client")
        self.client.setMinimumWidth(145)
        self.month = ChoiceField([])
        self.month.setAccessibleName("Filter by issue year or month")
        self.month.setMinimumWidth(143)
        controls.addLayout(
            row(
                self.search,
                self.client,
                self.month,
                self.advanced,
                button("", self.reset, "funnel-x", "icon", "Clear filters"),
            )
        )
        self.tabs = QButtonGroup(self)
        tab_row = row(spacing=4)
        for status in ("All", "Paid", "Unpaid", "Partial", "Overdue"):
            tab = button(status, self.filter, role="tab")
            tab.setCheckable(True)
            tab.setChecked(status == "All")
            self.tabs.addButton(tab)
            tab_row.addWidget(tab)
        self.count = label("", "muted")
        tab_row.addStretch()
        tab_row.addWidget(self.count)
        tab_row.addWidget(self.sort_button)
        controls.addLayout(tab_row)

        self.model = InvoiceModel(self)
        self.ranges = Ranges()
        self.proxy = InvoiceFilter(self)
        self.proxy.setSourceModel(self.model)
        self.table = QTableView()
        self.table.setHorizontalHeader(InvoiceHeader(self.table))
        self.table.setModel(self.proxy)
        self.table.setItemDelegate(InvoiceCell(self.table))
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(False)
        self.table.setMouseTracking(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setCursor(Qt.CursorShape.PointingHandCursor)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(64)
        header = self.table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setMinimumSectionSize(36)
        for i, width in enumerate([140, 118, 118, 130, 105, 48], 1):
            self.table.setColumnWidth(i, width)
        for hidden in (7, 8, 9):
            self.table.hideColumn(hidden)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(2, Qt.SortOrder.DescendingOrder)
        self.table.clicked.connect(self.clicked_invoice)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.context)
        self.table.setFrameShape(QTableView.Shape.NoFrame)
        table_box.addWidget(self.table, 1)
        self.grid = InvoiceGrid(self.proxy)
        self.grid.clicked.connect(self.clicked_invoice)
        self.grid.actions.connect(lambda pos: self.context(pos, self.grid))
        for view in (self.table, self.grid):
            view.selectionModel().selectionChanged.connect(self.update_selection)
            menu_shortcut(view, lambda target=view: self.selected_context(target))
        table_box.addWidget(self.grid, 1)
        self.active_list = self.grid if self.view.grid else self.table
        self.view.changed.connect(self.switch)
        self.grid_enter = QShortcut(QKeySequence("Return"), self.grid)
        self.grid_enter.setContext(Qt.ShortcutContext.WidgetShortcut)
        self.grid_enter.activated.connect(lambda: self.activate(self.grid.currentIndex()))
        self.empty = QWidget()
        empty_box = column(self.empty, 20)
        empty_box.addStretch()
        self.empty_text = label("", "h2")
        self.empty_action = button("", self.empty_clicked, role="soft")
        empty_box.addLayout(row(None, self.empty_text, None))
        empty_box.addLayout(row(None, self.empty_action, None))
        empty_box.addStretch()
        table_box.addWidget(self.empty, 1)
        self.search.textChanged.connect(self.filter)
        self.client.currentIndexChanged.connect(self.filter)
        self.month.currentIndexChanged.connect(self.filter)
        self.table_enter = QShortcut(QKeySequence("Return"), self.table)
        self.table_enter.setContext(Qt.ShortcutContext.WidgetShortcut)
        self.table_enter.activated.connect(lambda: self.activate(self.table.currentIndex()))
        self.reload()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.print_button.setText("Print" if self.width() >= 920 else "")
        self.export_button.setText("Export" if self.width() >= 920 else "")
        self.table.setColumnHidden(2, self.width() < 940)
        self.table.setColumnHidden(3, self.width() < 810)
        self.table.setColumnWidth(1, 130 if self.width() < 940 else 145)
        self.table.setColumnWidth(4, 117 if self.width() < 940 else 135)

    def regenerate(self, record: Record) -> bool:
        if record.pdf_path.exists() and not confirm(
            self,
            "Regenerate PDF",
            f"Replace the PDF for {record.spec.invoice_number} using the current client and issuer details?",
            "Replace PDF",
        ):
            return False
        try:
            self.library.regenerate(record)
        except DOCUMENT_ERRORS as exc:
            show_error(self, exc)
            return False
        self.feedback.emit(f"Regenerated {record.pdf_path.name}")
        return True

    def show_errors(self):
        show_error(self, "\n".join(self.library.errors), "Workspace issues")

    def reload(self) -> None:
        self.warning.setVisible(bool(self.library.errors))
        self.warning.setText(f"{len(self.library.errors)} issues")
        old_client, old_month = self.client.currentData(), self.month.currentData()
        self.client.blockSignals(True)
        self.month.blockSignals(True)
        self.client.clear()
        self.client.addItem("All clients", "")
        names = client_labels(
            self.library.records, {key: data["name"] for key, data in self.library.clients.items()}
        )
        for key, name in sorted(names.items(), key=lambda item: item[1].casefold()):
            self.client.addItem(name, key)
        self.month.clear()
        self.month.addItem("All issue dates", "")
        for year in sorted({parse_date(r.spec.issue_date).year for r in self.library.records}, reverse=True):
            self.month.addItem(f"Year {year}", str(year))
        for record in self.library.records:
            issue = parse_date(record.spec.issue_date)
            value = issue.isoformat()[:7]
            if self.month.findData(value) == -1:
                self.month.addItem(issue.strftime("%b %Y"), value)
        for widget, previous in ((self.client, old_client), (self.month, old_month)):
            widget.setCurrentIndex(max(0, widget.findData(previous)))
            widget.blockSignals(False)
        self.model.replace(self.library.records)
        self.filter()

    def ranges_dialog(self):
        dialog = RangeDialog(self, self.ranges)

        def apply():
            self.ranges = dialog.ranges
            self.filter()

        dialog.accepted.connect(apply)
        dialog.open()

    def sort_menu(self):
        menu = ActionMenu(self, "Sort invoices")
        for title, sort_column, descending in [
            ("Newest first", 2, True),
            ("Oldest first", 2, False),
            ("Due date, earliest first", 3, False),
            ("Due date, latest first", 3, True),
            ("Highest total", 4, True),
            ("Lowest total", 4, False),
            ("Client A to Z", 0, False),
            ("Client Z to A", 0, True),
            ("Invoice number, descending", 1, True),
            ("Invoice number, ascending", 1, False),
            ("Highest balance", 7, True),
            ("Most collected", 8, True),
            ("Most recently paid", 9, True),
            ("Payment status", 5, False),
        ]:
            if (sort_column, descending) in {(4, True), (0, False), (7, True)}:
                menu.addSeparator()
            order = Qt.SortOrder.DescendingOrder if descending else Qt.SortOrder.AscendingOrder
            menu.choice(
                title,
                self.proxy.sortColumn() == sort_column and self.proxy.sortOrder() == order,
                lambda c=sort_column, o=order: self.table.sortByColumn(c, o),
            )
        menu.below(self.sort_button)

    def reset(self) -> None:
        self.ranges = Ranges()
        self.search.clear()
        self.client.setCurrentIndex(0)
        self.month.setCurrentIndex(0)
        self.tabs.buttons()[0].setChecked(True)
        self.filter()

    def empty_clicked(self) -> None:
        if self.library.records:
            self.reset()
        else:
            self.edit_requested.emit(None, "new")

    def visible_records(self) -> list[Record]:
        return [self.proxy.index(i, 0).data(Qt.ItemDataRole.UserRole) for i in range(self.proxy.rowCount())]

    def filter(self) -> None:
        self.proxy.configure(
            InvoiceQuery(
                self.search.text(),
                self.client.currentData(),
                self.tabs.checkedButton().text().lower(),
                self.month.currentData(),
                self.ranges,
            )
        )
        matches = self.visible_records()
        self.print_button.setEnabled(bool(matches))
        self.export_button.setEnabled(bool(matches))
        self.update_selection()
        count = self.ranges.active_count()
        self.advanced.setText(f"Filters ({count})" if count else "Filters")
        charting = self.view.charts
        self.layout().setStretchFactor(self.register, 0 if charting and matches else 1)
        self.chart_area.setVisible(charting and bool(matches))
        self.sort_button.setVisible(not charting)
        self.table.setVisible(bool(matches) and not self.view.grid and not charting)
        self.grid.setVisible(bool(matches) and self.view.grid)
        self.empty.setVisible(not matches)
        self.empty_text.setText(
            "No matching invoices" if self.library.records else "Create your first invoice"
        )
        self.empty_action.setText("Clear filters" if self.library.records else "New invoice")
        self.summary.display(matches)
        if charting:
            self.charts.display(matches)

    def inspect_group(self, point: BillingBucket):
        self.open_records(list(point.records))

    def open_records(self, records: list[Record], position: int = 0):
        if 0 <= position < len(records):
            reader = Reader(self, self.library, records, position)
            reader.open()

    def switch(self) -> None:
        if self.view.charts:
            self.filter()
            self.charts.plot.setFocus()
            return
        previous = self.active_list
        current = self.grid if self.view.grid else self.table
        self.active_list = current
        selected = previous.selectionModel().selection()
        index = previous.currentIndex()
        self.filter()
        current.setFocus()
        flags = QItemSelectionModel.SelectionFlag
        current.selectionModel().select(selected, flags.ClearAndSelect | flags.Rows)
        if index.isValid():
            current.selectionModel().setCurrentIndex(index, flags.NoUpdate)
            current.scrollTo(index)
        self.update_selection()

    def select_record(self, position: int) -> None:
        index = self.proxy.index(position, 0)
        if self.view.charts:
            self.view.group.button(0).click()
        if self.view.grid:
            self.grid.setCurrentIndex(index)
            self.grid.scrollTo(index)
        else:
            self.table.selectRow(position)
            self.table.scrollTo(index)

    def selected_rows(self) -> set[int]:
        if self.view.charts:
            return set()
        view = self.grid if self.view.grid else self.table
        return {idx.row() for idx in view.selectionModel().selectedIndexes()}

    def update_selection(self) -> None:
        selected = len(self.selected_rows())
        self.count.setText(
            f"{selected} selected"
            if selected > 1
            else f"{self.proxy.rowCount()} of {len(self.library.records)} invoices"
        )

    def choose_print(self) -> None:
        dialog = PrintSelection(self, self.visible_records(), self.selected_rows())
        dialog.accepted.connect(lambda: self.print_records(dialog.selected()))
        dialog.open()

    def print_records(self, records: list[Record]) -> None:
        print_invoices(self, ((r.pdf_path.name, invoice_bytes(r, self.library)) for r in records))

    def clicked_invoice(self, index: QModelIndex) -> None:
        modifiers = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier
        if not QApplication.keyboardModifiers() & modifiers:
            self.activate(index)

    def activate(self, index: QModelIndex) -> None:
        if not index.isValid():
            return
        if index.column() == 6:
            self.context(self.table.visualRect(index).center())
            return
        reader = Reader(self, self.library, self.visible_records(), index.row())
        reader.finished.connect(lambda: self.select_record(reader.position))
        reader.open()

    def selected_context(self, view: QAbstractItemView) -> None:
        index = view.currentIndex()
        if index.isValid():
            view.scrollTo(index)
            self.context(view.visualRect(index).intersected(view.viewport().rect()).center(), view)

    def context(self, pos, view=None) -> None:
        view = view or self.table
        index = view.indexAt(pos)
        if not index.isValid():
            return
        record = index.data(Qt.ItemDataRole.UserRole)
        selected = self.selected_rows()
        if index.row() not in selected:
            view.setCurrentIndex(index.siblingAtColumn(0))
            selected = {index.row()}
        menu = ActionMenu(self, f"Actions for {record.spec.invoice_number}")
        menu.command("Open invoice", "eye", lambda: self.activate(index.siblingAtColumn(0)))
        menu.command("Edit invoice", "pencil", lambda: self.edit_requested.emit(record, "edit"))
        if record.status != "Paid":
            menu.command("Record payment", "banknote", lambda: self.edit_requested.emit(record, "payment"))
        menu.command("IDSL costs", "briefcase-business", lambda: edit_costs(self, self.library, record))
        menu.addSeparator()
        menu.command("Duplicate", "copy", lambda: self.edit_requested.emit(record, "duplicate"))
        try:
            parse_date("01 " + record.spec.billing_period)
        except ValueError:
            pass
        else:
            menu.command(
                "Repeat next month", "calendar-sync", lambda: self.edit_requested.emit(record, "monthly")
            )
        menu.addSeparator()
        menu.command(
            "Share via WhatsApp",
            "message-circle",
            lambda: share_invoice(self, self.library, record, self.contact_changed.emit),
        )
        menu.command("Print invoice", "printer", lambda: self.print_records([record]))
        if len(selected) > 1:
            batch = [self.proxy.index(row, 0).data(Qt.ItemDataRole.UserRole) for row in sorted(selected)]
            menu.command(f"Print selected ({len(batch)})", "printer", lambda: self.print_records(batch))
        menu.command("Regenerate PDF", "refresh-cw", lambda: self.regenerate(record))
        menu.command("Open folder", "folder", lambda: open_path(self, record.path.parent))
        menu.popup(view.viewport().mapToGlobal(pos))

    def export_menu(self) -> None:
        menu = ActionMenu(self, "Export invoices")
        menu.command("Filtered report (.csv)", "file-text", self.export_csv)
        menu.command("Filtered PDFs (.zip)", "download", self.export_pdfs)
        menu.below(self.export_button)

    def export_pdfs(self) -> None:
        records = self.visible_records()
        if not records:
            show_error(self, "There are no invoices in this view.")
            return
        name, _ = QFileDialog.getSaveFileName(self, "Export saved PDFs", "Invoices.zip", "ZIP (*.zip)")
        if name:
            try:
                by_path = {record.pdf_path: record for record in records}
                export_archive(
                    Path(name),
                    [(r.pdf_path, r.pdf_path.name) for r in records],
                    read=lambda path: saved_pdf(by_path[path], self.library),
                )
                self.feedback.emit(f"Exported {len(records)} PDFs")
            except DOCUMENT_ERRORS as exc:
                show_error(self, exc)

    def export_csv(self) -> None:
        records = self.visible_records()
        if not records:
            show_error(self, "There are no invoices in this view.")
            return
        name, _ = QFileDialog.getSaveFileName(self, "Export filtered invoices", "Invoices.csv", "CSV (*.csv)")
        if not name:
            return
        output = StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "Invoice",
                "Client",
                "Project",
                "Billing period",
                "Issued",
                "Due date",
                "Status",
                "Paid date",
                "Total BDT",
                "Paid BDT",
                "Due BDT",
            ]
        )
        for record in records:
            spec = record.spec
            text = [
                spec.invoice_number,
                spec.client.name,
                spec.project,
                spec.billing_period,
                spec.issue_date,
                spec.due_date,
                record.status,
                spec.paid_date,
            ]
            cells = [
                "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value for value in text
            ]
            writer.writerow(
                [*cells, spec.totals.grand_total, spec.totals.paid_amount, spec.totals.balance_due]
            )
        try:
            path = export_path(Path(name), ".csv")
            write_files(path.parent, {path.name: output.getvalue().encode("utf-8-sig")})
            self.feedback.emit(f"Exported {len(records)} invoices to CSV")
        except (OSError, ValueError) as exc:
            show_error(self, exc)
