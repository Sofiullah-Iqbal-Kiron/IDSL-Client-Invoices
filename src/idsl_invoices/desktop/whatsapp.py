"""Prepare one saved invoice for a client chat in regular WhatsApp."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QMimeData, QPoint, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QDrag, QKeySequence, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QDialog, QFrame, QWidget

from ..billing import DOCUMENT_ERRORS, Record
from ..contacts import whatsapp_number
from ..library import Library
from ..storage import read_object
from .brand import BrandLogo
from .documents import load_document, saved_pdf
from .feedback import open_path, show_error
from .forms import ClientDialog
from .preview import show_pdf
from .ui import button, column, label, row


def pdf_mime(path: Path) -> QMimeData:
    url = QUrl.fromLocalFile(str(path.absolute()))
    mime = QMimeData()
    mime.setUrls([url])
    # Avoid presenting a local workspace path as a chat message in text-only targets.
    mime.setText("")
    if sys.platform.startswith("linux"):
        mime.setData("x-special/gnome-copied-files", b"copy\n" + bytes(url.toEncoded()))
    return mime


class Attachment(QFrame):
    def __init__(self, dialog: WhatsAppDialog):
        super().__init__(dialog)
        self.dialog = dialog
        self.setObjectName("attachment")
        self.start: QPoint | None = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        path = dialog.record.pdf_path
        doc = load_document(self, path.name, dialog.data)
        self.thumbnail = QPixmap(120, 170)
        self.thumbnail.fill(Qt.GlobalColor.white)
        with QPainter(self.thumbnail) as painter:
            painter.drawImage(0, 0, doc.render(0, QSize(120, 170)))
        self.thumbnail.setDevicePixelRatio(2)
        image = label("")
        image.setPixmap(self.thumbnail)
        details = QWidget()
        body = column(details, 0, 4)
        name = label(path.name, "bold")
        name.setWordWrap(True)
        body.addWidget(name)
        pages = doc.pageCount()
        body.addWidget(
            label(f"{pages} page{'s' if pages != 1 else ''}   ·   {len(dialog.data) / 1024:,.0f} KB", "small")
        )
        body.addWidget(label("Drag this PDF into the chat", "muted"))
        layout = row(
            image,
            details,
            button("", dialog.preview, "eye", "icon", "Preview PDF"),
            button("", lambda: open_path(dialog, path.parent), "folder-open", "icon", "Open invoice folder"),
        )
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setStretch(1, 1)
        self.setLayout(layout)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.start = event.position().toPoint()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.start is None or not event.buttons() & Qt.MouseButton.LeftButton:
            return
        if (event.position().toPoint() - self.start).manhattanLength() < QApplication.startDragDistance():
            return
        self.start = None
        if self.dialog.check_file():
            drag = QDrag(self)
            drag.setMimeData(pdf_mime(self.dialog.record.pdf_path))
            drag.setPixmap(self.thumbnail)
            drag.exec(Qt.DropAction.CopyAction)


class WhatsAppDialog(QDialog):
    contact_changed = Signal()

    def __init__(self, parent: QWidget, library: Library, record: Record):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.library = library
        self.record = record
        self.data = saved_pdf(record, library)
        self.setWindowTitle("Share via WhatsApp")
        self.setMinimumWidth(510)
        body = column(self, 22, 15)
        body.addLayout(row(label("Share via WhatsApp", "h2"), None, BrandLogo(110, tagline=True)))
        recipient = QWidget()
        profile = column(recipient, 0, 4)
        profile.addWidget(label("RECIPIENT", "caption"))
        client = label(record.spec.client.name, "bold")
        client.setWordWrap(True)
        profile.addWidget(client)
        self.phone = label("", "accent")
        profile.addWidget(self.phone)
        self.edit = button("Edit number", self.edit_number, "pencil", "link")
        self.local_profile = record.path.with_name("client.json").is_file()
        self.inline_profile = record.raw.get("client", {})
        self.edit.setVisible(
            record.client_id in library.clients and not self.local_profile and not self.inline_profile
        )
        body.addLayout(row(recipient, None, self.edit))
        self.attachment = Attachment(self)
        body.addWidget(self.attachment)
        paste = QKeySequence(QKeySequence.StandardKey.Paste).toString(QKeySequence.SequenceFormat.NativeText)
        hint = label(
            f"Paste the PDF in WhatsApp ({paste}) or drag it from here. "
            "Check the recipient and PDF attachment, then press Send in WhatsApp.",
            "message",
        )
        hint.setWordWrap(True)
        body.addWidget(hint)
        self.status = label("", "small")
        self.status.setWordWrap(True)
        body.addWidget(self.status)
        self.open_chat = button("Open WhatsApp", self.prepare, "message-circle", "primary")
        self.copy = button("Copy PDF", self.copy_pdf, "copy")
        body.addLayout(row(button("Close", self.reject), None, self.copy, self.open_chat))
        self.refresh_recipient()

    def recipient(self) -> str:
        local = self.record.path.with_name("client.json")
        if self.local_profile != local.is_file():
            raise ValueError("The client changed. Refresh before sharing.")
        path = local if self.local_profile else self.record.path.parent.parent / "client.json"
        profile = (
            self.record.profile if self.local_profile else self.library.clients.get(self.record.client_id)
        )
        if (read_object(path) if path.exists() else {}) != (profile or {}):
            raise ValueError("The client changed. Refresh and review the recipient before sharing.")
        profile = profile or {}
        inline = self.inline_profile
        # A changed name or phone must never inherit another recipient's WhatsApp override.
        if (
            "phoneWhatsApp" in inline
            or "phone" in inline
            or ("name" in inline and inline["name"].strip() != profile.get("name", "").strip())
        ):
            profile = inline
        if profile.get("name", "").strip() and profile["name"].strip() != self.record.spec.client.name:
            raise ValueError("The client name changed. Refresh before sharing.")
        return whatsapp_number(profile.get("phoneWhatsApp") or profile.get("phone", ""))

    def refresh_recipient(self):
        try:
            self.number = self.recipient()
        except DOCUMENT_ERRORS as exc:
            self.number = ""
            self.phone.setText("Number needed")
            self.status.setText(str(exc))
        else:
            self.phone.setText("+" + self.number)
            self.status.setText("Opening the chat also copies the PDF to your clipboard.")
        self.open_chat.setEnabled(bool(self.number))

    def edit_number(self):
        dialog = ClientDialog(self, self.library, self.record.client_id)
        dialog.accepted.connect(self.refresh_recipient)
        dialog.accepted.connect(self.contact_changed)
        dialog.open()
        dialog.entries["phoneWhatsApp"].setFocus()

    def preview(self):
        show_pdf(self, self.data, self.record.pdf_path.name)

    def check_file(self) -> bool:
        try:
            if saved_pdf(self.record, self.library) != self.data:
                raise ValueError("The saved PDF changed. Reopen sharing and review the new PDF.")
        except DOCUMENT_ERRORS as exc:
            show_error(self, exc, "Check invoice")
            return False
        return True

    def copy_pdf(self) -> bool:
        if not self.check_file():
            return False
        QApplication.clipboard().setMimeData(pdf_mime(self.record.pdf_path))
        self.status.setText("PDF copied. Paste it as a document or drag the file into the chat.")
        return True

    def prepare(self):
        try:
            if self.recipient() != self.number:
                raise ValueError("The client changed. Refresh and review the recipient before sharing.")
        except DOCUMENT_ERRORS as exc:
            show_error(self, exc, "Check recipient")
            return
        if not self.copy_pdf():
            return
        # Click-to-chat receives only international digits. Attachments stay local until the user pastes.
        if not QDesktopServices.openUrl(QUrl(f"https://wa.me/{self.number}")):
            show_error(
                self,
                "The PDF is copied. Open WhatsApp manually and check the recipient.",
                "Could not open WhatsApp",
            )


def share_invoice(parent: QWidget, library: Library, record: Record, refresh) -> None:
    try:
        dialog = WhatsAppDialog(parent, library, record)
    except DOCUMENT_ERRORS as exc:
        show_error(parent, exc, "Could not prepare invoice")
        return
    dialog.contact_changed.connect(refresh)
    dialog.open()
