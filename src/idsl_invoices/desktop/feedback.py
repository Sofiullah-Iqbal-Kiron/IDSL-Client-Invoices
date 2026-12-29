"""Themed decision dialogs, error reports and temporary confirmations."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QFrame, QPlainTextEdit, QWidget

from .brand import BrandLogo
from .theme import colors, themes
from .ui import button, column, icon, label, row


class MessageDialog(QDialog):
    def __init__(
        self, parent: QWidget | None, title: str, message: str, action: str = "", *, destructive: bool = False
    ):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setAccessibleDescription(message)
        self.setMinimumWidth(450)
        body = column(self, 22, 18)
        body.addLayout(row(label(title, "h2"), None, BrandLogo(95)))
        if len(message) > 270 or message.count("\n") > 3:
            details = QPlainTextEdit(message)
            details.setReadOnly(True)
            details.setAccessibleName("Details")
            details.setFixedHeight(180)
        else:
            details = label(message, "message")
            details.setWordWrap(True)
            details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        body.addWidget(details)
        cancel = button("Cancel" if action else "Close", self.reject, role="" if action else "primary")
        cancel.setDefault(True)
        cancel.setFocus()
        actions = row(None, cancel)
        if action:
            actions.addWidget(button(action, self.accept, role="danger" if destructive else "primary"))
        body.addLayout(actions)


def confirm(parent: QWidget, title: str, message: str, action: str, *, destructive: bool = False) -> bool:
    dialog = MessageDialog(parent, title, message, action, destructive=destructive)
    result = dialog.exec()
    dialog.deleteLater()
    return result == QDialog.DialogCode.Accepted


def show_error(
    parent: QWidget | None, error: Exception | str, title: str = "Unable to complete action"
) -> None:
    dialog = MessageDialog(parent, title, str(error))
    if parent is None:
        dialog.exec()
    else:
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.open()


def open_path(parent: QWidget, path: Path) -> None:
    if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
        show_error(parent, f"Could not open {path}")


class Notice(QFrame):
    """Show a dismissible result without resizing the workspace."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("notice")
        self.mark = label("")
        self.message = label("", "bold")
        dismiss = button("", self.hide, "x", "icon", "Dismiss message")
        body = row(self.mark, self.message, dismiss)
        body.setContentsMargins(14, 5, 5, 5)
        self.setLayout(body)
        self.timer = QTimer(self, singleShot=True, interval=4500)
        self.timer.timeout.connect(self.hide)
        themes().changed.connect(self.refresh)
        self.refresh()
        self.hide()

    def refresh(self):
        self.mark.setPixmap(icon("circle-check", colors().status["Paid"][0]).pixmap(20, 20))

    def notify(self, text: str) -> None:
        self.message.setText(text)
        self.setAccessibleName(text)
        self.show()
        self.reposition()
        self.raise_()
        self.timer.start()

    def reposition(self) -> None:
        if self.isHidden():
            return
        parent = self.parentWidget()
        ideal_width = self.message.fontMetrics().horizontalAdvance(self.message.text()) + 108
        width = min(parent.width() - 36, ideal_width)
        self.message.setWordWrap(width < ideal_width)
        self.setFixedWidth(width)
        self.adjustSize()
        self.move((parent.width() - width) // 2, parent.height() - self.height() - 20)
