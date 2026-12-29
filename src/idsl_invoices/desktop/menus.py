"""Shared popup actions for invoice and client views."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import QMenu, QWidget

from .theme import colors
from .ui import icon


def menu_shortcut(widget: QWidget, open_menu: Callable[[], None]) -> None:
    shortcut = QShortcut(widget)
    shortcut.setKeys([QKeySequence("Shift+F10"), QKeySequence(Qt.Key.Key_Menu)])
    shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
    shortcut.activated.connect(open_menu)


class ActionMenu(QMenu):
    """Keep Qt's native action navigation, menu dismissal and screen bounds."""

    def __init__(self, parent: QWidget, title: str):
        super().__init__(parent)
        self.setAccessibleName(title)
        self.setMinimumWidth(210)
        self.aboutToHide.connect(self.deleteLater)

    def command(self, title: str, glyph: str, callback: Callable[[], None]) -> QAction:
        action = self.addAction(icon(glyph), title)
        action.triggered.connect(lambda: callback())
        return action

    def choice(self, title: str, selected: bool, callback: Callable[[], None]) -> None:
        action = self.addAction(title)
        action.setCheckable(True)
        action.setChecked(selected)
        if selected:
            action.setIcon(icon("check", colors().accent))
        action.triggered.connect(lambda: callback())

    def below(self, anchor: QWidget) -> None:
        offset = QPoint(anchor.width() - self.sizeHint().width(), anchor.height() + 5)
        self.popup(anchor.mapToGlobal(offset))
