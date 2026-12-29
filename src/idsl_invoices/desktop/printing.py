"""Select invoices and print their saved PDF pages in one Qt print job."""

from __future__ import annotations

from collections.abc import Iterable

from PySide6.QtCore import QObject, QRect, QSize, Qt
from PySide6.QtGui import QKeySequence, QPageSize, QPainter, QShortcut
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPrintSupport import QPrintDialog, QPrinter
from PySide6.QtWidgets import QDialog, QWidget

from ..billing import DOCUMENT_ERRORS, Record
from ..library import Library
from ..pdf.renderer import invoice_pdf
from .brand import BrandLogo
from .checkbox import CheckBox
from .documents import load_document, saved_pdf
from .feedback import show_error
from .ui import button, column, label, panel, row, scroll


def invoice_bytes(record: Record, library: Library) -> bytes:
    """Use the same saved or in-memory invoice for the reader and printer."""
    if record.pdf_path.exists() or record.pdf_path.is_symlink():
        return saved_pdf(record, library)
    library.check_settings()
    library.check_profile(record.client_id, record)
    return invoice_pdf(record.spec, library.issuer(record.raw.get("redacted", False)))


class PrintJob(QObject):
    """Validate the entire batch before opening a printer. Render one page at a time."""

    def __init__(self, invoices: Iterable[tuple[str, bytes]]):
        super().__init__()
        self.pages: list[tuple[QPdfDocument, int]] = []
        names = []
        for name, data in invoices:
            doc = load_document(self, name, data)
            names.append(name)
            self.pages.extend((doc, i) for i in range(doc.pageCount()))
        if not names:
            raise ValueError("Select at least one invoice to print.")
        self.title = names[0] if len(names) == 1 else f"IDSL - {len(names)} invoices"

    def request(self, parent: QWidget) -> None:
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        printer.setDuplex(QPrinter.DuplexMode.DuplexNone)
        printer.setDocName(self.title)
        dialog = QPrintDialog(printer, parent)
        dialog.setWindowTitle(f"Print {self.title}")
        dialog.setMinMax(1, len(self.pages))
        dialog.setOption(QPrintDialog.PrintDialogOption.PrintPageRange, True)
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self.send(printer)
        finally:
            dialog.deleteLater()

    def page_order(self, printer: QPrinter) -> list[int]:
        ranges = printer.pageRanges()
        numbers = list(range(len(self.pages)))
        if printer.printRange() == QPrinter.PrintRange.PageRange:
            if not ranges.isEmpty():
                numbers = [n for n in numbers if ranges.contains(n + 1)]
            else:
                numbers = numbers[max(0, printer.fromPage() - 1) : printer.toPage() or None]
        if not numbers:
            raise ValueError("The print range contains no invoice pages.")
        if printer.pageOrder() == QPrinter.PageOrder.LastPageFirst:
            numbers.reverse()
        if not printer.supportsMultipleCopies() and printer.copyCount() > 1:
            copies = printer.copyCount()
            if printer.collateCopies():
                return numbers * copies
            return [number for number in numbers for _ in range(copies)]
        return numbers

    def send(self, printer: QPrinter) -> None:
        numbers = self.page_order(printer)
        painter = QPainter()
        if not painter.begin(printer):
            raise RuntimeError("Unable to start the printer.")
        try:
            for position, number in enumerate(numbers):
                if position and not printer.newPage():
                    raise RuntimeError("The printer could not create another page.")
                doc, page = self.pages[number]
                bounds = painter.viewport()
                size = doc.pagePointSize(page).toSize()
                size.scale(bounds.size(), Qt.AspectRatioMode.KeepAspectRatio)
                target = QRect(bounds.topLeft(), size)
                target.moveCenter(bounds.center())
                # Bound raster memory to approximately 300 dpi on an A4 sheet.
                raster = size.scaled(QSize(2480, 3508), Qt.AspectRatioMode.KeepAspectRatio)
                image = doc.render(page, raster.boundedTo(size))
                if image.isNull():
                    raise RuntimeError(f"Could not render print page {number + 1}.")
                painter.fillRect(target, Qt.GlobalColor.white)
                painter.drawImage(target, image)
        except Exception:
            printer.abort()
            raise
        finally:
            finished = painter.end()
        if not finished:
            raise RuntimeError("The printer could not finish the job.")


def print_invoices(parent: QWidget, invoices: Iterable[tuple[str, bytes]]) -> None:
    try:
        PrintJob(invoices).request(parent)
    except DOCUMENT_ERRORS as exc:
        show_error(parent, exc, "Could not print invoices")


class PrintSelection(QDialog):
    def __init__(self, parent: QWidget, records: list[Record], selected: set[int]):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("Print invoices")
        self.resize(590, 500)
        body = column(self, 20, 14)
        body.addLayout(row(label("Print invoices", "h2"), None, BrandLogo(110, tagline=True)))
        body.addWidget(label("Selected invoices print together in the order shown.", "muted"))
        self.count = label("", "bold")
        body.addLayout(
            row(
                self.count,
                None,
                button("Select all", lambda: self.select(True), role="link"),
                button("Clear", lambda: self.select(False), role="link"),
            )
        )
        QShortcut(QKeySequence.StandardKey.SelectAll, self).activated.connect(lambda: self.select(True))
        container = panel()
        items = column(container, 12, 6)
        self.choices: list[tuple[Record, CheckBox]] = []
        self.changing_all = False
        for index, record in enumerate(records):
            spec = record.spec
            check = CheckBox(f"{spec.invoice_number}    {spec.client.name}".replace("&", "&&"))
            check.setToolTip(f"{spec.issue_date}   ·   {spec.billing_period}")
            check.setChecked(index in selected)
            check.toggled.connect(self.update_count)
            self.choices.append((record, check))
            if index:
                items.addWidget(panel("divider"))
            items.addLayout(row(check, None, label(f"BDT {spec.totals.grand_total:,.2f}", "small")))
        items.addStretch()
        body.addWidget(scroll(container), 1)
        self.proceed = button("Continue to print", self.accept, "printer", "primary")
        body.addLayout(row(None, button("Cancel", self.reject), self.proceed))
        self.update_count()

    def select(self, checked: bool) -> None:
        self.changing_all = True
        for _, check in self.choices:
            check.setChecked(checked)
        self.changing_all = False
        self.update_count()

    def selected(self) -> list[Record]:
        return [record for record, check in self.choices if check.isChecked()]

    def update_count(self) -> None:
        if self.changing_all:
            return
        count = len(self.selected())
        self.count.setText(f"{count} of {len(self.choices)} selected")
        self.proceed.setEnabled(count > 0)
