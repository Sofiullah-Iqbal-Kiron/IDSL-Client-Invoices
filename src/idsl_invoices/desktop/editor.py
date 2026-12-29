"""Invoice composition with payment handling and a live A4 preview."""

from __future__ import annotations

from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal

from PySide6.QtCore import QObject, Qt, QThreadPool, QTimer, Signal, Slot
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QSizePolicy,
    QWidget,
)

from ..billing import (
    DOCUMENT_ERRORS,
    Record,
    billing_month,
    display_date,
    is_default_note,
    monthly_copy,
    next_month,
    parse_date,
    payment_note,
)
from ..costs import Costs
from ..library import Library
from ..pdf.renderer import invoice_pdf
from ..schema import InvoiceItem, InvoiceSpec
from .brand import NUMBER_FONT, BrandLogo
from .checkbox import CheckBox
from .costs import CostDialog
from .date_picker import DateField
from .feedback import confirm, show_error
from .forms import ClientDialog, ItemDialog
from .inputs import ChoiceField, NumberField, TextArea, TextField, set_error
from .preview import Preview, show_pdf
from .ui import (
    FieldAction,
    SplitView,
    button,
    column,
    field,
    label,
    panel,
    row,
    scroll,
)


def section(layout, title: str):
    block = panel()
    layout.addWidget(block)
    box = column(block, 17, 9)
    box.addWidget(label(title, "h2"))
    return box


class RenderJob(QObject):
    ready = Signal(int, bytes, str, str)

    def __init__(self, revision: int, spec: InvoiceSpec, issuer: dict):
        super().__init__()
        self.revision = revision
        self.spec = spec
        self.issuer = issuer

    def run(self) -> None:
        try:
            data = invoice_pdf(self.spec, self.issuer)
        except DOCUMENT_ERRORS as exc:
            self.ready.emit(self.revision, b"", "", str(exc))
        else:
            self.ready.emit(self.revision, data, self.spec.safe_filename + ".pdf", "")


