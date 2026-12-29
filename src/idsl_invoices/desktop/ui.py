"""Shared desktop controls and typography."""

from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache

from PySide6.QtCore import QRectF, QSettings, QSize, Qt, Signal, Slot
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QSplitterHandle,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..config import ASSETS_DIR
from .brand import install_brand
from .theme import Appearance, colors, themes


def initials(key: str, name: str) -> tuple[str, str, str]:
    palette = colors().avatars
    foreground, fill = palette[sum(map(ord, key)) % len(palette)]
    names = name.split()
    letters = names[0][:2] if len(names) == 1 else names[0][0] + names[1][0]
    return letters.upper(), foreground, fill


class Segments(QFrame):
    def __init__(self, items: list[tuple[str, str]], name: str):
        super().__init__()
        self.setObjectName("switch")
        self.setAccessibleName(name)
        self.group = QButtonGroup(self)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(2)
        for index, (title, glyph) in enumerate(items):
            control = button(title, lambda: None, glyph, "switch", title)
            control.setCheckable(True)
            self.group.addButton(control, index)
            layout.addWidget(control)
        self.group.button(0).setChecked(True)


class ViewSwitch(Segments):
    changed = Signal()
    modes = ("list", "grid", "charts")

    def __init__(self, section: str, preferences: QSettings | None):
        super().__init__(
            [("List", "list"), ("Grid", "layout-grid"), ("Charts", "chart-column")], f"{section} view"
        )
        self.key = f"view/{section}"
        self.preferences = preferences
        saved = preferences.value(self.key) if preferences is not None else None
        self.group.button(self.modes.index(saved) if saved in self.modes else 0).setChecked(True)
        self.group.idClicked.connect(self.select)

    @property
    def grid(self) -> bool:
        return self.group.checkedId() == 1

    @property
    def charts(self) -> bool:
        return self.group.checkedId() == 2

    def select(self, index: int) -> None:
        if self.preferences is not None:
            self.preferences.setValue(self.key, self.modes[index])
        self.changed.emit()


class Tabs(QTabWidget):
    def __init__(self, glyphs: list[str]):
        super().__init__()
        self.glyphs = glyphs
        self.tabBar().setCursor(Qt.CursorShape.PointingHandCursor)
        self.setIconSize(QSize(17, 17))
        self.currentChanged.connect(self.refresh_icons)
        themes().changed.connect(self.refresh_icons)

    def tabInserted(self, index):
        super().tabInserted(index)
        self.refresh_icons()

    def refresh_icons(self):
        for i in range(self.count()):
            tint = colors().accent if i == self.currentIndex() else colors().muted
            self.setTabIcon(i, icon(self.glyphs[i], tint))


class SplitHandle(QSplitterHandle):
    def paintEvent(self, event):
        super().paintEvent(event)
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(colors().accent if self.underMouse() else colors().handle))
            grip = QRectF(-2, -22, 4, 44)
            painter.translate(self.rect().center())
            if self.orientation() == Qt.Orientation.Vertical:
                painter.rotate(90)
            painter.drawRoundedRect(grip, 2, 2)


class SplitView(QSplitter):
    def createHandle(self):
        return SplitHandle(self.orientation(), self)


def icon(name: str, color: str | None = None) -> QIcon:
    return _svg_icon(name, color or colors().muted)


@lru_cache(maxsize=192)
def _svg_icon(name: str, color: str) -> QIcon:
    svg = (ASSETS_DIR / "icons" / f"{name}.svg").read_bytes()
    renderer = QSvgRenderer(svg.replace(b"currentColor", color.encode("ascii")))
    result = QIcon()
    for size in (18, 20, 36, 40, 60):
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        with QPainter(pixmap) as painter:
            renderer.render(painter)
        result.addPixmap(pixmap)
    return result


class FieldAction(QAction):
    def __init__(self, field: QLineEdit, glyph: str, position=QLineEdit.ActionPosition.LeadingPosition):
        super().__init__(field)
        self.glyph = glyph
        field.addAction(self, position)
        themes().changed.connect(self.refresh_icon)
        self.refresh_icon()

    @Slot()
    def refresh_icon(self):
        self.setIcon(icon(self.glyph))


