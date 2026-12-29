"""Shared text, decimal and choice inputs for desktop forms."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QSignalBlocker, QSize, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QComboBox, QLineEdit, QPlainTextEdit, QStyle, QStyledItemDelegate, QWidget

from ..currency import to_decimal
from ..schema import parse_decimal
from .brand import NUMBER_FONT
from .theme import colors
from .ui import FieldAction, icon, label


def set_error(widget: QWidget, message: str = "") -> None:
    if widget.accessibleDescription() == message:
        return
    widget.setAccessibleDescription(message)
    widget.setToolTip(message)
    widget.setProperty("invalid", bool(message))
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


class TextField(QLineEdit):
    def __init__(self, value: str = "", placeholder: str = "", *, glyph: str = ""):
        super().__init__(value)
        self.setCursorPosition(0)
        self.setPlaceholderText(placeholder)
        if glyph:
            leading = FieldAction(self, glyph)
            leading.triggered.connect(lambda: self.setFocus())
        self.clear_action = FieldAction(self, "x", QLineEdit.ActionPosition.TrailingPosition)
        self.clear_action.setToolTip("Clear field")
        self.clear_action.triggered.connect(self.clear_value)
        self.textChanged.connect(self.clear_error)
        self.textChanged.connect(self.update_actions)
        self.update_actions()

    def clear_value(self):
        # Keep undo and user-edit signals, including manual invoice numbering.
        self.selectAll()
        self.backspace()

    def clear_error(self):
        if self.property("invalid"):
            set_error(self)

    def update_actions(self):
        self.clear_action.setVisible(
            bool(self.text()) and self.isEnabled() and not self.isReadOnly() and self.hasFocus()
        )

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QEvent.Type.EnabledChange, QEvent.Type.ReadOnlyChange):
            self.update_actions()

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.update_actions()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.update_actions()


class NumberField(TextField):
    """Keep units outside the editable value so decimals round-trip unchanged."""

    def __init__(self, value: str, unit: str = "", placeholder: str = "", *, positive: bool = False):
        super().__init__(value, placeholder)
        self.positive = positive
        self.allow_negative = False
        self.setInputMethodHints(Qt.InputMethodHint.ImhFormattedNumbersOnly)
        font = self.font()
        font.setFamily(NUMBER_FONT)
        self.setFont(font)
        self.unit = label("", "unit")
        self.unit.setParent(self)
        self.unit.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.unit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.textChanged.connect(self.validate_number)
        self.set_unit(unit)

    def set_unit(self, unit: str):
        self.unit.setText(unit)
        self.unit.setVisible(bool(unit))
        self.unit.adjustSize()
        self.setTextMargins(self.unit.width() + 7 if unit else 0, 0, 0, 0)
        self.position_unit()
        self.validate_number()

    def position_unit(self):
        self.unit.move(10, (self.height() - self.unit.height()) // 2)

    def set_calculated(self, value):
        with QSignalBlocker(self):
            self.setText(str(value))
        self.validate_number()
        self.update_actions()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.position_unit()

    def validate_number(self):
        text = self.text().strip()
        error = ""
        if text:
            try:
                parse = to_decimal if self.unit.text() == "BDT" else parse_decimal
                value = parse(text, field_name="value")
                if self.positive and value <= 0:
                    error = "Enter a number greater than zero."
                elif value < 0 and not self.allow_negative:
                    error = "Enter a non-negative number."
                elif self.unit.text() == "%" and value > 100:
                    error = "Enter a percentage from 0 to 100."
            except (ArithmeticError, ValueError):
                error = "Enter a valid decimal number."
        set_error(self, error)


class TextArea(QPlainTextEdit):
    def __init__(self, value: str, height: int = 78, placeholder: str = ""):
        super().__init__()
        self.setPlainText(value)
        self.setPlaceholderText(placeholder)
        self.setFixedHeight(height)
        self.setTabChangesFocus(True)
        self.setCursorWidth(2)
        self.document().setDocumentMargin(1)


class ChoiceDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        return QSize(size.width() + 42, max(34, size.height()))

    def paint(self, painter, option, index):
        theme = colors()
        selected = self.parent().currentIndex() == index.row()
        active = option.state & (QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_MouseOver)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = option.rect.adjusted(1, 1, -1, -1)
        if active or selected:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(theme.soft if active else theme.hover))
            painter.drawRoundedRect(rect, 6, 6)
        if selected:
            icon("check", theme.accent).paint(painter, rect.right() - 24, rect.center().y() - 8, 16, 16)
        painter.setPen(QColor(theme.accent if selected else theme.text))
        area = rect.adjusted(10, 0, -30, 0)
        text = painter.fontMetrics().elidedText(index.data(), Qt.TextElideMode.ElideRight, area.width())
        painter.drawText(area, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
        painter.restore()


class ChoiceField(QComboBox):
    def __init__(self, values: list[str]):
        super().__init__()
        self.setProperty("customArrow", True)
        popup = self.view().window()
        popup.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        popup.setObjectName("choices")
        self.setItemDelegate(ChoiceDelegate(self))
        self.setMaxVisibleItems(10)
        self.addItems(values)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def showPopup(self):
        width = self.view().sizeHintForColumn(0) + 22
        self.view().setMinimumWidth(min(width, self.screen().availableGeometry().width() // 2))
        super().showPopup()

    def paintEvent(self, event):
        super().paintEvent(event)
        theme = colors()
        tint = theme.disabled if not self.isEnabled() else theme.accent if self.hasFocus() else theme.muted
        with QPainter(self) as painter:
            glyph = "chevron-up" if self.view().isVisible() else "chevron-down"
            icon(glyph, tint).paint(painter, self.width() - 27, self.height() // 2 - 8, 16, 16)

    def wheelEvent(self, event):
        if self.view().isVisible() or self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()
