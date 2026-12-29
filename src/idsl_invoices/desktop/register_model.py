"""Invoice table model, filtering and sorting."""

from __future__ import annotations

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QSortFilterProxyModel,
    Qt,
)
from PySide6.QtWidgets import (
    QWidget,
)

from ..billing import Record
from ..query import SORT_KEYS, InvoiceQuery, invoice_fields, sort_value

HEADINGS = [
    "Client",
    "Invoice",
    "Issued",
    "Due date",
    "Total (BDT)",
    "Status",
    "",
    "Balance",
    "Received",
    "Paid date",
]


class InvoiceModel(QAbstractTableModel):
    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.records = []
        self.search_text = []

    def replace(self, records: list[Record]) -> None:
        self.beginResetModel()
        self.records = list(records)
        self.search_text = [invoice_fields(record) for record in records]
        self.endResetModel()

    def rowCount(self, parent: QModelIndex):
        return 0 if parent.isValid() else len(self.records)

    def columnCount(self, parent: QModelIndex):
        return 0 if parent.isValid() else len(HEADINGS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return HEADINGS[section]
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        record = self.records[index.row()]
        spec = record.spec
        if role == Qt.ItemDataRole.UserRole:
            return record
        if role == Qt.ItemDataRole.ToolTipRole:
            if index.column() == 6:
                return "Invoice actions"
            return f"{spec.project}   ·   {spec.billing_period}\nBalance due   BDT {spec.totals.balance_due:,.2f}"
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.AccessibleTextRole):
            return (
                spec.client.name,
                spec.invoice_number,
                spec.issue_date,
                spec.due_date,
                f"{spec.totals.grand_total:,.2f}",
                record.status,
                "Actions",
                str(spec.totals.balance_due),
                str(spec.totals.paid_amount),
                spec.paid_date,
            )[index.column()]
        return None


class InvoiceFilter(QSortFilterProxyModel):
    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.query = InvoiceQuery()

    def configure(self, query: InvoiceQuery) -> None:
        if self.query == query:
            return
        self.beginFilterChange()
        self.query = query
        self.endFilterChange(QSortFilterProxyModel.Direction.Rows)

    def filterAcceptsRow(self, source_row, source_parent):
        model = self.sourceModel()
        return self.query.accepts(model.records[source_row], model.search_text[source_row])

    def lessThan(self, left, right):
        column = left.column()
        if column == 6:
            return left.row() < right.row()
        key = SORT_KEYS[column if column < 6 else column - 1]
        records = self.sourceModel().records
        return sort_value(records[left.row()], key) < sort_value(records[right.row()], key)