class Button(QPushButton):
    def __init__(self, text: str, glyph: str, role: str):
        super().__init__(text)
        self.setProperty("kind", role)
        self.glyph = glyph
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAutoDefault(False)
        if glyph == "trash-2":
            self.setProperty("destructive", True)
        if glyph:
            self.setIconSize(QSize(18, 18))
            self.toggled.connect(self.refresh_icon)
            themes().changed.connect(self.refresh_icon)
            self.refresh_icon()

    @Slot()
    def refresh_icon(self):
        if not self.glyph:
            return
        theme = colors()
        role = self.property("kind")
        tint = theme.muted
        if role == "primary":
            tint = theme.on_accent
        elif self.underMouse() and self.property("destructive"):
            tint = theme.danger
        elif self.isChecked() or self.underMouse() or role in ("link", "soft", "group"):
            tint = theme.accent
        glyph = "chevron-up" if role == "calendarHeader" and self.isChecked() else self.glyph
        self.setIcon(button_icon(glyph, tint, theme.disabled))

    def enterEvent(self, event):
        super().enterEvent(event)
        self.refresh_icon()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.refresh_icon()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.hasFocus() and self.window().testAttribute(Qt.WidgetAttribute.WA_KeyboardFocusChange):
            role = self.property("kind")
            theme = colors()
            tint = theme.on_accent if role == "primary" else theme.accent
            radius = 14 if role == "tab" else 7
            with QPainter(self) as painter:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setPen(QPen(QColor(tint), 1.5))
                painter.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), radius, radius)


@lru_cache(maxsize=192)
def button_icon(glyph: str, tint: str, disabled: str) -> QIcon:
    result = QIcon(icon(glyph, tint))
    inactive = icon(glyph, disabled)
    for size in inactive.availableSizes():
        result.addPixmap(inactive.pixmap(size), QIcon.Mode.Disabled)
    return result


def button(text: str, slot: Callable, glyph: str = "", role: str = "", tip: str = "") -> QPushButton:
    widget = Button(text, glyph, role)
    if tip:
        widget.setToolTip(tip)
        widget.setAccessibleName(tip)
    widget.clicked.connect(lambda: slot())
    return widget


def label(value: str, role: str = "") -> QLabel:
    widget = QLabel(value)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setProperty("kind", role)
    return widget


def row(*widgets: QWidget | None, spacing: int = 10) -> QHBoxLayout:
    layout = QHBoxLayout()
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(spacing)
    for widget in widgets:
        if widget is None:
            layout.addStretch()
        else:
            layout.addWidget(widget)
    return layout


def column(widget: QWidget, margin: int = 0, spacing: int = 12) -> QVBoxLayout:
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(margin, margin, margin, margin)
    layout.setSpacing(spacing)
    return layout


def panel(name: str = "panel") -> QFrame:
    frame = QFrame()
    frame.setObjectName(name)
    return frame


def scroll(widget: QWidget) -> QScrollArea:
    wrapper = QScrollArea()
    wrapper.setWidgetResizable(True)
    wrapper.setFrameShape(QFrame.Shape.NoFrame)
    wrapper.setWidget(widget)
    return wrapper


def field(grid: QGridLayout, y: int, x: int, title: str, widget: QWidget, span: int = 1) -> None:
    caption = label(title, "field")
    caption.setBuddy(widget)
    widget.setAccessibleName(title)
    grid.addWidget(caption, 2 * y, x, 1, span)
    grid.addWidget(widget, 2 * y + 1, x, 1, span)
    grid.setColumnStretch(x, 1)
    grid.setVerticalSpacing(6)
    grid.setHorizontalSpacing(12)


def apply_theme(app: QApplication, preferences: QSettings | None = None) -> None:
    if not app.property("brandInstalled"):
        install_brand(app)
        app.setProperty("brandInstalled", True)
    themes().apply(Appearance.load(preferences))
