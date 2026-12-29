"""In-memory, paged preview using the exact PDF bytes produced by ReportLab."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QSize, Qt, QTimer
from PySide6.QtGui import QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtPdf import QPdfDocument
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QLabel,
    QScrollArea,
    QWidget,
)

from ..storage import export_path, write_files
from .feedback import show_error
from .printing import print_invoices
from .ui import button, column, label, panel, row


class Preview(QWidget):
    def __init__(self):
        super().__init__()
        self.buffer = QBuffer(self)
        self.doc = QPdfDocument(self)
        self.index = 0
        self.zoom = 1.0
        self.filename = "Invoice.pdf"
        self.back = button("", lambda: self.step(-1), "chevron-left", "icon", "Previous page")
        self.forward = button("", lambda: self.step(1), "chevron-right", "icon", "Next page")
        self.counter = label("", "small")
        self.save = button("", self.export, "download", "icon", "Export PDF")
        self.print_btn = button("", self.print_pdf, "printer", "icon", "Print")
        QShortcut(QKeySequence.StandardKey.Print, self).activated.connect(self.print_btn.click)
        self.page = QLabel()
        self.page.setObjectName("paper")
        self.page.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.page.setTextFormat(Qt.TextFormat.PlainText)
        self.page.setWordWrap(True)
        self.view = QScrollArea()
        self.view.setWidget(self.page)
        self.view.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self.view.setStyleSheet("QScrollArea {border: none;}")
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        block = panel("preview")
        content = column(block, 10, 6)
        content.addLayout(
            row(
                self.back,
                self.counter,
                self.forward,
                None,
                button("", lambda: self.scale(-0.25), "minus", "icon", "Zoom out"),
                button("", lambda: self.scale(0), "maximize", "icon", "Fit width"),
                button("", lambda: self.scale(0.25), "plus", "icon", "Zoom in"),
                None,
                self.print_btn,
                self.save,
                spacing=3,
            )
        )
        content.addWidget(self.view)
        column(self).addWidget(block)
        self.resize_delay = QTimer(self, singleShot=True, interval=60)
        self.resize_delay.timeout.connect(self.paint_page)
        self.doc.statusChanged.connect(self.document_state)
        self.clear("Add invoice details to preview your PDF.")

    def clear(self, message: str) -> None:
        self.doc.close()
        self.buffer.close()
        self.page.setText(message)
        self.page.resize(max(220, self.view.viewport().width() - 25), 170)
        self.counter.clear()
        for widget in (self.back, self.forward, self.save, self.print_btn):
            widget.setEnabled(False)

    def load(self, data: bytes, filename: str) -> None:
        self.clear("")
        self.buffer.setData(data)
        self.buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        self.filename = filename
        self.doc.load(self.buffer)

    def document_state(self, status: QPdfDocument.Status) -> None:
        if status == QPdfDocument.Status.Error:
            self.page.setText("Could not read the PDF.")
        if status != QPdfDocument.Status.Ready:
            return
        self.index = min(self.index, self.doc.pageCount() - 1)
        self.save.setEnabled(True)
        self.print_btn.setEnabled(True)
        self.paint_page()

    def step(self, direction: int) -> None:
        self.index += direction
        self.view.verticalScrollBar().setValue(0)
        self.paint_page()

    def scale(self, delta: float) -> None:
        self.zoom = max(0.5, min(3, self.zoom + delta)) if delta else 1
        self.paint_page()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.resize_delay.start()

    def paint_page(self) -> None:
        if not self.doc.pageCount():
            self.page.resize(max(220, self.view.viewport().width() - 25), 170)
            return
        self.counter.setText(f"{self.index + 1} / {self.doc.pageCount()}")
        self.back.setEnabled(self.index > 0)
        self.forward.setEnabled(self.index < self.doc.pageCount() - 1)
        width = int(max(120, self.view.viewport().width() - 4) * self.zoom)
        page = self.doc.pagePointSize(self.index)
        size = QSize(width, round(width * page.height() / page.width()))
        ratio = self.devicePixelRatioF()
        # Transparent PDF margins must stay white even with a dark application palette.
        bitmap = QPixmap(size * ratio)
        bitmap.fill(Qt.GlobalColor.white)
        with QPainter(bitmap) as painter:
            painter.drawImage(0, 0, self.doc.render(self.index, size * ratio))
        bitmap.setDevicePixelRatio(ratio)
        self.page.setPixmap(bitmap)
        self.page.resize(size)

    def export(self) -> None:
        filename, _ = QFileDialog.getSaveFileName(self, "Export invoice", self.filename, "PDF files (*.pdf)")
        if filename:
            try:
                path = export_path(Path(filename), ".pdf")
                write_files(path.parent, {path.name: bytes(self.buffer.data())})
            except (ValueError, OSError) as exc:
                show_error(self, exc)

    def print_pdf(self) -> None:
        print_invoices(self, [(self.filename, bytes(self.buffer.data()))])


def show_pdf(parent: QWidget, data: bytes, filename: str) -> None:
    dialog = QDialog(parent)
    dialog.setWindowTitle(filename)
    dialog.resize(800, 940)
    preview = Preview()
    column(dialog, 10).addWidget(preview)
    preview.load(data, filename)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.open()