class Editor(QWidget):
    closed = Signal()
    saved = Signal(object)

    def __init__(
        self,
        library: Library,
        record: Record | None = None,
        duplicate: bool = False,
        client: str = "",
        payment: bool = False,
        monthly: bool = False,
    ):
        super().__init__()
        self.library = library
        self.original = None if duplicate else record
        self.costs = self.original.costs if self.original else Costs()
        self.dirty = False
        self.revision = 0
        self.timer = QTimer(self, singleShot=True, interval=400)
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.timer.timeout.connect(self.refresh)
        self.raw = deepcopy(record.raw) if record else {}
        self.monthly = monthly
        if monthly:
            issue = next_month(parse_date(record.spec.issue_date))
            self.raw = monthly_copy(record, library.next_number(issue.year))
        self.items = self.raw.get("items", [])
        self.previous_id = record.client_id if record else client
        self.auto_number = not self.original
        self.auto_terms = not self.original
        self.page = column(self, 0, 0)
        top = panel("top")
        header = column(top, 14)
        self.heading = label("Edit invoice" if self.original else "New invoice", "h2")
        self.preview = Preview()
        self.open_preview = button("Preview", self.full_preview, "eye")
        self.cost_button = button("IDSL costs", self.edit_costs, "briefcase-business", "link")
        header.addLayout(
            row(
                button("", self.close_editor, "arrow-left", "icon", "Back to invoices"),
                BrandLogo(100),
                self.heading,
                None,
                self.cost_button,
                self.open_preview,
                button("Save invoice", self.save, "check", "primary"),
            )
        )
        self.page.addWidget(top)
        body = QWidget()
        margins = column(body, 16)
        self.page.addWidget(body, 1)
        self.split = SplitView(Qt.Orientation.Horizontal)
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(14)
        margins.addWidget(self.split, 1)
        form = QWidget()
        self.content = column(form, 0, 12)
        self.scroll = scroll(form)
        self.scroll.setMinimumWidth(465)
        self.split.addWidget(self.scroll)
        self.split.addWidget(self.preview)
        self.split.setSizes([570, 520])
        self.make_details(duplicate)
        self.make_items()
        self.make_totals()
        self.content.addStretch()
        self.error = label("", "error")
        self.error.setWordWrap(True)
        self.error.hide()
        margins.addWidget(self.error)
        self.summary = label("", "accent")
        margins.addWidget(self.summary)
        self.redraw_items()
        self.connect_changes()
        self.payment_fields()
        self.discount_fields()
        if payment:
            self.state.setCurrentText("Paid")
            QTimer.singleShot(0, lambda: self.scroll.ensureWidgetVisible(self.state))
        self.shortcut = QShortcut(QKeySequence.StandardKey.Save, self)
        self.shortcut.activated.connect(self.save)
        self.refresh()

    def make_details(self, duplicate: bool) -> None:
        today = date.today()
        existing = self.original
        issue = parse_date(self.raw["issueDate"]) if existing or self.monthly else today
        due = parse_date(self.raw["dueDate"]) if existing or self.monthly else today + timedelta(days=7)
        self.client = ChoiceField([])
        self.client.setAccessibleName("Invoice client")
        self.client.setMinimumWidth(160)
        self.populate_clients(self.previous_id)
        self.number = TextField(
            existing.spec.invoice_number if existing else self.library.next_number(issue.year)
        )
        number_font = self.number.font()
        number_font.setFamily(NUMBER_FONT)
        self.number.setFont(number_font)
        suggest = FieldAction(self.number, "refresh-cw", QLineEdit.ActionPosition.TrailingPosition)
        suggest.setToolTip("Use next available invoice number")
        suggest.triggered.connect(self.suggest_number)
        self.issue = DateField(issue)
        self.due = DateField(due)
        self.terms = TextField(self.raw.get("paymentTerms", "") if existing or self.monthly else "Net 7")
        self.period = TextField(self.raw.get("billingPeriod", billing_month(issue)))
        self.project = TextField(
            self.raw.get("project", ""), "Project or service", glyph="briefcase-business"
        )
        self.reference = TextField(self.raw.get("poNumber", ""), "Optional", glyph="hash")
        box = section(self.content, "Invoice details")
        box.addLayout(row(self.client, button("New client", self.add_client, "user-plus", "link")))
        grid = QGridLayout()
        box.addLayout(grid)
        field(grid, 0, 0, "Invoice number", self.number)
        field(grid, 0, 1, "PO or reference", self.reference)
        field(grid, 1, 0, "Issue date", self.issue)
        field(grid, 1, 1, "Due date", self.due)
        field(grid, 2, 0, "Payment terms", self.terms)
        field(grid, 2, 1, "Billing period", self.period)
        field(grid, 3, 0, "Engagement", self.project, 2)
        if duplicate:
            hint = label("Review the copied billing period and service dates before saving.", "small")
            hint.setWordWrap(True)
            box.addWidget(hint)

    def populate_clients(self, selected: str) -> None:
        self.client.clear()
        self.client.addItem("Select a client", "")
        for key, data in sorted(self.library.clients.items(), key=lambda pair: pair[1]["name"].casefold()):
            self.client.addItem(data["name"], key)
        if self.original and self.original.client_id not in self.library.clients:
            self.client.addItem(self.original.spec.client.name, self.original.client_id)
        self.client.setCurrentIndex(max(0, self.client.findData(selected)))

    def add_client(self) -> None:
        dialog = ClientDialog(self, self.library)
        dialog.accepted.connect(lambda: self.populate_clients(dialog.key))
        dialog.open()

    def make_items(self) -> None:
        box = section(self.content, "Line items")
        self.list_container = QWidget()
        self.list_area = column(self.list_container, 0, 4)
        box.addWidget(self.list_container)
        box.addLayout(row(button("Add item", self.edit_item, "plus", "soft"), None))

    def redraw_items(self) -> None:
        while self.list_area.count():
            self.list_area.takeAt(0).widget().deleteLater()
        if not self.items:
            self.list_area.addWidget(label("Add a service, product or charge.", "muted"))
        for index, raw in enumerate(self.items):
            item = InvoiceItem.from_dict(raw)
            wrapper = QWidget()
            content = QHBoxLayout(wrapper)
            content.setContentsMargins(0, 4, 0, 4)
            content.setSpacing(3)
            column_box = QWidget()
            info = column(column_box, 0, 2)
            title = label(item.title, "bold")
            title.setWordWrap(True)
            title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            info.addWidget(title)
            info.addWidget(label(f"{item.quantity_display} × {item.unit_price:,.2f} BDT", "small"))
            content.addWidget(column_box, 1)
            content.addWidget(label(f"{item.line_total:,.2f}", "bold"))
            for name, tip, action, enabled in [
                ("arrow-up", "Move up", lambda i=index: self.move_item(i, -1), index > 0),
                (
                    "arrow-down",
                    "Move down",
                    lambda i=index: self.move_item(i, 1),
                    index < len(self.items) - 1,
                ),
                ("pencil", "Edit item", lambda i=index: self.edit_item(i), True),
                ("trash-2", "Remove item", lambda i=index: self.remove_item(i), True),
            ]:
                control = button("", action, name, "icon", tip)
                control.setEnabled(enabled)
                content.addWidget(control)
            self.list_area.addWidget(wrapper)
            self.list_area.addWidget(panel("divider"))

    def edit_item(self, index: int | None = None) -> None:
        dialog = ItemDialog(self, self.items[index] if index is not None else None)

        def update_item():
            if index is None:
                self.items.append(dialog.raw)
            else:
                self.items[index] = dialog.raw
            self.redraw_items()
            self.changed()

        dialog.accepted.connect(update_item)
        dialog.open()

    def remove_item(self, index: int) -> None:
        if confirm(
            self, "Remove item", "Remove this line item from the invoice?", "Remove", destructive=True
        ):
            self.items.pop(index)
            self.redraw_items()
            self.changed()

    def move_item(self, index: int, step: int) -> None:
        self.items.insert(index + step, self.items.pop(index))
        self.redraw_items()
        self.changed()

    def make_totals(self) -> None:
        raw = self.raw
        spec = self.original.spec if self.original else None
        box = section(self.content, "VAT and discounts")
        self.vat = NumberField(str(raw.get("vatPercent", 0)), "%")
        self.discount_type = ChoiceField(["Fixed amount", "Percentage", "Match VAT"])
        percent = Decimal(str(raw.get("discountPercent", 0)))
        self.discount = NumberField(str(percent or raw.get("discount", 0)), "BDT")
        self.discount_label = TextField(raw.get("discountLabel", ""), "Discount")
        self.after_vat = CheckBox("Apply discount after VAT")
        self.after_vat.setChecked(raw.get("discountAfterVat", False))
        if percent:
            self.discount_type.setCurrentIndex(1)
        elif raw.get("matchVat"):
            self.discount_type.setCurrentIndex(2)
        grid = QGridLayout()
        box.addLayout(grid)
        field(grid, 0, 0, "VAT rate", self.vat)
        field(grid, 0, 1, "Discount type", self.discount_type)
        field(grid, 1, 0, "Discount", self.discount)
        field(grid, 1, 1, "Discount label", self.discount_label)
        box.addWidget(self.after_vat)
        self.breakdown = label("", "small")
        self.breakdown.setWordWrap(True)
        box.addWidget(self.breakdown)

        box = section(self.content, "Payment")
        self.state = ChoiceField(["Unpaid", "Partial", "Paid"])
        self.state.setCurrentText(self.original.status if self.original else "Unpaid")
        self.advance = NumberField(str(spec.totals.paid_amount) if spec and not spec.is_paid else "0", "BDT")
        self.dated = CheckBox("Payment date")
        self.dated.setChecked(bool(spec and spec.paid_date))
        self.paid_date = DateField(parse_date(spec.paid_date) if spec and spec.paid_date else date.today())
        self.words = TextField(raw.get("amountInWords", "") if spec else "", "Automatic")
        self.notes = TextArea(raw.get("notes", "") if spec else self.default_note(), 82)
        self.redacted = CheckBox("Hide bank and mobile payment numbers on this invoice")
        self.redacted.setChecked(raw.get("redacted", False))
        if self.library.issuer()["payment"].get("redacted", True):
            self.redacted.setChecked(True)
            self.redacted.setEnabled(False)
            self.redacted.setToolTip("Enable payment details in Settings first.")
        grid = QGridLayout()
        box.addLayout(grid)
        field(grid, 0, 0, "Status", self.state)
        field(grid, 0, 1, "Amount received", self.advance)
        self.paid_date.setAccessibleName("Payment date")
        grid.addWidget(self.dated, 2, 0)
        grid.addWidget(self.paid_date, 2, 1)
        field(grid, 2, 0, "Amount in words override", self.words, 2)
        field(grid, 3, 0, "Terms and payment note", self.notes, 2)
        box.addWidget(self.redacted)

    def default_note(self) -> str:
        return payment_note(self.number.text().strip(), self.state.currentText() == "Paid")

    def connect_changes(self) -> None:
        for widget in (
            self.number,
            self.terms,
            self.period,
            self.project,
            self.reference,
            self.vat,
            self.discount,
            self.discount_label,
            self.words,
            self.advance,
        ):
            widget.textChanged.connect(self.changed)
        for widget in (self.client, self.discount_type, self.state):
            widget.currentIndexChanged.connect(self.changed)
        for widget in (self.redacted, self.after_vat, self.dated):
            widget.toggled.connect(self.changed)
        self.dated.toggled.connect(self.paid_date.setEnabled)
        self.paid_date.dateChanged.connect(self.changed)
        self.state.currentIndexChanged.connect(self.status_changed)
        self.discount_type.currentIndexChanged.connect(self.discount_fields)
        self.issue.dateChanged.connect(self.dates_changed)
        self.due.dateChanged.connect(self.dates_changed)
        self.number.textEdited.connect(self.number_edited)
        self.terms.textEdited.connect(self.terms_edited)
        self.notes.textChanged.connect(self.changed)

    def number_edited(self) -> None:
        self.auto_number = False
        if not self.notes.document().isModified() and not self.original:
            self.notes.setPlainText(self.default_note())

    def terms_edited(self) -> None:
        self.auto_terms = False

    def suggest_number(self) -> None:
        self.auto_number = True
        self.number.setText(self.library.next_number(self.issue.date().year()))
        if not self.notes.document().isModified() and not self.original:
            self.notes.setPlainText(self.default_note())

    def dates_changed(self) -> None:
        set_error(self.due)
        if self.auto_number:
            self.suggest_number()
        if self.auto_terms or self.terms.text().startswith("Net "):
            days = self.issue.date().daysTo(self.due.date())
            self.terms.setText(f"Net {days}" if days > 0 else "Due on receipt")
        self.changed()

    def payment_fields(self) -> None:
        self.advance.setEnabled(self.state.currentText() == "Partial")
        if not self.advance.isEnabled():
            self.advance.set_calculated(0)
        received = self.state.currentText() != "Unpaid"
        self.dated.setEnabled(received)
        self.paid_date.setEnabled(received and self.dated.isChecked())

    def status_changed(self) -> None:
        if self.state.currentText() == "Paid":
            self.paid_date.setDate(date.today())
        self.dated.setChecked(self.state.currentText() == "Paid")
        self.payment_fields()
        if not self.notes.document().isModified() and is_default_note(
            self.notes.toPlainText(), self.number.text().strip()
        ):
            self.notes.setPlainText(self.default_note())

    def discount_fields(self) -> None:
        self.discount.set_unit("%" if self.discount_type.currentIndex() == 1 else "BDT")
        match = self.discount_type.currentIndex() == 2
        if match:
            self.after_vat.setChecked(True)
            self.discount.set_calculated(0)
        self.after_vat.setEnabled(not match)
        self.discount.setEnabled(not match)

    def changed(self) -> None:
        self.dirty = True
        self.revision += 1
        self.preview.save.setEnabled(False)
        self.preview.print_btn.setEnabled(False)
        self.timer.start()

    def values(self) -> tuple[str, dict]:
        number = self.number.text().strip()
        try:
            if not number:
                raise ValueError("Enter an invoice number.")
            self.library.numbers.require_available(
                number, self.original.path.parent if self.original else None
            )
        except ValueError as exc:
            set_error(self.number, str(exc))
            raise
        set_error(self.number)
        key = self.client.currentData()
        if self.due.date() < self.issue.date():
            error = "Due date must be on or after the issue date."
            set_error(self.due, error)
            raise ValueError(error)
        set_error(self.due)
        if not key:
            raise ValueError("Select a client to preview this invoice.")
        if not self.items:
            raise ValueError("Add at least one line item.")
        paid = self.state.currentText() == "Paid"
        partial = self.state.currentText() == "Partial"
        mode = self.discount_type.currentIndex()
        raw = dict(self.raw)
        if key != self.previous_id:
            raw.pop("client", None)
        raw.pop("status", None)
        raw.update(
            invoiceNumber=number,
            issueDate=display_date(self.issue.date().toPython()),
            dueDate=display_date(self.due.date().toPython()),
            paymentTerms=self.terms.text().strip(),
            billingPeriod=self.period.text().strip(),
            project=self.project.text().strip(),
            poNumber=self.reference.text().strip(),
            items=self.items,
            paid=paid,
            paidDate=display_date(self.paid_date.date().toPython())
            if (paid or partial) and self.dated.isChecked()
            else "",
            paidAmount=self.advance.text().strip() if partial else 0,
            vatPercent=self.vat.text().strip() or 0,
            discount=(self.discount.text().strip() or 0) if mode == 0 else 0,
            discountPercent=(self.discount.text().strip() or 0) if mode == 1 else 0,
            matchVat=mode == 2,
            discountLabel=self.discount_label.text().strip(),
            discountAfterVat=self.after_vat.isChecked(),
            amountInWords=self.words.text().strip(),
            notes=self.notes.toPlainText().strip(),
            redacted=self.redacted.isChecked(),
        )
        spec = self.library.specification(key, raw, self.original)
        if mode == 2:
            raw["discount"] = str(spec.totals.vat_amount)
        if paid:
            raw["paidAmount"] = str(spec.totals.grand_total)
        if partial and not 0 < spec.totals.paid_amount < spec.totals.grand_total:
            error = "Partial payment must be greater than zero and less than the invoice total."
            set_error(self.advance, error)
            raise ValueError(error)
        set_error(self.advance)
        return key, raw

    def refresh(self) -> None:
        self.timer.stop()
        try:
            key, raw = self.values()
            spec = self.library.specification(key, raw, self.original)
            job = RenderJob(self.revision, spec, self.library.issuer(raw["redacted"]))
            job.ready.connect(self.rendered, Qt.ConnectionType.QueuedConnection)
            self.pool.clear()
            self.pool.start(job.run)
            t = spec.totals
            self.breakdown.setText(
                f"Subtotal {t.subtotal:,.2f}    +    VAT {t.vat_amount:,.2f}    -    Discount {t.discount:,.2f}"
            )
            self.summary.setText(f"BDT {t.grand_total:,.2f} total     ·     BDT {t.balance_due:,.2f} due")
            if self.state.currentText() != "Partial":
                self.advance.set_calculated(t.paid_amount)
            if raw["matchVat"]:
                self.discount.set_calculated(t.discount)
            self.error.hide()
        except DOCUMENT_ERRORS as exc:
            self.preview.clear(str(exc))
            self.summary.clear()
            self.breakdown.clear()
            self.error.setText(str(exc))
            self.error.setVisible(self.dirty)

    @Slot(int, bytes, str, str)
    def rendered(self, revision: int, data: bytes, filename: str, error: str) -> None:
        if revision != self.revision:
            return
        if error:
            self.error.setText(error)
            self.error.show()
            self.preview.clear(error)
        else:
            self.preview.load(data, filename)

    def full_preview(self) -> None:
        try:
            key, raw = self.values()
            spec = self.library.specification(key, raw, self.original)
            data = invoice_pdf(spec, self.library.issuer(raw["redacted"]))
            show_pdf(self, data, spec.safe_filename + ".pdf")
        except DOCUMENT_ERRORS as exc:
            show_error(self, exc)

    def edit_costs(self) -> None:
        try:
            key, raw = self.values()
            spec = self.library.specification(key, raw, self.original)
        except DOCUMENT_ERRORS:
            spec = None

        def apply(costs: Costs) -> None:
            if costs != self.costs:
                self.costs = costs
                self.dirty = True

        dialog = CostDialog(self, spec, self.costs, apply, draft=True)
        dialog.open()

    def save(self) -> None:
        try:
            if self.original and not self.revision and self.costs != self.original.costs:
                self.library.save_costs(self.original, self.costs)
                self.dirty = False
                self.closed.emit()
                return
            key, raw = self.values()
            if (
                self.original
                and (
                    self.original.spec.invoice_number != raw["invoiceNumber"]
                    or self.original.client_id != key
                )
                and not confirm(
                    self, "Move invoice", "Move this invoice to its updated client or number?", "Move invoice"
                )
            ):
                return
            record = self.library.save_invoice(key, raw, self.original, costs=self.costs)
        except DOCUMENT_ERRORS as exc:
            show_error(self, exc)
            return
        self.dirty = False
        self.saved.emit(record)

    def can_leave(self) -> bool:
        if not self.dirty:
            return True
        return confirm(
            self,
            "Unsaved invoice",
            "Discard unsaved changes to this invoice?",
            "Discard changes",
            destructive=True,
        )

    def stop_preview(self) -> None:
        self.timer.stop()
        self.revision += 1
        self.pool.clear()
        self.pool.waitForDone()

    def close_editor(self) -> None:
        if self.can_leave():
            self.closed.emit()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.preview.setVisible(self.width() >= 880)
